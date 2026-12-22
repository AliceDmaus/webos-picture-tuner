import tempfile
import time
import unittest

from tuner import tv as tvmod
from tuner.fake_tv import FakeClient, PyLGTVCmdError, fake_tv
from tuner.tv import NotPaired, Offline, describe, input_key


class TVTest(unittest.TestCase):
    def setUp(self):
        self.tv = fake_tv()
        self.addCleanup(self.tv.close)

    def test_state_has_everything_over_one_connection(self):
        s = self.tv.state()
        self.tv.state()
        self.assertTrue(s["online"])
        self.assertEqual(s["picture"]["pictureMode"], "filmMaker")
        self.assertEqual(s["picture"]["truMotionMode"], "cinemaClear")
        self.assertEqual(s["now"]["input"], {"port": 3, "name": "Streaming Box"})
        self.assertEqual(s["now"]["arcDevice"], "Sound Bar")
        self.assertEqual(self.tv.fake.connects, 1)

    def test_off_and_standby_are_offline(self):
        self.tv.fake.power = "Active Standby"
        self.assertEqual(self.tv.state(), {"online": False})
        self.tv.fake.on = False
        self.tv.run(self.tv._drop())
        self.assertEqual(self.tv.state(), {"online": False})
        with self.assertRaises(Offline):
            self.tv.set_picture({"contrast": "85"})

    def test_screen_off_is_still_online(self):
        self.tv.screen(False)
        self.assertEqual(self.tv.state()["power"], "Screen Off")

    def test_dropped_connection_is_opened_again(self):
        self.tv.state()
        self.tv.fake.fail_next = True
        self.assertTrue(self.tv.state()["online"])
        self.assertEqual(self.tv.fake.connects, 2)

    def test_turning_on_does_not_wait_for_a_stuck_read(self):
        import threading
        self.tv.fake.hang = True
        old, tvmod.REQUEST_TIMEOUT = tvmod.REQUEST_TIMEOUT, 0.5
        self.addCleanup(setattr, tvmod, "REQUEST_TIMEOUT", old)
        reader = threading.Thread(target=self.tv.state)
        reader.start()
        start = time.monotonic()
        self.tv.turn_on()
        self.assertLess(time.monotonic() - start, 0.2)
        reader.join()

    def test_a_silent_tv_is_offline(self):
        self.tv.fake.hang = True
        old, tvmod.REQUEST_TIMEOUT = tvmod.REQUEST_TIMEOUT, 0.1
        self.addCleanup(setattr, tvmod, "REQUEST_TIMEOUT", old)
        self.assertEqual(self.tv.state(), {"online": False})

    def test_a_model_without_some_settings_still_shows_the_rest(self):
        self.tv.fake.refused = {"truMotionMode", "peakBrightness"}
        picture = self.tv.state()["picture"]
        self.assertNotIn("truMotionMode", picture)
        self.assertEqual(picture["contrast"], "85")

    def test_not_paired(self):
        self.tv.fake.paired = False
        with self.assertRaises(NotPaired):
            self.tv.state()

    def test_trumotion_is_tied_to_the_current_app(self):
        self.tv.set_picture({"truMotionMode": "off", "sharpness": "0"})
        picture = self.tv.picture()
        self.assertEqual((picture["truMotionMode"], picture["sharpness"]), ("off", "0"))

    def test_standby_is_off_not_an_error(self):
        self.tv.fake.busy = 1
        self.assertEqual(self.tv.state(), {"online": False})
        self.assertTrue(self.tv.state()["online"])

    def test_about_without_permission_to_read_the_model(self):
        self.assertEqual(self.tv.about(), {"model": "DEMO", "modelName": None, "board": "HE_DTV_W22O_AFABATAA",
                                           "firmware": "0.0"})

    def test_about_without_permission_to_read_the_firmware(self):
        async def refused(): raise PyLGTVCmdError("401 insufficient permissions")
        async def system(): return {"modelName": "OLED65G39LA"}
        self.tv.fake.get_software_info, self.tv.fake.get_system_info = refused, system
        self.assertEqual(self.tv.about(), {"model": "OLED65G39LA", "modelName": "OLED65G39LA", "board": None,
                                           "firmware": None})

    def test_pairing_sends_no_signature_and_keeps_every_permission(self):
        from bscpylgtv.manifest import MANIFEST
        with tempfile.TemporaryDirectory() as folder:
            client = self.tv.run(tvmod.real_client("192.0.2.1", folder + "/keys.sqlite"))
        sent = client.registration_msg()["payload"]["manifest"]
        self.assertFalse({"signed", "signatures"} & set(sent))
        self.assertEqual(set(sent["permissions"]), {*MANIFEST["permissions"], *MANIFEST["signed"]["permissions"]})
        self.assertIn("signed", MANIFEST)  # the library's own copy stays as it was

    def test_turn_off(self):
        self.tv.turn_off()
        self.assertEqual(self.tv.state(), {"online": False})
        self.tv.turn_on()
        self.assertTrue(self.tv.state()["online"])


class PureTest(unittest.TestCase):
    def test_input_key(self):
        self.assertEqual(input_key("com.webos.app.hdmi1"), "hdmi1")
        self.assertEqual(input_key("netflix"), "netflix")
        self.assertEqual(input_key(None), "unknown")

    def test_describe_without_inputs(self):
        self.assertIsNone(describe("netflix", "tv_speaker", [])["input"])

    def test_wake_needs_a_mac(self):
        with self.assertRaises(ValueError):
            tvmod.wake(None)
