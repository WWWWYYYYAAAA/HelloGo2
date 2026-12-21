import time
import unittest
from dataclasses import replace
from math import nan

from source.hellogo2.control import Inputs, Pad
from source.hellogo2.dashboard import telemetry
from source.hellogo2.vision import Scene


class StatusTests(unittest.TestCase):
    def setUp(self):
        t = time.monotonic()
        scene = Scene(t, True, "palm", ((0.1, 0.2, 0.3, 0.4, 0.9),), b"jpeg")
        self.inputs = Inputs(Pad(t, 258), 2.0, t, 0, t, scene, 2, (0.1, 0.2, 0.3), 0.31)

    def test_state_and_frame(self):
        result = telemetry(self.inputs, "测试", "Hello", "eth0")
        self.assertEqual(result["command"], "Hello")
        self.assertEqual(result["pad"]["keys"], ["L1", "A"])
        self.assertEqual(result["sport"]["velocity"], [0.1, 0.2, 0.3])
        self.assertIn("image", result["camera"])
        self.assertEqual(result["camera"]["boxes"][0][-1], 0.9)
        again = telemetry(self.inputs, "", "", "", result["camera"]["stamp"])
        self.assertNotIn("image", again["camera"])

    def test_stale_data_hidden(self):
        old = time.monotonic() - 1
        inputs = replace(self.inputs, range_stamp=old, sport_stamp=old,
                         pad=Pad(old, 2), scene=Scene(old, jpeg=b"old"))
        result = telemetry(inputs, "", "", "")
        for key in ("pad", "camera", "sport", "distance"):
            self.assertIsNone(result[key])

    def test_nonfinite_data(self):
        inputs = replace(self.inputs, distance=nan, velocity=(nan, 0, 0))
        result = telemetry(inputs, "", "", "")
        self.assertIsNone(result["distance"])
        self.assertIsNone(result["sport"]["velocity"][0])
