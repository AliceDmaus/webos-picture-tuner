"""What the page can ask for, on top of the TV, the advice and what can be undone."""
import threading
import time

from . import recommend, schema
from .tv import Offline, input_key

SETTLE_SECONDS = 4  # a written setting can take a moment to show up when read back


class App:
    def __init__(self, tv, undo, profile, settle=SETTLE_SECONDS):
        self.tv, self.undo, self.profile, self.settle = tv, undo, profile, settle
        self._changing = threading.Lock()  # one change at a time: two phones must not mix up two modes

    def schema(self):
        return {"picture": schema.PICTURE, "pictureModes": schema.PICTURE_MODES, "soundModes": schema.SOUND_MODES,
                "advice": {"model": self.profile["model"], "source": self.profile["source"]}}

    def state(self):
        s = self.tv.state()
        picture = s.get("picture")
        if picture and s.get("now"):
            key = f'{s["now"]["key"]}/{picture.get("pictureMode")}'
            s["advice"] = {"values": self.profile["modes"].get(picture.get("pictureMode")) or {},
                           "undo": bool(self.undo.values(key))}
        return s

    def set(self, key, value):
        if key == "pictureMode":
            with self._changing:
                return self._switch_mode(value)
        if key == "soundMode":
            if value not in schema.SOUND_MODES:
                raise ValueError("unknown sound mode")
            self.tv.set_sound_mode(value)
            return {}
        value = schema.picture_value(key, value)
        with self._changing:
            slot = self._slot(self.tv.picture())
            self.tv.set_picture({key: value})
            self.undo.changed_by_hand(slot, key)
        return {}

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

    def _wait(self, good):
        """Reads the picture settings until they are as asked, or the time is up; returns the last ones read."""
        end = time.monotonic() + self.settle
        while True:
            picture = self.tv.picture()
            if good(picture) or time.monotonic() > end:
                return picture
            time.sleep(0.25)

    def _apply(self, slot, picture, values):
        """Writes the values; the old ones are saved first, so that a failure half way can still be undone."""
        self.undo.keep(slot, {k: picture[k] for k in values})
        self.tv.set_picture(values)
        after = self._wait(lambda p: all(str(p.get(k)) == str(v) for k, v in values.items()))
        refused = [k for k, v in values.items() if str(after.get(k)) != str(v)]
        return {"applied": len(values) - len(refused), "refused": refused}

    def apply_advice(self):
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
            self.tv.set_picture(before)
            self._wait(lambda p: all(str(p.get(k)) == str(v) for k, v in before.items()))
            self.undo.forget(slot)
        return {"applied": len(before)}

    def action(self, name):
        actions = {"on": self.tv.turn_on, "off": self.tv.turn_off,
                   "screen_on": lambda: self.tv.screen(True), "screen_off": lambda: self.tv.screen(False)}
        if name not in actions:
            raise ValueError("unknown action")
        actions[name]()
        return {}


__all__ = ["App", "Offline"]
