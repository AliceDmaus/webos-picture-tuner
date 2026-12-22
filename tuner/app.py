"""What the page can ask for, on top of the TV, the advice and what can be undone."""
import logging
import threading
import time

from . import recommend, schema
from .tv import Offline, input_key

log = logging.getLogger("tuner")

MAX_NAME = 40
NO_MODEL = "none"   # the person's TV is not in the list: no advice
SETTLE_SECONDS = 4  # a written setting can take a moment to show up when read back


class App:
    def __init__(self, tv, undo, profiles, model=None, save_model=lambda model: None, settle=SETTLE_SECONDS):
        """model: the one the person chose earlier, or NO_MODEL; None to go by what the TV says."""
        self.tv, self.undo, self.profiles, self.settle = tv, undo, profiles, settle
        self.model, self._save_model = model if model in (*profiles, NO_MODEL) else None, save_model
        self.sure = self.model is not None
        self._asked = self.sure
        self._changing = threading.Lock()  # one change at a time: two phones must not mix up two modes

    @property
    def profile(self):
        return self.profiles.get(self.model)

    def schema(self):
        return {"soundModes": schema.SOUND_MODES,
                "models": [{"key": k, "name": p["name"], "sources": p["sources"]} for k, p in
                           sorted(self.profiles.items(), key=lambda kp: -kp[1]["year"])]}

    def set_model(self, model):
        if model not in (*self.profiles, NO_MODEL):
            raise ValueError("unknown model")
        self._save_model(model)
        self.model, self.sure, self._asked = model, True, True
        return {}

    def _identify(self):
        """Asks the TV once what it is. What it says is not saved: only the person's own choice is."""
        if self._asked:
            return
        try:
            model, sure = recommend.identify(self.profiles, self.tv.about())
        except Exception as e:  # the page works without it; the next reading asks again
            log.info("could not ask the TV for its model: %r", e)
            return
        if not self._asked:
            self.model, self.sure, self._asked = model, sure, True

    def state(self):
        s = self.tv.state()
        if s["online"]:
            self._identify()
        s["model"] = {"key": self.model, "sure": self.sure}
        if not s["online"]:
            return s
        s["options"], s["pictureModes"] = schema.for_model(self.profile)
        picture = s.get("picture")
        if picture and s.get("now"):
            key = f'{s["now"]["key"]}/{picture.get("pictureMode")}'
            s["advice"] = {"values": recommend.advice(self.profile, picture), "undo": bool(self.undo.values(key))}
        return s

    def set(self, key, value):
        """{"refused": [key]} when the TV kept its old value: it reports no error for that."""
        if key == "pictureMode":
            with self._changing:
                return self._switch_mode(value)
        if key == "soundMode":
            if value not in schema.SOUND_MODES:
                raise ValueError("unknown sound mode")
            self.tv.set_sound_mode(value)
            now = self._wait(lambda mode: mode == value, self.tv.sound_mode)
            return {"refused": [] if now == value else [key]}
        value = schema.picture_value(key, value)
        with self._changing:
            slot = self._slot(self.tv.picture())
            refused = self._write({key: value})
            if not refused:
                self.undo.changed_by_hand(slot, key)
        return {"refused": refused}

    def _slot(self, picture):
        """ "hdmi3/filmMaker": the TV keeps a mode's values for each input apart."""
        return f'{input_key(self.tv.app())}/{picture["pictureMode"]}'

    def _switch_mode(self, mode):
        """Only switches. The TV brings back the mode's own values, and it does not say whether the person set them
        or the factory did, so the guide is never applied by itself: the page shows what differs."""
        if mode not in sum(schema.PICTURE_MODES.values(), []):
            raise ValueError("unknown picture mode")
        self.tv.set_picture({"pictureMode": mode})
        if self._wait(lambda p: p.get("pictureMode") == mode).get("pictureMode") != mode:
            raise RuntimeError("the TV did not switch to this mode; it may not suit the current signal")
        return {}

    def _wait(self, good, read=None):
        """Reads the picture settings (or what read gives) until they are as asked, or the time is up; returns the last
        reading."""
        end = time.monotonic() + self.settle
        while True:
            got = (read or self.tv.picture)()
            if good(got) or time.monotonic() > end:
                return got
            time.sleep(0.25)

    def _write(self, values):
        """Writes picture settings and reads them back; returns the names of those the TV did not take."""
        def missing(picture):
            return [k for k, v in values.items() if str(picture.get(k)) != str(v)]
        self.tv.set_picture(values)
        return missing(self._wait(lambda picture: not missing(picture)))

    def _apply(self, slot, picture, values):
        """Writes the values; the old ones are saved first, so that a failure half way can still be undone."""
        self.undo.keep(slot, {k: picture[k] for k in values}, values)
        refused = self._write(values)
        return {"applied": len(values) - len(refused), "refused": refused}

    def apply_advice(self):
        self._identify()  # the page may be older than this server's start
        with self._changing:
            picture = self.tv.picture()
            diff = recommend.differences(self.profile, picture)
            return self._apply(self._slot(picture), picture, diff) if diff else {"applied": 0, "refused": []}

    def undo_advice(self):
        with self._changing:
            slot = self._slot(self.tv.picture())
            before = self.undo.values(slot)
            if not before:
                raise ValueError("nothing to undo for this mode")
            refused = self._write(before)
            self.undo.restored(slot, refused)
        return {"applied": len(before) - len(refused), "refused": refused}

    def action(self, name):
        actions = {"on": self.tv.turn_on, "off": self.tv.turn_off,
                   "screen_on": lambda: self.tv.screen(True), "screen_off": lambda: self.tv.screen(False)}
        if name not in actions:
            raise ValueError("unknown action")
        actions[name]()
        return {}


class Home:
    """The TVs of this home; the page shows one at a time. Without an id it is the first."""

    def __init__(self, apps, names=None, save_name=lambda tv, name: None):
        self.apps, self._names, self._save_name = apps, dict(names or {}), save_name

    def id(self, tv):
        if tv and tv not in self.apps:
            raise ValueError("this TV is not in the list any more; reload the page")
        return tv or next(iter(self.apps))

    def app(self, tv):
        return self.apps[self.id(tv)]

    def schema(self):
        return next(iter(self.apps.values())).schema()

    def tvs(self):
        """What to call each: the name the person gave it, or its model. The same name twice gets a number."""
        labels, seen = [], {}
        for tv, app in self.apps.items():
            label = self._names.get(tv) or (app.profile["name"] if app.profile else "LG TV")
            seen[label] = seen.get(label, 0) + 1
            labels.append({"id": tv, "name": self._names.get(tv),
                           "label": label if seen[label] == 1 else f"{label} · {seen[label]}"})
        return labels

    def state(self, tv):
        """One TV's state with the list of all. A TV that fails, or is not in the list any more, must not take the list
        away: it is how the person gets to another one."""
        tv = tv if tv in self.apps else self.id(None)
        try:
            state = self.apps[tv].state()
        except Exception as e:
            log.warning("state of %s: %r", tv, e)
            state = {"online": False, "error": str(e) or type(e).__name__}
        return {**state, "tv": tv, "tvs": self.tvs()}

    def set_name(self, tv, name):
        if not isinstance(name, str) or len(name.strip()) > MAX_NAME:
            raise ValueError(f"a name is text of at most {MAX_NAME} characters")
        tv, name = self.id(tv), " ".join(name.split()) or None
        self._save_name(tv, name)
        self._names[tv] = name
        return {}


__all__ = ["App", "Home", "Offline"]
