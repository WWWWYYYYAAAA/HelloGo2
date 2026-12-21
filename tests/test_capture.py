import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from scripts.capture import Capture
from hellogo2.control import Controller, L1, Inputs, Pad, ZERO
from hellogo2.robot import SportSession
from hellogo2.vision import Scene


class CaptureTests(unittest.TestCase):
    def test_l1_pose_delay_and_exit(self):
        sport = Mock()
        for name in ("SwitchJoystick", "StopMove", "Move", "BalanceStand", "Euler"):
            getattr(sport, name).return_value = 0
        controller = Controller(SportSession(sport, clock=lambda: now), [(ZERO, 10)], look=True)
        with TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=1) as writer:
            capture = Capture(Path(tmp), writer)
            for i in range(110):
                now = i / 10
                keys = L1 if 1 <= i <= 12 or 80 <= i <= 92 else 0
                scene = Scene(now, True, "palm", ((.2, .1, .6, .8, .95),), b"jpeg",
                              hand_landmarks=(((.5, .5),) * 21,))
                data = Inputs(Pad(now, keys), 2, now, 0, now, scene,
                              attitude=(0, -.25 if i >= 21 else 0))
                capture.tick(controller, now, data)
                if i < 71:
                    self.assertFalse(capture.count)
                if i == 79:
                    self.assertTrue(controller.interacting and controller.session.tilted)
                    self.assertTrue(capture.count)
                    count = capture.count.copy()
            self.assertFalse(controller.interacting)
            self.assertEqual(count, capture.count)
            writer.shutdown(wait=True)
            self.assertEqual((Path(tmp) / "palm-00.jpg").read_bytes(), b"jpeg")
            sport.Hello.assert_not_called()
