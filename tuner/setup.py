"""First run: find the TV, ask it for permission, save its address. No questions, so a script can run it."""
import asyncio
import re
import socket
import subprocess
import time
from pathlib import Path

from . import config
from .tv import TV, NotPaired, Offline, port_open, real_client

SEARCH = "\r\n".join(["M-SEARCH * HTTP/1.1", "HOST: 239.255.255.250:1900", 'MAN: "ssdp:discover"', "MX: 2",
                      "ST: urn:lge-com:service:webos-second-screen:1", "", ""]).encode()
PAIR_SECONDS = 90


def discover(seconds=4):
    """Addresses of LG TVs that answer a search on the home network. They must be turned on."""
    found = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.5)
        end = time.monotonic() + seconds
        try:
            for _ in range(2):
                s.sendto(SEARCH, ("239.255.255.250", 1900))
        except OSError:
            return []
        while time.monotonic() < end:
            try:
                data, (ip, _) = s.recvfrom(4096)
            except socket.timeout:
                continue
            if b"webos-second-screen" in data:
                found.add(ip)
    return sorted(found)


def mac_from_table(text, ip):
    """The MAC next to an address in /proc/net/arp or `arp -n`; macOS drops leading zeros ("aa:bb:cc:1:2:3")."""
    for line in text.splitlines():
        if re.search(rf"(?<![\d.]){re.escape(ip)}(?![\d.])", line):
            m = re.search(r"\b[0-9a-f]{1,2}(?::[0-9a-f]{1,2}){5}\b", line, re.I)
            if m:
                mac = ":".join(part.zfill(2) for part in m.group().lower().split(":"))
                return None if mac == "00:00:00:00:00:00" else mac
    return None


def find_mac(ip):
    """The MAC of the network port the TV uses right now: Wi-Fi and cable have different ones."""
    table = Path("/proc/net/arp")
    if table.exists():
        return mac_from_table(table.read_text(), ip)
    try:
        return mac_from_table(subprocess.run(["arp", "-n", ip], capture_output=True, text=True, timeout=5).stdout, ip)
    except (OSError, subprocess.SubprocessError):
        return None


async def pair(ip, key_file, make_client=real_client):
    """Connects, and waits for the person to press Accept on the TV if it has not been asked before."""
    client = await make_client(ip, key_file)
    if not client.is_registered():
        print(f"\n>>> Look at the TV and press ACCEPT with the remote. Waiting {PAIR_SECONDS} seconds.\n", flush=True)
    await asyncio.wait_for(client.connect(), PAIR_SECONDS)
    try:
        if not client.is_registered():
            raise RuntimeError("no key received")
        return await TV._about(client)
    finally:
        await client.disconnect()


def setup(ip=None, mac=None, search=discover, mac_of=find_mac, make_client=real_client, answers=port_open):
    """Returns the exit code: 0 done, 2 when the person has to do something and run it again."""
    if not ip:
        print("Looking for LG TVs on the network…", flush=True)
        found = search()
        if not found:
            print("No TV found. Turn it on, connect it to the same network and try again, or give its address:\n"
                  f"  {config.COMMAND} setup --ip 192.168.1.50\n"
                  "The address is on the TV under Settings > Network.")
            return 2
        if len(found) > 1:
            print("Several TVs found: " + ", ".join(found) + f"\nChoose one: {config.COMMAND} setup --ip {found[0]}")
            return 2
        ip = found[0]
    ip, mac = config.clean_ip(ip), config.clean_mac(mac) if mac else None
    print(f"TV: {ip}", flush=True)
    if not asyncio.run(answers(ip)):
        print(f"{ip} does not answer. The TV must be on. Is this its address?")
        return 2
    config.data_dir().mkdir(parents=True, exist_ok=True)
    key_file = config.data_dir() / "keys.sqlite"
    try:
        info = asyncio.run(pair(ip, key_file, make_client))
    except asyncio.TimeoutError:
        print("Nobody accepted the request on the TV in time. Run the same command again.")
        return 2
    except Exception as e:
        print(f"The TV did not allow the connection: {e or type(e).__name__}\nRun the same command again and accept.")
        return 2
    if key_file.exists():
        key_file.chmod(0o600)  # whoever has this file can control the TV
    mac = mac or mac_of(ip)
    path = config.save(ip=ip, mac=mac)
    print(f"Paired with {info['model']}. Saved to {path}.")
    if not mac:
        print("Its MAC address was not found, so the page cannot turn the TV on. To add it:\n"
              f"  {config.COMMAND} setup --ip {ip} --mac AA:BB:CC:DD:EE:FF")
    return 0


def check(tv=None):
    """Prints what works. Exit code 0 when the settings were read, 1 when the TV is off or refuses."""
    if tv is None:
        settings = config.load()
        tv = TV(settings["ip"], settings["mac"], config.data_dir() / "keys.sqlite")
        print(f"address:  {settings['ip']}\nturn on:  {'yes, by ' + settings['mac'] if settings['mac'] else 'no MAC'}")
    try:
        started = time.monotonic()
        state = tv.state()
        if not state["online"]:
            print("TV:       off or not answering")
            return 1
        took = time.monotonic() - started
        info = tv.about()
        picture = state.get("picture") or {}
        print(f"TV:       {info['model']}, firmware {info['firmware']}\n"
              f"picture:  {len(picture)} settings read in {took:.1f} s, mode {picture.get('pictureMode')}")
        if state.get("error"):
            print("problem:  " + state["error"])
        return 0 if picture else 1
    except NotPaired as e:
        print(f"TV:       {e}")
        return 1
    except Offline as e:
        print(f"TV:       {e}")
        return 1
    finally:
        tv.close()
