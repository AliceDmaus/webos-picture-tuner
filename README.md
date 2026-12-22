# webOS Picture Tuner

A small web page for the picture settings of an LG OLED (webOS) TV. Open it on your phone, change what you
want, and stop digging through the TV's menus. It runs at home on a Raspberry Pi, a NAS or any computer that
is always on, and talks to the TV directly: no cloud, no account.

<img src="docs/screenshots/advice.jpg" width="360" alt="Picture settings with the guide's values shown where they differ"> <img src="docs/screenshots/top.jpg" width="360" alt="What is playing, power switches and modes">

- **What is playing now:** input, SDR / HDR / Dolby Vision, picture and sound mode, where the sound goes.
- **All the usual picture settings,** TruMotion included, each with a short plain explanation.
- **Advice for your model and the current mode.** Where your value differs from a published guide for your TV, the page
  says so in small grey text. One tap applies the guide, one tap puts everything back. Covers LG OLEDs from 2019 to 2026.
- **Your settings win.** The page never applies the guide by itself. Switching modes brings back whatever you had there.
- **Screen off** while the sound keeps playing. Power on and off.
- **Several TVs at home:** choose one from the list at the top.
- English and Russian. Add it to your home screen and it opens like an app.

## Does it work with my TV?

It was made and tried on one TV: an **LG C2 (2022)** with webOS 7 (firmware 33.22.85). Other webOS TVs use the same
interface and should work; settings your model does not have are left out.

Tried on that TV: pairing, power on and off, every SDR mode (Apple TV) and HDR10 mode (PS5) with the advice applied and
taken back, switching between Dolby Vision modes, and both ways to install on a Raspberry Pi. Several TVs were tried only
with pretend ones.

There is advice for these OLED models:

| Year | Models | How complete |
|---|---|---|
| 2026 | B6, C6, G6, W6 | most settings |
| 2025 | B5, C5, G5, M5 | full |
| 2024 | B4, C4, G4, M4, T4 | full |
| 2023 | A3, B3, C3, G3, M3, Z3 | full |
| 2022 | A2, B2, C2, G2, Z2, Flex | full |
| 2021 | A1, B1, C1, G1, R1, Z1 | the main settings |
| 2019–2020 | B9, C9, E9, W9, Z9, BX, CX, GX, WX, ZX | a few settings |

The page works out the model where the TV allows it, otherwise it guesses from the year. **Check it at the bottom of the
page** and choose yours. Only the C2 was tested on a real TV. If you have another one, please
[tell how it went](https://github.com/Chekushkin/webos-picture-tuner/issues), also when everything works.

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

The image is ready-made for ordinary PCs, NAS boxes and the Raspberry Pi. To update: `docker compose pull && docker compose up -d`.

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

## Several TVs

Turn them all on and run `./install.sh --all`, then press Accept on each one. To add a TV later:
`./install.sh --ip 192.168.1.51 --name "Bedroom"`. The page then has a list of TVs at the top, and every phone or computer
remembers the one it chose. You can rename a TV at the bottom of the page.

In Docker: `docker compose run --rm tuner setup --all`, then `docker compose restart`. To forget a TV, run
`.venv/bin/python -m tuner remove 192.168.1.51` and restart the service.

## When something does not work

| Problem | What to do |
|---|---|
| The TV is not found | Turn it on: in standby it does not answer. Then give its address (Settings > Network on the TV): `./install.sh --ip 192.168.1.50` |
| The page cannot turn the TV on | Allow turning on over the network in the TV's settings (its name differs by model: “Turn on via Wi-Fi”, “Mobile TV On”). If the TV uses a cable, run setup while it is on the cable |
| “The TV is in standby or busy” | Turn it on with the remote and wait a few minutes: a TV that got many requests refuses new ones for a while |
| It worked and then stopped | The TV's address may have changed. Reserve it in your router, then run `./install.sh --ip NEW_ADDRESS` |
| “unknown host name” | You open the page by your own domain. Add it to `data/config.json`: `"hosts": ["tv.example.com"]` |
| Port 8080 is taken | Add `"port": 8090` to `data/config.json` and restart the service |
| Something else | `.venv/bin/python -m tuner check` and `journalctl -u webos-picture-tuner` |

One thing to know about TruMotion: with HDR from a PS5, the C2 changed it in all HDR modes at once, not only in the current
one. The page cannot prevent that, and taking the advice back puts back the same value everywhere.

## Safety

There is no password: anyone in your home network can use the page. **Do not open it to the internet.** The `data/`
folder holds the key your TV gave to this program. Do not share it.

To remove everything: `sudo systemctl disable --now webos-picture-tuner`, delete
`/etc/systemd/system/webos-picture-tuner.service` and this folder.

## Where the advice comes from

All values are in one file, [`profiles/lg-oled.json`](profiles/lg-oled.json), with a link to the guide for each model.
Most are from [Tech Steve](https://techstevehd.com/tv-settings); for 2019–2021 also from
[Cura for the Gamer](https://curaforthegamer.com/optimize/optimize-your-lg-oled-tv-for-gaming). Where a model's own guide
says nothing about a setting, the value is the one for the C series of the same year.

Motion smoothing (TruMotion) is off in every mode: that is this project's choice. In Standard and Vivid only it and other
processing are turned off, and colors stay as they are. OLED brightness for regular (SDR) video depends on your room and is
never changed for you. These are starting points, not a calibration.

A wrong value, or a model that is missing? Edit that file and open a pull request, with a link to where the value is from.

TV control is the work of [bscpylgtv](https://github.com/chros73/bscpylgtv).

This project is not affiliated with LG or the authors of the guides. [MIT license](LICENSE).
