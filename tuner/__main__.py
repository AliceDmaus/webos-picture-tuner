"""python -m tuner [--demo] | setup | check | remove"""
import argparse
import logging
import sys
import tempfile
from pathlib import Path

from . import config, recommend
from .app import App, Home
from .server import serve
from .tv import TV
from .undo import UndoLog


def demo():
    """Two pretend TVs, so that the list of TVs can be seen too."""
    from .fake_tv import FakeClient, fake_tv
    folder, profiles = Path(tempfile.mkdtemp()), recommend.load_profiles()
    second = FakeClient(mode="hdrGame", app="com.webos.app.hdmi1", board="HE_DTV_W24G_AFABATAA")
    tvs = {"tv1": fake_tv(), "tv2": fake_tv(second)}
    return Home({k: App(tv, UndoLog(folder / f"undo-{k}.json"), profiles) for k, tv in tvs.items()},
                {"tv1": "Living room", "tv2": "Bedroom"})


def home_of(tvs):
    data, profiles, apps = config.data_dir(), recommend.load_profiles(), {}
    for tv in tvs:
        # The first TV's file keeps the name it had when there could be only one.
        undo = UndoLog(data / ("undo.json" if tv["id"] == "tv1" else f"undo-{tv['id']}.json"))
        apps[tv["id"]] = App(TV(tv["ip"], tv["mac"], data / "keys.sqlite"), undo, profiles, model=tv["model"],
                             save_model=lambda model, tv_id=tv["id"]: config.update_tv(tv_id, model=model))
    return Home(apps, {tv["id"]: tv["name"] for tv in tvs}, lambda tv_id, name: config.update_tv(tv_id, name=name))


def run(args):
    if args.demo:
        home, settings = demo(), {"port": config.DEFAULT_PORT, "hosts": []}
    else:
        settings = config.load()
        home = home_of(settings["tvs"])
    port = args.port or settings["port"]
    server = serve(home, port, settings["hosts"])
    print(f"Open http://localhost:{port} here, or this computer's address with :{port} from a phone.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main():
    parser = argparse.ArgumentParser(prog="python -m tuner", description="Picture settings of an LG TV as a web page")
    parser.add_argument("--demo", action="store_true", help="run with a pretend TV")
    parser.add_argument("--port", type=int, help="port for the page (default 8080)")
    sub = parser.add_subparsers(dest="command")
    setup = sub.add_parser("setup", help="find the TV, pair with it and save its address")
    setup.add_argument("--ip", help="the TV's address, if it is not found by itself or to add one more TV")
    setup.add_argument("--all", action="store_true", help="add every TV that is found")
    setup.add_argument("--name", help="what to call the TV on the page, for example \"Bedroom\"")
    setup.add_argument("--mac", help="the TV's MAC address, if it is not found by itself")
    sub.add_parser("check", help="say whether the TVs answer and what they are")
    sub.add_parser("remove", help="forget a TV").add_argument("ip", help="its address")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.command:
            from . import setup as commands
            sys.exit({"setup": lambda: commands.setup(args.ip, args.mac, args.name, args.all), "check": commands.check,
                      "remove": lambda: commands.remove(args.ip)}[args.command]())
        run(args)
    except config.ConfigError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
