import unittest

from tuner import recommend, schema


class RecommendTest(unittest.TestCase):
    def setUp(self):
        self.profile = recommend.load_profile()

    def test_every_mode_exists(self):
        known = sum(schema.PICTURE_MODES.values(), [])
        self.assertLessEqual(set(self.profile["modes"]), set(known))

    def test_values_from_the_guide(self):
        film, bright = self.profile["modes"]["filmMaker"], self.profile["modes"]["expert1"]
        self.assertEqual((film["gamma"], bright["gamma"]), ("high2", "medium"))
        self.assertEqual(self.profile["modes"]["hdrGame"]["hdrDynamicToneMapping"], "HGIG")
        self.assertEqual(self.profile["modes"]["dolbyHdrCinema"]["backlight"], 100)
        self.assertEqual(film["colorTemperature"], "-50")

    def test_sdr_brightness_is_left_to_the_room(self):
        for mode in schema.PICTURE_MODES["sdr"]:
            self.assertNotIn("backlight", self.profile["modes"].get(mode, {}))

    def test_vivid_keeps_its_colors(self):
        self.assertEqual(set(self.profile["modes"]["vivid"]), {
            "truMotionMode", "noiseReduction", "mpegNoiseReduction", "smoothGradation", "superResolution"})

    def test_numbers_and_text_are_equal(self):
        picture = {"pictureMode": "dolbyHdrCinema", **self.profile["modes"]["dolbyHdrCinema"]}
        picture.update(backlight="100", contrast=100)
        self.assertEqual(recommend.differences(self.profile, picture), {})

    def test_differences(self):
        picture = {"pictureMode": "filmMaker", "sharpness": "10", "contrast": "85", "backlight": 45}
        self.assertEqual(recommend.differences(self.profile, picture), {"sharpness": "0"})

    def test_no_advice(self):
        self.assertIsNone(recommend.differences(self.profile, {"pictureMode": "sports"}))
