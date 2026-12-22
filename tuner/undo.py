"""What to put back after the guide was applied, for a day, per input and mode."""
import json
import threading
import time

UNDO_SECONDS = 24 * 3600


class UndoLog:
    def __init__(self, path, now=time.time):
        self._path, self._now = path, now
        self._lock = threading.RLock()
        self._slots = {}  # "hdmi3/filmMaker" -> {"at": time, "before": {setting: value}}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self._slots = {k: {"at": float(v["at"]), "before": dict(v["before"])} for k, v in data.items()}
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            pass  # missing or damaged: nothing to undo

    def _save(self):
        self._slots = {k: v for k, v in self._slots.items() if v["before"] and self._fresh(v)}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._slots, indent=1), encoding="utf-8")
        tmp.replace(self._path)

    def _fresh(self, slot):
        return self._now() - slot["at"] < UNDO_SECONDS

    def keep(self, key, before):
        with self._lock:
            self._slots[key] = {"at": self._now(), "before": dict(before)}
            self._save()

    def values(self, key):
        with self._lock:
            slot = self._slots.get(key)
            return dict(slot["before"]) if slot and self._fresh(slot) else {}

    def changed_by_hand(self, key, setting):
        """A setting moved by hand after the guide was applied must survive an undo."""
        with self._lock:
            if self._slots.get(key, {}).get("before", {}).pop(setting, None) is not None:
                self._save()

    def forget(self, key):
        with self._lock:
            if self._slots.pop(key, None):
                self._save()
