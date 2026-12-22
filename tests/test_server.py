import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tuner import recommend, schema
from tuner.app import App
from tuner.fake_tv import fake_tv
from tuner.server import WEB, allowed_host, serve
from tuner.undo import UndoLog


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tv = fake_tv()
        self.addCleanup(self.tv.close)
        app = App(self.tv, UndoLog(Path(tmp.name) / "m.json"), recommend.load_profiles(), settle=0.3)
        self.server = serve(app, 0, address="127.0.0.1")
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
        self.assertEqual(json.loads(self.call("/api/state")[1]), {"online": False})
        self.assertEqual(self.call("/api/set", {"key": "sharpness", "value": 1})[0], 502)

    def test_allowed_host(self):
        for ok in ("192.168.1.5:8080", "localhost:8080", "pi", "pi.local:80", "[::1]:8080", "tv.me.example"):
            self.assertTrue(allowed_host(ok, ["tv.me.example"]), ok)
        for bad in ("", None, "evil.example.com", "local.evil.com:8080"):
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
