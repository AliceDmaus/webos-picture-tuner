import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tuner import recommend, schema
from tuner.app import App, Home
from tuner.fake_tv import FakeClient, fake_tv
from tuner.server import WEB, allowed_host, serve
from tuner.undo import UndoLog


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tv = fake_tv()
        self.addCleanup(self.tv.close)
        self.other = fake_tv(FakeClient(mode="hdrGame", board="HE_DTV_W24G_AFABATAA"))
        self.addCleanup(self.other.close)
        self.names = []
        self.home = Home({k: App(tv, UndoLog(Path(tmp.name) / k), recommend.load_profiles(), settle=0.3)
                          for k, tv in (("tv1", self.tv), ("tv2", self.other))},
                         {"tv2": "Bedroom"}, lambda tv, name: self.names.append((tv, name)))
        self.server = serve(self.home, 0, address="127.0.0.1")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def call(self, path, body=None, headers=None):
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_page_and_files(self):
        for path in ("/", "/icon.png", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/manifest.json", "/api/schema"):
            self.assertEqual(self.call(path)[0], 200, path)
        self.assertEqual(self.call("/../tv.py")[0], 404)

    def state(self, tv=None):
        return json.loads(self.call("/api/state" + (f"?tv={tv}" if tv else ""))[1])

    def test_two_tvs(self):
        first, second = self.state(), self.state("tv2")
        self.assertEqual((first["tv"], first["picture"]["pictureMode"], first["model"]["key"]), ("tv1", "filmMaker", "C2"))
        self.assertEqual((second["tv"], second["picture"]["pictureMode"], second["model"]["key"]), ("tv2", "hdrGame", "C4"))
        self.assertEqual([t["label"] for t in second["tvs"]], ["LG C2 (2022)", "Bedroom"])
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": 3, "tv": "tv2"})[0], 200)
        self.assertEqual((self.state()["picture"]["sharpness"], self.state("tv2")["picture"]["sharpness"]), ("10", "3"))
        self.call("/api/recommend/apply", {"tv": "tv2"})
        self.assertEqual((self.state()["advice"]["undo"], self.state("tv2")["advice"]["undo"]), (False, True))

    def test_a_tv_that_left_the_list(self):
        self.assertEqual(self.state("tv9")["tv"], "tv1")
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": 3, "tv": "tv9"})[0], 400)

    def test_a_tv_that_fails_keeps_the_list(self):
        self.tv.state = lambda: 1 / 0
        with self.assertLogs("tuner"):
            state = self.state()
        self.assertEqual((state["online"], len(state["tvs"])), (False, 2))
        self.assertIn("zero", state["error"])

    def test_names(self):
        self.assertEqual(self.call("/api/name", {"name": "  Living   room ", "tv": "tv1"})[0], 200)
        self.assertEqual([t["label"] for t in self.state()["tvs"]], ["Living room", "Bedroom"])
        self.call("/api/name", {"name": "Bedroom", "tv": "tv1"})
        self.assertEqual([t["label"] for t in self.state()["tvs"]], ["Bedroom", "Bedroom · 2"])
        self.call("/api/name", {"name": " ", "tv": "tv1"})
        self.assertEqual(self.names, [("tv1", "Living room"), ("tv1", "Bedroom"), ("tv1", None)])
        for bad in ("x" * 41, None, 5):
            self.assertEqual(self.call("/api/name", {"name": bad})[0], 400)

    def test_head_sends_no_body(self):
        req = urllib.request.Request(self.base + "/apple-touch-icon.png", method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertGreater(int(r.headers["Content-Length"]), 1000)
            self.assertIn("max-age", r.headers["Cache-Control"])
            self.assertEqual(r.read(), b"")

    def test_change_and_read_back(self):
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": "3"})[0], 200)
        self.assertEqual(json.loads(self.call("/api/state")[1])["picture"]["sharpness"], "3")

    def test_advice(self):
        code, body = self.call("/api/recommend/apply", {})
        self.assertEqual(code, 200)
        self.assertGreater(json.loads(body)["applied"], 0)
        self.assertEqual(self.call("/api/recommend/undo", {})[0], 200)
        self.assertEqual(self.call("/api/recommend/undo", {})[0], 400)

    def test_refusals(self):
        change = {"key": "sharpness", "value": "3"}
        self.assertEqual(self.call("/api/set", change, {"Host": "evil.example.com"})[0], 403)
        self.assertEqual(self.call("/api/state", None, {"Host": "evil.example.com"})[0], 403)
        self.assertEqual(self.call("/api/set", change, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.call("/api/set", b"{")[0], 400)
        self.assertEqual(self.call("/api/set", b"[1]")[0], 400)
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": 51})[0], 400)
        self.assertEqual(self.call("/api/nope", {})[0], 404)
        self.assertEqual(self.tv.picture()["sharpness"], "10")

    def test_tv_off(self):
        self.tv.fake.on = self.tv.fake.connected = False
        self.assertFalse(self.state()["online"])
        self.assertEqual(len(self.state()["tvs"]), 2)
        self.assertTrue(self.state("tv2")["online"])
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": 1})[0], 502)

    def test_allowed_host(self):
        for ok in ("192.168.1.5:8080", "localhost:8080", "pi", "pi.local:80", "pi.fritz.box:8080", "[::1]:8080", "tv.me.example"):
            self.assertTrue(allowed_host(ok, ["tv.me.example"]), ok)
        for bad in ("", None, "evil.example.com", "local.evil.com:8080", "evilfritz.box", "fritz.box.evil.com"):
            self.assertFalse(allowed_host(bad), bad)


class PageTest(unittest.TestCase):
    def test_every_setting_is_named_in_both_languages(self):
        page = (WEB / "index.html").read_text(encoding="utf-8")
        tables = re.findall(r"^    labels: \{(.*?)^    \},", page, re.S | re.M)
        self.assertEqual(len(tables), 2)
        for table in tables:
            for key in [*schema.PICTURE, "pictureMode", "soundMode"]:
                self.assertRegex(table, rf"\b{key}: \[")

    def test_every_mode_is_named_in_both_languages(self):
        page = (WEB / "index.html").read_text(encoding="utf-8")
        tables = re.findall(r"pictureMode: modeNames\(\{(.*?)\}\)", page, re.S)
        self.assertEqual(len(tables), 2)
        for table in tables:
            names = set(re.findall(r"(\w+):'", table)) | {"standard"}
            for mode in sum(schema.PICTURE_MODES.values(), []):
                short = re.sub(r"^(hdr|dolbyHdr)(.)", lambda m: m[2].lower(), mode)
                self.assertIn(short, names, mode)

    def test_every_sound_mode_is_named_in_both_languages(self):
        page = (WEB / "index.html").read_text(encoding="utf-8")
        tables = re.findall(r"soundMode: \{(.*?)\}", page, re.S)
        self.assertEqual(len(tables), 2)
        for table in tables:
            for mode in schema.SOUND_MODES:
                self.assertIn(f"{mode}:'", table)
