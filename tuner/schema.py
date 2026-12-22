"""The settings the page shows, and the values each accepts."""

# key -> ("range", min, max) or ("enum", [options]); the kind decides the control on the page
PICTURE = {
    "backlight": ("range", 0, 100),
    "contrast": ("range", 0, 100),
    "brightness": ("range", 0, 100),
    "color": ("range", 0, 100),
    "tint": ("range", -50, 50),
    "sharpness": ("range", 0, 50),
    "colorTemperature": ("range", -50, 50),
    "gamma": ("enum", ["low", "medium", "high1", "high2"]),
    "colorGamut": ("enum", ["auto", "extended", "wide", "native", "dynamic"]),
    "dynamicContrast": ("enum", ["off", "low", "medium", "high"]),
    "dynamicColor": ("enum", ["off", "low", "medium", "high"]),
    "peakBrightness": ("enum", ["off", "low", "medium", "high"]),
    "hdrDynamicToneMapping": ("enum", ["on", "off", "HGIG"]),
    "truMotionMode": ("enum", ["off", "cinemaClear", "natural", "smooth", "user"]),
    "realCinema": ("enum", ["on", "off"]),
    "noiseReduction": ("enum", ["off", "low", "medium", "high", "auto"]),
    "mpegNoiseReduction": ("enum", ["off", "low", "medium", "high", "auto"]),
    "smoothGradation": ("enum", ["off", "low", "medium", "high"]),
    "superResolution": ("enum", ["off", "low", "medium", "high"]),
    "motionEyeCare": ("enum", ["on", "off"]),
    "energySaving": ("enum", ["off", "auto", "min", "med", "max"]),
}

# The TV keeps separate modes for each kind of signal and offers only that signal's.
PICTURE_MODES = {
    "sdr": ["vivid", "normal", "eco", "cinema", "sports", "game", "filmMaker", "expert1", "expert2"],
    "hdr": ["hdrVivid", "hdrStandard", "hdrCinemaBright", "hdrCinema", "hdrGame", "hdrFilmMaker"],
    "dolby": ["dolbyHdrVivid", "dolbyHdrStandard", "dolbyHdrCinemaBright", "dolbyHdrCinema", "dolbyHdrGame"],
}
SOUND_MODES = ["aiSoundPlus", "standard", "movie", "clearVoice", "music", "sports", "game"]


def signal(mode):
    """The kind of signal a picture mode belongs to: "dolbyHdrCinema" is Dolby Vision, "hdrGame" HDR."""
    if mode.startswith("dolbyHdr"):
        return "dolby"
    return "hdr" if mode.startswith(("hdr", "technicolorHdr")) else "sdr"


def picture_value(key, value):
    """The value in the form the TV stores it, or ValueError. It keeps backlight as a number, the rest as strings."""
    spec = PICTURE.get(key)
    if not spec:
        raise ValueError(f"unknown setting: {key}")
    if spec[0] == "enum":
        if value not in spec[1]:
            raise ValueError(f"unknown option for {key}: {value}")
        return value
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number") from None
    if not spec[1] <= n <= spec[2]:
        raise ValueError(f"{key} must be between {spec[1]} and {spec[2]}")
    return n if key == "backlight" else str(n)
