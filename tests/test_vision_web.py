"""独立 YOLO 页面应当只处理相机数据。无需真机或手势模型。"""

import sys
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from scripts import download_models
from source.hellogo2.dashboard import telemetry
from source.hellogo2.vision import Detector, Scene


class VisionWebTests(unittest.TestCase):
    def test_download_only_yolo(self):
        with patch.object(download_models, "MODELS", {"gesture_recognizer.task": ("", "")}), \
                patch.object(download_models, "urlopen") as download:
            download_models.prepare(Path("."), yolo_only=True)
            download.assert_not_called()

    def test_yolo_detects_near_person_without_mediapipe(self):
        import numpy as np

        rows = np.zeros((1, 84, 3), dtype=np.float32)
        # 640 × 480 输入补边后，纵向偏移为 80。
        rows[0, :5, 0] = [320, 320, 320, 360, 0.95]
        rows[0, :5, 1] = [321, 321, 320, 360, 0.85]
        rows[0, :6, 2] = [100, 200, 100, 150, 0.65, 0.9]
        with ExitStack() as stack, patch("cv2.dnn.readNetFromONNX") as net, \
                patch.dict(sys.modules, {"mediapipe": None}):
            net.return_value.forward.return_value = rows
            model = Detector(Path("models"), stack, yolo_only=True, backend="opencv")
            scene = model.detect(np.zeros((480, 640, 3), dtype=np.uint8), 1)
        self.assertTrue(scene.person)
        self.assertEqual(scene.gesture, "")
        self.assertEqual(len(scene.boxes), 1)
        self.assertEqual(scene.boxes[0][:4], (0.25, 0.125, 0.5, 0.75))
        self.assertGreater(scene.inference_ms, 0)

    def test_opencv_threads_on_pc2_and_desktop(self):
        for arch, cores, expected in (("aarch64", 8, 6), ("arm64", 6, 4),
                                      ("aarch64", 4, 2), ("x86_64", 16, 2)):
            with self.subTest(arch=arch, cores=cores), ExitStack() as stack:
                stack.enter_context(patch("cv2.dnn.readNetFromONNX"))
                threads = stack.enter_context(patch("cv2.setNumThreads"))
                stack.enter_context(patch("platform.machine", return_value=arch))
                stack.enter_context(patch("os.cpu_count", return_value=cores))
                Detector(Path("models"), stack, yolo_only=True, backend="opencv")
                threads.assert_called_once_with(expected)

    def test_smaller_box_after_tilt_is_not_a_departure(self):
        import numpy as np
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        close = [(20, 5, 42, 84, .92)]
        smaller = [(25, 10, 24, 45, .83)]
        with ExitStack() as stack, patch("cv2.dnn.readNetFromONNX"):
            detector = Detector(Path("models"), stack, yolo_only=True, backend="opencv")
            with patch.object(detector, "people", side_effect=[
                    smaller, close, smaller, [], smaller, smaller, smaller]):
                flags = [detector.detect(frame, t).person for t in (0, 1, 2, 3, 4, 6, 9.1)]
        self.assertEqual(flags, [False, True, True, False, True, True, False])

    def test_video_without_sport_or_pad(self):
        from source.hellogo2.control import Inputs

        scene = Scene(time.monotonic(), jpeg=b"jpg", inference_ms=42.5)
        state = telemetry(Inputs(scene=scene), "数据正常", "只读", "eth0")
        self.assertEqual(state["camera"]["inference_ms"], 42.5)
        self.assertIsNone(state["sport"])
        self.assertIsNone(state["pad"])
