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

    def make(self):
        undo = UndoLog(self.path, now=lambda: self.clock)
        return App(self.tv, undo, recommend.load_profile(), settle=0.3)

    def differs(self):
        return recommend.differences(self.app.profile, self.app.state()["picture"])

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

    def test_undo_expires(self):
        self.app.apply_advice()
        self.clock += UNDO_SECONDS + 1
        self.assertFalse(self.app.state()["advice"]["undo"])

    def test_mode_without_advice(self):
        self.app.set("pictureMode", "sports")
        self.assertIsNone(self.differs())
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
