import asyncio
import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from tuner import config, setup
from tuner.fake_tv import FakeClient, fake_tv


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"TUNER_DATA": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        for name in ("TV_IP", "TV_MAC", "PORT"):
            os.environ.pop(name, None)
        self.client = FakeClient()

    def go(self, *args, found=("192.0.2.7",), mac="aa:bb:cc:00:11:22", answers=True):
        async def make(ip, key_file):
            return self.client

        async def reach(ip):
            return answers
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = setup.setup(*args, search=lambda: list(found), mac_of=lambda ip: mac, make_client=make, answers=reach)
        return code, out.getvalue()

    def test_finds_pairs_and_saves(self):
        self.client.paired = False

        async def accept():
            self.client.paired = self.client.connected = True
        self.client.connect = accept
        code, text = self.go()
        self.assertEqual(code, 0)
        self.assertIn("ACCEPT", text)
        self.assertEqual(config.load()["mac"], "aa:bb:cc:00:11:22")

    def test_none_and_several(self):
        self.assertEqual(self.go(found=())[0], 2)
        code, text = self.go(found=("192.0.2.7", "192.0.2.8"))
        self.assertEqual(code, 2)
        self.assertIn("192.0.2.8", text)

    def test_off(self):
        self.assertEqual(self.go("192.0.2.9", answers=False)[0], 2)

    def test_refused_or_ignored_saves_nothing(self):
        async def refuse():
            raise RuntimeError("Unable to pair")

        async def ignore():
            await asyncio.sleep(60)
        self.client.connect = refuse
        self.assertEqual(self.go()[0], 2)
        self.client.connect = ignore
        with mock.patch.object(setup, "PAIR_SECONDS", 0.05):
            self.assertEqual(self.go()[0], 2)
        with self.assertRaises(config.ConfigError):
            config.load()

    def test_without_mac(self):
        code, text = self.go(mac=None)
        self.assertEqual(code, 0)
        self.assertIn("--mac", text)

    def test_mac_tables(self):
        linux = "192.0.2.70  0x1 0x2 aa:bb:cc:00:00:01 * eth0\n192.0.2.7  0x1 0x2 aa:bb:cc:00:00:02 * eth0"
        self.assertEqual(setup.mac_from_table(linux, "192.0.2.7"), "aa:bb:cc:00:00:02")
        self.assertEqual(setup.mac_from_table("? (192.0.2.7) at aa:bb:cc:0:0:2 on en0", "192.0.2.7"), "aa:bb:cc:00:00:02")
        self.assertIsNone(setup.mac_from_table("192.0.2.7 0x1 0x0 00:00:00:00:00:00 * eth0", "192.0.2.7"))

    def test_check(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(setup.check(fake_tv()), 0)
            client = FakeClient()
            client.on = False
            self.assertEqual(setup.check(fake_tv(client)), 1)
        self.assertIn("DEMO", out.getvalue())
