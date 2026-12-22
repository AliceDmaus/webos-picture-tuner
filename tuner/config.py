"""Where the TV is: data/config.json, overridden by environment variables."""
import ipaddress
import json
import os
import re
from pathlib import Path

DEFAULT_PORT = 8080

# How to run this program again, as messages should say it: install.sh puts Python into .venv.
ROOT = Path(__file__).resolve().parent.parent
COMMAND = (".venv/bin/python" if (ROOT / ".venv/bin/python").exists() else "python") + " -m tuner"


class ConfigError(Exception):
    pass


def data_dir():
    return Path(os.environ.get("TUNER_DATA") or Path(__file__).resolve().parent.parent / "data")


def clean_mac(mac):
    """"AA-BB-CC-00-00-01" and "aabbcc000001" both become "aa:bb:cc:00:00:01"."""
    digits = re.sub(r"[^0-9a-f]", "", (mac or "").lower())
    if len(digits) != 12:
        raise ConfigError(f"'{mac}' is not a MAC address")
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def clean_ip(ip):
    try:
        return str(ipaddress.IPv4Address((ip or "").strip()))
    except ValueError:
        raise ConfigError(f"'{ip}' is not an IPv4 address") from None


def load():
    """Returns {ip, mac, port, hosts, model}. No mac: the TV cannot be turned on from the page. No model: not chosen."""
    path = data_dir() / "config.json"
    raw = {}
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ConfigError(f"{path} is not valid JSON: {e}") from None
    ip = os.environ.get("TV_IP") or raw.get("ip")
    if not ip:
        raise ConfigError("No TV set up yet. Run: " + COMMAND + " setup")
    mac = os.environ.get("TV_MAC") or raw.get("mac")
    try:
        port = int(os.environ.get("PORT") or raw.get("port") or DEFAULT_PORT)
    except ValueError:
        raise ConfigError("The port must be a number") from None
    return {"ip": clean_ip(ip), "mac": clean_mac(mac) if mac else None, "port": port,
            "hosts": list(raw.get("hosts") or []), "model": raw.get("model")}


def save(**values):
    """Merges the given values into data/config.json."""
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "config.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    old.update({k: v for k, v in values.items() if v is not None})
    path.write_text(json.dumps(old, indent=2) + "\n", encoding="utf-8")
    return path
