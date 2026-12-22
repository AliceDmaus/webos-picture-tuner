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
        config.save(ip="192.0.2.5", mac="AA-BB-CC-00-11-22")
        self.assertEqual(config.load(), {"ip": "192.0.2.5", "mac": "aa:bb:cc:00:11:22", "port": 8080, "hosts": [],
                                         "model": None})
        with mock.patch.dict(os.environ, {"TV_IP": "192.0.2.6", "PORT": "9000"}):
            self.assertEqual((config.load()["ip"], config.load()["port"]), ("192.0.2.6", 9000))

    def test_save_keeps_other_values(self):
        config.save(ip="192.0.2.5", hosts=["tv.example.com"])
        config.save(ip="192.0.2.6", mac=None)
        self.assertEqual(config.load()["hosts"], ["tv.example.com"])

    def test_bad_values(self):
        for values in ({"ip": "tv"}, {"ip": "192.0.2.5", "mac": "12:34"}, {"ip": "192.0.2.5", "port": "x"}):
            (self.dir / "config.json").write_text(json.dumps(values))
            with self.assertRaises(config.ConfigError):
                config.load()
        (self.dir / "config.json").write_text("{")
        with self.assertRaises(config.ConfigError):
            config.load()
