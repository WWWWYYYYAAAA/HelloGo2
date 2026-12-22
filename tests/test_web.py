import io
import json
import time
import unittest
from dataclasses import replace
from math import nan
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock

from source.hellogo2.control import GestureSettings, Inputs, Pad
from source.hellogo2.dashboard import Handler, gesture_request, telemetry
from tools import speaker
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
        self.assertEqual(result["camera"]["box_label"], "person")
        self.assertEqual(result["camera"]["boxes"][0][-1], 0.9)
        again = telemetry(self.inputs, "", "", "", result["camera"]["stamp"])
        self.assertNotIn("image", again["camera"])

    def test_validate_gesture_settings(self):
        valid = dict(gesture_clearance=True, allow_forward=False, distance=.8, forward_distance=4.)
        self.assertEqual(gesture_request(valid).distance, .8)
        for change in (dict(gesture_clearance=1), dict(allow_forward="false"), dict(distance=0),
                       dict(distance=nan), dict(distance=True), dict(distance=5.), dict(motion="Dance1"),
                       dict(forward_distance=float("inf")), dict(forward_distance=1.49), dict(forward_distance=-2)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                gesture_request(dict(valid, **change))
        for bad in (None, [], {}, dict(distance=.2)):
            with self.assertRaises(ValueError):
                gesture_request(bad)

    def test_stale_data_hidden(self):
        old = time.monotonic() - 1
        inputs = replace(self.inputs, range_stamp=old, sport_stamp=old,
                         pad=Pad(old, 2), scene=Scene(old, jpeg=b"old"))
        result = telemetry(inputs, "", "", "")
        for key in ("pad", "camera", "sport", "distance"):
            self.assertIsNone(result[key])

    def test_slow_inference_keeps_web_frame_without_extending_control_age(self):
        now = time.monotonic()
        scene = Scene(now - 1., jpeg=b"frame", published_at=now)
        inputs = replace(self.inputs, scene=scene)
        self.assertTrue(telemetry(inputs, "", "", "")["camera"])
        self.assertEqual(inputs.perception_fault(now, True, False), "等待实时画面")
        self.assertFalse(scene.visible_on_web(now + .8))

    def test_nonfinite_data(self):
        inputs = replace(self.inputs, distance=nan, velocity=(nan, 0, 0))
        result = telemetry(inputs, "", "", "")
        self.assertIsNone(result["distance"])
        self.assertIsNone(result["sport"]["velocity"][0])


class GestureHTTPTests(unittest.TestCase):
    """在内存中测试 HTTP 请求，不监听任何网卡。"""

    def setUp(self):
        self.server = SimpleNamespace(speaker=None, gesture_settings=GestureSettings(),
                                      gesture_code="local-test", gesture_version="first",
                                      gesture_lock=Lock())
        self.data = dict(allow_forward=False, gesture_clearance=True,
                         distance=.85, forward_distance=3.25)

    def post(self, code="local-test", origin="http://localhost:8080", path="/api/gestures"):
        body = json.dumps(self.data).encode()
        headers = (f"POST {path} HTTP/1.0\r\nHost: localhost:8080\r\n"
                   f"Origin: {origin}\r\nX-Gesture-Code: {code}\r\nIf-Match: first\r\n"
                   f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        connection = Mock()
        connection.makefile.return_value = io.BytesIO(headers.encode() + body)
        Handler(connection, ("127.0.0.1", 80), self.server)
        return int(connection.sendall.call_args_list[0].args[0].split()[1])

    def test_settings_require_same_origin_code_and_current_version(self):
        self.assertEqual(self.post(code=""), 403)
        self.assertEqual(self.post(origin="http://other"), 403)
        self.assertEqual(self.server.gesture_settings, GestureSettings())
        self.assertEqual(self.post(), 204)
        self.assertEqual(self.server.gesture_settings, GestureSettings(**self.data))
        self.data["allow_forward"] = True
        self.assertEqual(self.post(), 412)
        self.assertFalse(self.server.gesture_settings.allow_forward)

    def test_read_only_mode_rejects_settings(self):
        self.server.gesture_settings = None
        self.assertEqual(self.post(), 404)

    def test_main_speaker_accepts_text_and_keeps_clips_in_test_mode(self):
        self.server.program = "main"
        self.server.speaker = speaker
        self.server.speaker_code = ""
        self.server.speaker_lock = Lock()
        self.server.output = Mock(output="builtin")
        self.data = dict(action="say", value="你好，Go2")
        self.assertEqual(self.post(path="/api/speaker"), 204)
        self.server.output.enqueue.assert_called_once_with(speaker.SAY, "你好，Go2", "builtin")
        self.data = dict(action="play", value="Dance1")
        self.assertEqual(self.post(path="/api/speaker"), 403)
        self.data = dict(action="say", value=" ")
        self.assertEqual(self.post(path="/api/speaker"), 400)
        self.assertEqual(self.server.output.enqueue.call_count, 1)
