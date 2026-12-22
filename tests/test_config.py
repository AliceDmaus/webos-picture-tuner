import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tuner import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"TUNER_DATA": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        for name in ("TV_IP", "TV_MAC", "PORT"):
            os.environ.pop(name, None)

    def test_missing_says_what_to_run(self):
        with self.assertRaisesRegex(config.ConfigError, "setup"):
            config.load()

    def test_file_and_environment(self):
        self.write({"tvs": [{"id": "tv1", "ip": "192.0.2.5", "mac": "AA-BB-CC-00-11-22"}, {"id": "tv2", "ip": "192.0.2.7"}]})
        first = {"id": "tv1", "name": None, "ip": "192.0.2.5", "mac": "aa:bb:cc:00:11:22", "model": None}
        self.assertEqual(config.load(), {"port": 8080, "hosts": [], "tvs": [
            first, {"id": "tv2", "name": None, "ip": "192.0.2.7", "mac": None, "model": None}]})
        with mock.patch.dict(os.environ, {"TV_IP": "192.0.2.6", "PORT": "9000"}):
            loaded = config.load()
        self.assertEqual(([tv["ip"] for tv in loaded["tvs"]], loaded["port"]), (["192.0.2.6", "192.0.2.7"], 9000))

    def test_only_the_environment(self):
        with mock.patch.dict(os.environ, {"TV_IP": "192.0.2.6", "TV_MAC": "aabbcc000001"}):
            self.assertEqual([(tv["id"], tv["mac"]) for tv in config.load()["tvs"]], [("tv1", "aa:bb:cc:00:00:01")])

    def write(self, values):
        (self.dir / "config.json").write_text(json.dumps(values))

    def test_the_file_of_the_first_version(self):
        self.write({"ip": "192.0.2.5", "mac": "aa:bb:cc:00:11:22", "model": "C2", "port": 8090, "hosts": ["tv.example.com"]})
        self.assertEqual(config.load()["tvs"], [
            {"id": "tv1", "name": None, "ip": "192.0.2.5", "mac": "aa:bb:cc:00:11:22", "model": "C2"}])
        config.save_tv("192.0.2.7", None, "Bedroom")
        loaded = config.load()
        self.assertEqual([(tv["id"], tv["name"], tv["model"]) for tv in loaded["tvs"]],
                         [("tv1", None, "C2"), ("tv2", "Bedroom", None)])
        self.assertEqual((loaded["port"], loaded["hosts"]), (8090, ["tv.example.com"]))

    def test_a_tv_that_moved_is_the_same_tv(self):
        config.save_tv("192.0.2.5", "aa:bb:cc:00:11:22", "Living room")
        self.assertFalse(config.save_tv("192.0.2.9", "aa:bb:cc:00:11:22")[1])
        self.assertFalse(config.save_tv("192.0.2.9")[1])
        self.assertEqual([(tv["ip"], tv["name"]) for tv in config.load()["tvs"]], [("192.0.2.9", "Living room")])

    def test_update_and_remove(self):
        config.save_tv("192.0.2.5")
        config.save_tv("192.0.2.6")
        config.save_tv("192.0.2.7")
        config.update_tv("tv2", model="C5", name="Kitchen")
        config.update_tv("tv2", name=None)
        self.assertEqual([(tv["model"], tv["name"]) for tv in config.load()["tvs"]], [(None, None), ("C5", None), (None, None)])
        self.assertTrue(config.remove_tv("192.0.2.5"))
        self.assertFalse(config.remove_tv("192.0.2.5"))
        config.save_tv("192.0.2.8")
        self.assertEqual([tv["id"] for tv in config.load()["tvs"]], ["tv2", "tv3", "tv1"])

    def test_bad_values(self):
        for values in ({"tvs": [{"id": "a", "ip": "192.0.2.5"}, {"id": "a", "ip": "192.0.2.6"}]}, {"ip": "tv"}, {"ip": "192.0.2.5", "mac": "12:34"}, {"ip": "192.0.2.5", "port": "x"}):
            (self.dir / "config.json").write_text(json.dumps(values))
            with self.assertRaises(config.ConfigError):
                config.load()
        (self.dir / "config.json").write_text("{")
        with self.assertRaises(config.ConfigError):
            config.load()
