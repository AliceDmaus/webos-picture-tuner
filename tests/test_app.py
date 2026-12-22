import tempfile
import unittest
from pathlib import Path

from tuner import recommend
from tuner.app import App
from tuner.fake_tv import fake_tv
from tuner.undo import UNDO_SECONDS, UndoLog


class AppTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "undo.json"
        self.clock = 1_000_000
        self.tv = fake_tv()
        self.addCleanup(self.tv.close)
        self.app = self.make()

    def make(self, **choice):
        undo = UndoLog(self.path, now=lambda: self.clock)
        return App(self.tv, undo, recommend.load_profiles(), settle=0.3, **choice)

    def differs(self):
        picture = self.app.state()["picture"]
        return recommend.differences(self.app.profile, picture)

    def test_the_model_is_guessed_until_chosen(self):
        self.assertEqual(self.app.state()["model"], {"key": "C2", "sure": False})
        saved = []
        self.app = self.make(save_model=saved.append)
        self.app.set_model("G5")
        self.assertEqual((self.app.state()["model"], saved), ({"key": "G5", "sure": True}, ["G5"]))
        self.assertEqual(self.app.state()["advice"]["values"]["colorTemperature"], "-40")
        with self.assertRaises(ValueError):
            self.app.set_model("C99")

    def test_a_saved_model_is_not_asked_for(self):
        self.tv.about = lambda: self.fail("asked")
        self.app = self.make(model="B4")
        self.assertEqual(self.app.state()["model"], {"key": "B4", "sure": True})

    def test_no_model_no_advice(self):
        self.app = self.make(model="none")
        self.assertEqual(self.app.state()["advice"]["values"], {})
        self.assertEqual(self.app.apply_advice()["applied"], 0)

    def test_a_saved_model_that_left_the_list_is_asked_again(self):
        self.app = self.make(model="C99")
        self.assertEqual(self.app.state()["model"], {"key": "C2", "sure": False})

    def test_the_page_works_when_the_tv_does_not_say_its_model(self):
        real, self.tv.about = self.tv.about, lambda: 1 / 0
        with self.assertLogs("tuner"):
            state = self.app.state()
        self.assertEqual(state["model"], {"key": None, "sure": False})
        self.assertTrue(state["picture"])
        self.tv.about = real
        self.assertEqual(self.app.state()["model"]["key"], "C2")

    def test_a_2019_tv_has_its_own_modes_and_values(self):
        self.app = self.make(model="C9")
        state = self.app.state()
        self.assertNotIn("filmMaker", state["pictureModes"]["sdr"])
        self.assertIn("clear", state["options"]["truMotionMode"][1])

    def test_apply_right_after_a_restart(self):
        self.assertGreater(self.app.apply_advice()["applied"], 0)

    def test_switching_a_mode_changes_no_settings(self):
        self.app.set("pictureMode", "expert1")
        self.assertIn("sharpness", self.differs())
        self.app.set("sharpness", 25)
        self.app.set("pictureMode", "filmMaker")
        self.app.set("pictureMode", "expert1")
        self.assertEqual(self.tv.picture()["sharpness"], "25")

    def test_a_mode_the_tv_does_not_take(self):
        real = self.tv.set_picture
        self.tv.set_picture = lambda values: None
        with self.assertRaises(RuntimeError):
            self.app.set("pictureMode", "hdrGame")
        self.tv.set_picture = real

    def test_undo_works_after_a_restart_and_once(self):
        self.app.apply_advice()
        self.app = self.make()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture()["sharpness"], "10")
        with self.assertRaises(ValueError):
            self.app.undo_advice()

    def test_opening_the_page_changes_nothing(self):
        before = self.tv.picture()
        self.app.state()
        self.assertEqual(self.tv.picture(), before)

    def test_inputs_are_apart(self):
        self.app.apply_advice()
        self.tv.fake.current = "com.webos.app.hdmi1"
        self.assertFalse(self.app.state()["advice"]["undo"])

    def test_apply_by_button_and_undo_keeps_a_later_change(self):
        before = self.tv.picture()
        self.app.apply_advice()
        self.assertEqual(self.differs(), {})
        self.app.set("contrast", 90)
        self.app.set("sharpness", 5)
        self.app.undo_advice()
        after = self.tv.picture()
        self.assertEqual((after["contrast"], after["sharpness"]), ("90", "5"))
        self.assertEqual(after["truMotionMode"], before["truMotionMode"])

    def test_nothing_to_apply(self):
        self.app.apply_advice()
        self.assertEqual(self.app.apply_advice(), {"applied": 0, "refused": []})
        self.assertTrue(self.app.state()["advice"]["undo"])

    def test_a_setting_the_tv_refuses_is_named(self):
        self.tv.fake.ignored = {"peakBrightness", "smoothGradation"}
        self.assertEqual(self.app.apply_advice()["refused"], ["smoothGradation"])

    def test_failure_half_way_can_be_undone(self):
        before, real = self.tv.picture(), self.tv.set_picture

        def half(values):
            real({"sharpness": values["sharpness"]})
            raise RuntimeError("lost")
        self.tv.set_picture = half
        with self.assertRaises(RuntimeError):
            self.app.apply_advice()
        self.tv.set_picture = real
        self.app.undo_advice()
        self.assertEqual(self.tv.picture(), before)

    def test_applying_again_keeps_what_the_first_time_changed(self):
        before = self.tv.picture()
        self.app.apply_advice()
        self.app.set("sharpness", 5)
        self.app.apply_advice()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture(), {**before, "sharpness": "5"})

    def test_applying_again_after_a_failure_half_way(self):
        before, real = self.tv.picture(), self.tv.set_picture

        def half(values):
            real({"sharpness": values["sharpness"]})
            raise RuntimeError("lost")
        self.tv.set_picture = half
        with self.assertRaises(RuntimeError):
            self.app.apply_advice()
        self.tv.set_picture = real
        self.app.apply_advice()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture(), before)

    def test_applying_again_after_the_remote_was_used(self):
        before = self.tv.picture()
        self.app.apply_advice()
        self.tv.set_picture({"sharpness": "5"})  # past the page
        self.app.apply_advice()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture(), {**before, "sharpness": "5"})

    def test_applying_the_advice_for_another_model_on_top(self):
        before = self.tv.picture()
        self.app.set_model("C2")
        self.app.apply_advice()
        first = self.tv.picture()
        self.app.set_model("G5")
        self.app.apply_advice()
        self.assertNotEqual(self.tv.picture(), first)
        self.app.undo_advice()
        self.assertEqual(self.tv.picture(), before)

    def test_what_the_tv_did_not_put_back_can_be_tried_again(self):
        before = self.tv.picture()
        self.app.apply_advice()
        self.tv.fake.ignored = {"sharpness"}
        self.assertEqual(self.app.undo_advice()["refused"], ["sharpness"])
        self.assertTrue(self.app.state()["advice"]["undo"])
        self.tv.fake.ignored = set()
        self.assertEqual(self.app.undo_advice(), {"applied": 1, "refused": []})
        self.assertEqual(self.tv.picture(), before)
        self.assertFalse(self.app.state()["advice"]["undo"])

    def test_a_change_the_tv_ignores_is_named(self):
        self.tv.fake.ignored = {"sharpness", "soundMode"}
        self.assertEqual(self.app.set("sharpness", 5), {"refused": ["sharpness"]})
        self.assertEqual(self.app.set("soundMode", "movie"), {"refused": ["soundMode"]})
        self.assertEqual(self.app.set("contrast", 90), {"refused": []})
        self.assertEqual(self.app.set("soundMode", "standard"), {"refused": []})

    def test_a_change_the_tv_ignores_can_still_be_undone(self):
        self.app.apply_advice()
        self.tv.fake.ignored = {"sharpness"}
        self.app.set("sharpness", 5)
        self.tv.fake.ignored = set()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture()["sharpness"], "10")

    def test_a_log_of_an_earlier_version_can_be_undone(self):
        self.path.write_text('{"hdmi3/filmMaker": {"at": %d, "before": {"sharpness": "7"}}}' % self.clock)
        self.app = self.make()
        self.app.apply_advice()
        self.app.undo_advice()
        self.assertEqual(self.tv.picture()["sharpness"], "7")

    def test_undo_expires(self):
        self.app.apply_advice()
        self.clock += UNDO_SECONDS + 1
        self.assertFalse(self.app.state()["advice"]["undo"])

    def test_mode_without_advice(self):
        self.app.set("pictureMode", "sports")
        self.assertEqual(self.differs(), {})
        self.assertEqual(self.app.apply_advice()["applied"], 0)

    def test_damaged_log_starts_empty(self):
        for text in ("{", "[]", '{"a": 1}'):
            self.path.write_text(text)
            self.assertEqual(UndoLog(self.path).values("a"), {})

    def test_bad_input(self):
        for key, value in (("contrast", 101), ("contrast", "x"), ("gamma", "2.2"), ("nope", 1),
                           ("pictureMode", "nope"), ("soundMode", "nope"), (None, None)):
            with self.assertRaises(ValueError):
                self.app.set(key, value)
        with self.assertRaises(ValueError):
            self.app.action("explode")
