"""Where the TVs are: data/config.json, overridden by environment variables."""
import ipaddress
import json
import os
import re
import threading
from pathlib import Path

DEFAULT_PORT = 8080
_lock = threading.Lock()  # the page of one TV must not undo what the page of another has just saved

# How to run this program again, as messages should say it: install.sh puts Python into .venv,
# and the Docker image sets TUNER_COMMAND.
ROOT = Path(__file__).resolve().parent.parent
COMMAND = os.environ.get("TUNER_COMMAND") or (
    (".venv/bin/python" if (ROOT / ".venv/bin/python").exists() else "python") + " -m tuner")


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


def _read():
    """The file as it is, with the TVs always as a list: before there could be several, their values stood alone."""
    path = data_dir() / "config.json"
    if not path.exists():
        return {"tvs": []}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ConfigError(f"{path} is not valid JSON: {e}") from None
    alone = {k: raw.pop(k) for k in ("ip", "mac", "model") if k in raw}
    if "tvs" not in raw:
        raw["tvs"] = [{"id": "tv1", **alone}] if alone.get("ip") else []
    return raw


def _write(raw):
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "config.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def load():
    """{port, hosts, tvs: [{id, name, ip, mac, model}]}. No mac: the TV cannot be turned on from the page. No model: not
    chosen. No name: the model stands for it. TV_IP and TV_MAC replace the address of the first TV."""
    raw = _read()
    tvs = [dict(tv) for tv in raw["tvs"]]
    if os.environ.get("TV_IP"):
        tvs[:1] = [{**(tvs[0] if tvs else {"id": "tv1"}), "ip": os.environ["TV_IP"]}]
    if os.environ.get("TV_MAC") and tvs:
        tvs[0]["mac"] = os.environ["TV_MAC"]
    if not tvs:
        raise ConfigError("No TV set up yet. Run: " + COMMAND + " setup")
    try:
        port = int(os.environ.get("PORT") or raw.get("port") or DEFAULT_PORT)
    except ValueError:
        raise ConfigError("The port must be a number") from None
    tvs = [{"id": str(tv.get("id") or f"tv{n}"), "name": tv.get("name"), "ip": clean_ip(tv.get("ip")),
            "mac": clean_mac(tv["mac"]) if tv.get("mac") else None, "model": tv.get("model")}
           for n, tv in enumerate(tvs, 1)]
    if len({tv["id"] for tv in tvs}) < len(tvs):
        raise ConfigError("Two TVs have the same id in data/config.json")
    return {"port": port, "hosts": list(raw.get("hosts") or []), "tvs": tvs}


def save_tv(ip, mac=None, name=None):
    """Adds a TV, or updates the one with this MAC or address: a TV that moved to a new address stays the same TV.
    Returns (path, whether it is new)."""
    with _lock:
        raw = _read()
        tv = next((t for t in raw["tvs"] if mac and t.get("mac") == mac), None) \
            or next((t for t in raw["tvs"] if t.get("ip") == ip), None)
        new = tv is None
        if new:
            taken = {t.get("id") for t in raw["tvs"]}
            tv = {"id": next(f"tv{n}" for n in range(1, len(taken) + 2) if f"tv{n}" not in taken)}
            raw["tvs"].append(tv)
        tv.update({k: v for k, v in {"ip": ip, "mac": mac, "name": name}.items() if v})
        return _write(raw), new


def update_tv(tv_id, **values):
    """Changes values of one TV; None removes a value."""
    with _lock:
        raw = _read()
        for tv in raw["tvs"]:
            if tv.get("id") == tv_id:
                tv.update(values)
                for k in [k for k, v in tv.items() if v is None]:
                    del tv[k]
        _write(raw)


def remove_tv(ip):
    """Whether a TV with this address was there to remove."""
    with _lock:
        raw = _read()
        left = [tv for tv in raw["tvs"] if tv.get("ip") != ip]
        if len(left) == len(raw["tvs"]):
            return False
        raw["tvs"] = left
        _write(raw)
        return True
