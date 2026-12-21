import io
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    from scripts import camera
    from scripts import controller
except ImportError:
    camera = controller = None


@unittest.skipIf(camera is None, "需安装 SDK2")
class Examples(unittest.TestCase):
    def test_camera(self):
        import cv2
        import numpy as np

        raw = cv2.imencode(".jpg", np.zeros((10, 12, 3), np.uint8))[1].tolist()
        video = Mock()
        video.GetImageSample.return_value = (0, raw)
        with patch.object(sys, "argv", ["camera.py", "eth0"]), \
                patch.object(camera, "ChannelFactoryInitialize") as initialize, \
                patch.object(camera, "VideoClient", return_value=video), \
                patch.object(cv2, "imshow") as show, patch.object(cv2, "waitKey", return_value=27), \
                patch.object(cv2, "destroyAllWindows") as close:
            camera.main()
            initialize.assert_called_once_with(0, "eth0")
            self.assertEqual(show.call_args.args[1].shape, (10, 12, 3))
            close.assert_called_once()

    def test_pad(self):
        def feed(callback, queue):
            for keys in (0, 2, 2, 0):
                callback(SimpleNamespace(keys=keys))

        sub = Mock()
        sub.Init.side_effect = feed
        output = io.StringIO()
        with patch.object(sys, "argv", ["controller.py", "eth0"]), \
                patch.object(controller, "ChannelFactoryInitialize"), \
                patch.object(controller, "ChannelSubscriber", return_value=sub), \
                patch.object(controller.time, "sleep", side_effect=KeyboardInterrupt), \
                redirect_stdout(output):
            controller.main()
            sub.Close.assert_called_once()
        self.assertEqual(output.getvalue().count("按下 L1"), 1)
        self.assertIn("松开 L1", output.getvalue())
