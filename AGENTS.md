# For AI agents

`README.md` says what this is. This file says how to install it for someone, and how to work on the code.

## Installing it for a person

Ask only what you cannot find out: which always-on machine to use and how to reach it. It must be in the same network
as the TV. Linux with systemd: use `install.sh`. Docker on Linux: use `compose.yaml` (commands in the README).

1. **Before you start,** ask the person to turn the TV on and stay near it with the remote. One step needs them.
2. Clone the repository to a permanent folder on that machine, as a normal user, not root.
3. Check that port 8080 is free (`ss -ltn`). If not, create `data/config.json` with `{"port": 8090}` first;
   setup keeps it.
4. Tell the person: "In a moment the TV will show a request. Press Accept." Then run `./install.sh`. It never asks
   questions in the terminal, waits up to 90 seconds for that press, and may ask for the sudo password.
   - Exit code 2 means the person or you must do something; the output says what. Several TVs found: ask which one, then
     `./install.sh --ip ADDRESS`. Not accepted in time: warn the person again and rerun. Rerunning is safe.
   - `sudo apt install python3-venv` if it says the venv module is missing.
5. Check the result, and do not report success without it:
   - `.venv/bin/python -m tuner check` prints the model and "settings read", exit code 0.
   - `curl -s http://localhost:8080/api/state` has `"online": true`.
6. Tell the person the address to open on the phone (`http://MACHINE_ADDRESS:8080`), that "Add to Home Screen" makes it
   open like an app, and that a fixed address for the TV in the router keeps it working.

Do not:
- change picture settings to test. Reading is enough; the person's settings are theirs;
- turn the TV off and on without asking: someone may be watching;
- open the port to the internet or set up a public tunnel: there is no password;
- print, copy or commit anything from `data/`: `keys.sqlite` lets its holder control the TV.

## Working on the code

- `tuner/tv.py`: the TV over one connection. `tuner/recommend.py`, `tuner/undo.py`: advice and taking it back.
  `tuner/app.py`: joins them. `tuner/server.py`: HTTP. `tuner/web/index.html`: the whole page, no build step.
- `profiles/lg-c2.json`: recommended values. Each must come from the source it names. Do not add a value from memory.
- Never apply advice by itself. The TV does not say whether a mode was adjusted (`pictureSettingModified` is refused on
  a C2 with webOS 7), so the page cannot know what it would overwrite.
- Every text a reader sees exists in English and Russian (`I18N` in the page).
- Python 3.9, standard library plus bscpylgtv. Tests need no TV: `.venv/bin/python -m unittest`.
- See the page with a pretend TV: `.venv/bin/python -m tuner --demo --port 8099`.
