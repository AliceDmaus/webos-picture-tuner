# webOS Picture Tuner

A small web page for the picture settings of an LG OLED (webOS) TV. Open it on your phone, change what you
want, and stop digging through the TV's menus. It runs at home on a Raspberry Pi, a NAS or any computer that
is always on, and talks to the TV directly: no cloud, no account.

<img src="docs/screenshots/advice.jpg" width="360" alt="Picture settings with the guide's values shown where they differ"> <img src="docs/screenshots/top.jpg" width="360" alt="What is playing, power switches and modes">

- **What is playing now:** input, SDR / HDR / Dolby Vision, picture and sound mode, where the sound goes.
- **All the usual picture settings,** TruMotion included, each with a short plain explanation.
- **Advice for the current mode.** Where your value differs from [a published C2 guide][guide], the page says so in
  small grey text. One tap applies the guide, one tap puts everything back.
- **Your settings win.** The page never applies the guide by itself. Switching modes brings back whatever you had there.
- **Screen off** while the sound keeps playing. Power on and off.
- English and Russian. Add it to your home screen and it opens like an app.

## Does it work with my TV?

It was made and tried on one TV: an **LG C2 (2022)** with webOS 7 (firmware 33.22.85). Other webOS TVs use the same interface and may work; settings your model
does not have are left out. The advice is for the C2, so take it as a hint on other models. Reports are welcome.

## Install with an AI agent

If you use Claude Code, Codex or a similar agent, give it this, and be near the TV with the remote:

> Install https://github.com/Chekushkin/webos-picture-tuner on my home server, following its AGENTS.md. Ask me how to
> reach the server if you do not know. Tell me when I have to press Accept on the TV.

## Install by hand

The TV must be on and in the same network. On a Raspberry Pi or other Linux with systemd:

```bash
git clone https://github.com/Chekushkin/webos-picture-tuner
cd webos-picture-tuner
./install.sh
```

It finds the TV, asks for permission **on the TV screen: press Accept with the remote**, and starts a service. At the
end it prints the address to open on your phone.

<details>
<summary>Docker (a NAS, for example)</summary>

```bash
git clone https://github.com/Chekushkin/webos-picture-tuner
cd webos-picture-tuner
docker compose run --rm tuner setup
docker compose up -d
```

It needs Docker on Linux: turning the TV on uses a network broadcast, which Docker Desktop on a Mac or Windows PC does
not pass on.
</details>

<details>
<summary>Any computer, without a service</summary>

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m tuner setup
.venv/bin/python -m tuner
```

To look around without a TV: `python -m tuner --demo`.
</details>

## When something does not work

| Problem | What to do |
|---|---|
| The TV is not found | Turn it on. Then give its address (Settings > Network on the TV): `./install.sh --ip 192.168.1.50` |
| The page cannot turn the TV on | Allow turning on over the network in the TV's settings (its name differs by model: “Turn on via Wi-Fi”, “Mobile TV On”). If the TV uses a cable, run setup while it is on the cable |
| It worked and then stopped | The TV's address may have changed. Reserve it in your router, then run `./install.sh --ip NEW_ADDRESS` |
| “unknown host name” | You open the page by your own domain. Add it to `data/config.json`: `"hosts": ["tv.example.com"]` |
| Port 8080 is taken | Add `"port": 8090` to `data/config.json` and restart the service |
| Something else | `.venv/bin/python -m tuner check` and `journalctl -u webos-picture-tuner` |

## Safety

There is no password: anyone in your home network can use the page. **Do not open it to the internet.** The `data/`
folder holds the key your TV gave to this program. Do not share it.

To remove everything: `sudo systemctl disable --now webos-picture-tuner`, delete
`/etc/systemd/system/webos-picture-tuner.service` and this folder.

## Where the advice comes from

The recommended values are from [Tech Steve's LG C2 settings guide][guide]; they are in
[`profiles/lg-c2.json`](profiles/lg-c2.json). The guide has no values for Standard and Vivid, so there only motion
smoothing and other processing are turned off, and colors stay as they are. OLED brightness for regular (SDR) video
depends on your room and is never changed for you. These are starting points, not a calibration.

TV control is the work of [bscpylgtv](https://github.com/chros73/bscpylgtv).

This project is not affiliated with LG or Tech Steve. [MIT license](LICENSE).

[guide]: https://techstevehd.com/tv-settings/lg-c2-settings-for-every-screen-size-united-kingdom-guide
