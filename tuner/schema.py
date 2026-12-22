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
    "gamma": ("enum", ["low", "medium", "mediumHavingLevel", "high1", "high2"]),
    "colorGamut": ("enum", ["auto", "extended", "wide", "native", "dynamic", "srgb"]),
    "dynamicContrast": ("enum", ["off", "low", "medium", "high"]),
    "dynamicColor": ("enum", ["off", "low", "medium", "high"]),
    "peakBrightness": ("enum", ["off", "low", "medium", "high"]),
    "hdrDynamicToneMapping": ("enum", ["on", "off", "HGIG"]),
    "truMotionMode": ("enum", ["off", "cinemaClear", "clear", "natural", "smooth", "user"]),
    "realCinema": ("enum", ["on", "off"]),
    "noiseReduction": ("enum", ["off", "low", "medium", "high", "auto"]),
    "mpegNoiseReduction": ("enum", ["off", "low", "medium", "high", "auto"]),
    "smoothGradation": ("enum", ["off", "low", "medium", "high"]),
    "superResolution": ("enum", ["off", "low", "medium", "high"]),
    "motionEyeCare": ("enum", ["on", "off"]),
    "energySaving": ("enum", ["off", "auto", "min", "med", "max"]),
}

# What the lists leave out unless the model's year names it in profiles/lg-oled.json, or the TV has it set right now.
RARE = {"gamma": ["mediumHavingLevel"], "colorGamut": ["srgb"], "truMotionMode": ["clear"]}

# The TV keeps separate modes for each kind of signal and offers only that signal's.
PICTURE_MODES = {
    "sdr": ["vivid", "normal", "eco", "cinema", "sports", "game", "filmMaker", "expert1", "expert2"],
    "hdr": ["hdrVivid", "hdrStandard", "hdrCinemaBright", "hdrCinema", "hdrGame", "hdrFilmMaker"],
    "dolby": ["dolbyHdrVivid", "dolbyHdrStandard", "dolbyHdrCinemaBright", "dolbyHdrCinema", "dolbyHdrGame"],
}
SOUND_MODES = ["aiSoundPlus", "standard", "movie", "clearVoice", "music", "sports", "game"]


def for_model(profile):
    """(picture, modes) as this model has them: a 2019 TV has no Filmmaker mode and its own TruMotion values."""
    options, without = (profile["options"], profile["without"]) if profile else ({}, [])
    picture = {k: (s[0], options.get(k) or [o for o in s[1] if o not in RARE.get(k, [])]) if s[0] == "enum" else s
               for k, s in PICTURE.items()}
    return picture, {s: [m for m in modes if m not in without] for s, modes in PICTURE_MODES.items()}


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
