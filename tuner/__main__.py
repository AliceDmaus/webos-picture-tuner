"""python -m tuner [--demo] | setup | check"""
import argparse
import logging
import sys
import tempfile
from pathlib import Path

from . import config, recommend
from .app import App
from .server import serve
from .tv import TV
from .undo import UndoLog


def run(args):
    if args.demo:
        from .fake_tv import fake_tv
        tv, settings = fake_tv(), {"port": config.DEFAULT_PORT, "hosts": []}
        undo = UndoLog(Path(tempfile.mkdtemp()) / "undo.json")
        choice = {}
    else:
        settings = config.load()
        tv = TV(settings["ip"], settings["mac"], config.data_dir() / "keys.sqlite")
        undo = UndoLog(config.data_dir() / "undo.json")
        choice = {"model": settings["model"], "save_model": lambda model: config.save(model=model)}
    port = args.port or settings["port"]
    server = serve(App(tv, undo, recommend.load_profiles(), **choice), port, settings["hosts"])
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
    setup.add_argument("--ip", help="the TV's address, if it is not found by itself or there are several")
    setup.add_argument("--mac", help="the TV's MAC address, if it is not found by itself")
    sub.add_parser("check", help="say whether the TV answers and what it is")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.command:
            from . import setup as commands
            sys.exit(commands.setup(args.ip, args.mac) if args.command == "setup" else commands.check())
        run(args)
    except config.ConfigError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
