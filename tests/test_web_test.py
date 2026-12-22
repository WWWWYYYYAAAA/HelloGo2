"""设备测试页的离线测试，不向机器人或音响发送任何消息。"""

import io
import struct
import sys
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import web_test
from hellogo2.dashboard import speaker_request, telemetry
from hellogo2.vision import Camera, Scene
from tools import speaker


class TestPage(unittest.TestCase):
    def test_remote_display_only(self):
        sensors = web_test.DisplaySensors()
        data = struct.pack("<2sH5f", b"UQ", 258, -.5, .75, .25, 0, 1)
        sensors.on_remote(SimpleNamespace(wireless_remote=data))
        inputs = sensors.snapshot(None)
        pad = telemetry(inputs, "", "", "")["pad"]
        self.assertTrue(pad["via_state"])
        self.assertEqual(pad["axes"], [-.5, 1, .75, .25])
        self.assertEqual(pad["keys"], ["L1", "A"])
        sensors.on_pad(SimpleNamespace(keys=0, lx=0, ly=0, rx=0, ry=0))
        self.assertFalse(sensors.snapshot(None).pad.via_state)

    def test_speaker_validation(self):
        for key, value, topic in [("say", "Hello", speaker.SAY), ("play", "Hello", speaker.PLAY),
                                  ("volume", "0", speaker.VOLUME), ("volume", "200", speaker.VOLUME)]:
            self.assertEqual(speaker_request(speaker, dict(action=key, value=value)), (topic, value))
        for payload in (None, [], {}, dict(action="drive", value="1"),
                        dict(action="volume", value="201"), dict(action="play", value="../Hello"),
                        dict(action="say", value=" "), dict(action="say", value="a"*121),
                        dict(action="say", value=None), dict(action="say", value="ok", topic="other")):
            with self.assertRaises(ValueError):
                speaker_request(speaker, payload)

    def test_missing_camera_and_motion_isolation(self):
        with patch.object(sys, "argv", ["web_test.py", "lo"]), \
                patch("unitree_sdk2py.core.channel.ChannelFactoryInitialize"), \
                patch("unitree_sdk2py.go2.sport.sport_client.SportClient") as sport, \
                patch.object(web_test, "serve") as serve, patch.object(web_test, "Camera"), \
                patch.object(web_test.DisplaySensors, "subscribe"), \
                patch.object(web_test.signal, "signal"), patch.object(web_test, "Event") as stop, \
                patch.object(speaker, "send") as send, redirect_stdout(io.StringIO()):
            stop.return_value.is_set.side_effect = [False, True]
            web_test.main()
            self.assertEqual(serve.call_args.args[4], "test")
            sport.assert_not_called()
            send.assert_not_called()

    def test_corrupt_jpeg_recovers(self):
        import cv2
        import numpy as np

        valid = cv2.imencode(".jpg", np.zeros((24, 32, 3), np.uint8))[1].tobytes()
        camera = Camera(Path("models"), web=True, yolo_only=True)
        camera._display = Scene(time.monotonic(), person=True, jpeg=b"last")
        first_stamp = camera.display_scene.stamp
        detector = Mock()
        detector.detect.return_value = Scene(time.monotonic())
        frames = iter([valid[:-2], b"invalid JPEG", valid])

        def get_image():
            data = next(frames)
            if data == valid:
                self.assertIsNone(camera.scene)
                held = camera.display_scene
                self.assertTrue(held.held)
                self.assertEqual(held.stamp, first_stamp)
                self.assertEqual(held.jpeg, b"last")
                state = telemetry(web_test.DisplaySensors().snapshot(held), "", "", "", str(first_stamp))
                self.assertTrue(state["camera"]["held"])
                self.assertNotIn("image", state["camera"])
                camera.stop.set()
            return 0, data

        with patch.object(camera, "_detector", return_value=detector), \
                patch("unitree_sdk2py.go2.video.video_client.VideoClient") as client, \
                redirect_stdout(io.StringIO()):
            client.return_value.GetImageSample.side_effect = get_image
            camera._run()
        self.assertIsNone(camera.error)
        self.assertEqual(camera.warning, "")
        self.assertEqual(camera.scene.jpeg, valid)
        self.assertGreaterEqual(camera.scene.published_at, camera.scene.stamp)
        self.assertFalse(camera.scene.held)
        detector.detect.assert_called_once()
