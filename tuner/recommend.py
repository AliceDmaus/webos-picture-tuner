"""Recommended values per picture mode, and what differs from them. Pure: no TV here."""
import json
from pathlib import Path

from . import schema

PROFILES = Path(__file__).resolve().parent.parent / "profiles"


def load_profile(name="lg-c2"):
    """Reads a profile and turns each mode's groups into plain values, checked against the schema."""
    raw = json.loads((PROFILES / f"{name}.json").read_text(encoding="utf-8"))
    modes = {}
    for mode, spec in raw["modes"].items():
        values = {}
        for group in spec["use"]:
            values.update(raw["groups"][group])
        values.update(spec.get("set", {}))
        modes[mode] = {k: schema.picture_value(k, v) for k, v in values.items()}
    return {"model": raw["model"], "source": raw["source"], "modes": modes}


def differences(profile, picture):
    """{key: recommended value} for the current mode's settings that differ; None when the mode has no advice.

    The TV sends most numbers as text ("50") and OLED brightness as a number, so both compare as text."""
    advice = profile["modes"].get(picture.get("pictureMode"))
    if advice is None:
        return None
    return {k: v for k, v in advice.items() if k in picture and str(picture[k]) != str(v)}
