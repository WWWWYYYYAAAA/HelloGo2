"""离线核对后端选择、手指几何规则和多人的跟踪隔离。"""
import math
import unittest
from contextlib import ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from source.hellogo2.backends import LegacyHands, TorchYolo, hand_label
from source.hellogo2.vision import Camera, Detector, classify


def pose(fingers=(), thumb=0):
    pts = [SimpleNamespace(x=.5, y=.6) for _ in range(21)]
    pts[0].y = .8
    for i in range(4):
        for j in range(4):
            tip = 8 + i * 4
            pt = pts[tip - 3 + j]
            pt.x = .38 + i * .12
            pt.y = .6 - j * .07 if i in fingers else (.6, .53, .6, .65)[j]
    pts[3].x = pts[4].x = .31
    pts[3].y -= .10 * thumb
    pts[4].y -= .20 * thumb
    return pts


class Backends(unittest.TestCase):
    def test_shapes(self):
        for points, expected in [(pose(range(4)), "Open_Palm"), (pose([0, 1]), "Victory"),
                                 (pose([0]), "Pointing_Up"), (pose(), "Closed_Fist"),
                                 (pose(thumb=1), "Thumb_Up"), (pose(thumb=-1), "Thumb_Down"),
                                 (pose([1, 3]), ""), ([], "")]:
            with self.subTest(label=expected):
                self.assertEqual(hand_label(points, 640, 480), expected)
        bad = pose()
        bad[0].x = math.nan
        self.assertEqual(hand_label(bad, 640, 480), "")

    def test_heart_uses_two_landmark_sets(self):
        a,b = pose(),pose()
        a[0].x, b[0].x = .18,.82
        for p in (a,b):
            p[4].x = p[8].x = .5
            p[8].y = .31
        self.assertEqual(classify([a,b], [hand_label(p, 400, 400) for p in (a,b)]), "heart")

    def test_different_people_do_not_share_tracking(self):
        h = LegacyHands.__new__(LegacyHands)
        h.tracker, h.static, h.previous = Mock(), Mock(), None
        for model in (h.tracker, h.static):
            model.process.return_value = SimpleNamespace(multi_hand_landmarks=None)
        for box in [(0,0,100,100), (1,1,100,100), (300,0,100,100), None, None]:
            self.assertEqual(h.recognize(Mock(), box), ([], []))
        self.assertEqual(h.tracker.reset.call_count, 2)
        self.assertEqual(h.static.process.call_count, 2)

    def test_default_no_silent_fallback(self):
        with ExitStack() as stack, patch("source.hellogo2.vision.TorchYolo") as yolo, \
                patch("source.hellogo2.vision.LegacyHands") as hands:
            yolo.return_value.device = "cuda:0"
            camera = Camera(Path("models"))
            detector = camera._detector(stack)
            self.assertEqual((detector.backend, detector.device), ("torch", "cuda:0"))
            yolo.assert_called_once_with(Path("models/yolov8n.pt"), "auto")
            hands.assert_called_once_with(stack)
            hands.side_effect = RuntimeError("no hands")
            with self.assertRaisesRegex(RuntimeError, "no hands"):
                camera._detector(stack)

    def test_basic_monitor_without_weights(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            self.assertIsNone(Camera(Path(tmp), preview=True)._detector(stack))

    def test_fusion_runs_on_target_and_invalid_output_reloads_clean_weights(self):
        import numpy as np

        torch = Mock()
        torch.cuda.is_available.return_value = True
        torch.inference_mode.side_effect = nullcontext
        calls = []

        class Model:
            def __init__(self):
                self.fused = False

            def to(self, device):
                self.device = device
                calls.append(("to", device))
                return self

            def parameters(self):
                yield SimpleNamespace(device=self.device)

            def fuse(self, verbose):
                calls.append(("fuse", self.device))
                self.fused = True
                return self

            def __call__(self, _):
                result = Mock()
                result.shape = (1, 84, 8400)
                result.cpu.return_value.numpy.return_value = np.array([np.nan if self.fused else 0.])
                return (result,)

        def factory(*args, **kwargs):
            yolo = Mock()
            yolo.model.float.return_value.eval.return_value = Model()
            return yolo

        path = Mock()
        path.read_bytes.return_value = b"fixture"
        with patch.dict("sys.modules", torch=torch, ultralytics=SimpleNamespace(YOLO=factory)), \
                patch("source.hellogo2.backends.sha256") as digest, \
                patch("source.hellogo2.backends.optional_packages") as packages, \
                patch("platform.machine", return_value="aarch64"):
            from source.hellogo2.backends import PT_DIGEST
            digest.return_value.hexdigest.return_value = PT_DIGEST
            packages.return_value.is_dir.return_value = False
            model = TorchYolo(path, "auto")
            self.assertEqual(calls, [("to", "cuda"), ("fuse", "cuda"), ("to", "cuda")])
            self.assertFalse(model.model.fused)
            calls.clear()
            TorchYolo(path, "cpu")
            self.assertEqual(calls, [("to", "cpu")])

    def test_rejects_nonfinite_inference(self):
        import numpy as np

        yolo = TorchYolo.__new__(TorchYolo)
        yolo.torch = Mock()
        yolo.torch.inference_mode.side_effect = nullcontext
        yolo.device = "cpu"
        output = Mock(shape=(1, 84, 8400))
        yolo.model = Mock(return_value=(output,))
        for value in (np.nan, np.inf, -np.inf):
            output.cpu.return_value.numpy.return_value = np.array([0., value])
            with self.assertRaisesRegex(FloatingPointError, "NaN"):
                yolo.forward(Mock())

    def test_model_digest_checked_before_loading(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"yolov8n.pt"
            path.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "校验失败"):
                TorchYolo(path, "cpu")

    def test_torch_and_opencv_share_postprocessing(self):
        import numpy as np
        rows = np.zeros((1,84,1), np.float32)
        rows[0,:5,0] = [320, 320, 320, 360, .95]
        with ExitStack() as stack, patch("source.hellogo2.vision.TorchYolo") as model:
            model.return_value.forward.return_value = rows
            model.return_value.device = "cuda:0"
            detector = Detector(Path("models"), stack, yolo_only=True)
            scene = detector.detect(np.zeros((480,640,3), np.uint8), 0)
            self.assertEqual(scene.boxes[0][:4], (.25,.125,.5,.75))
            self.assertEqual(scene.device, "cuda:0")
            self.assertFalse(scene.has_gestures)
