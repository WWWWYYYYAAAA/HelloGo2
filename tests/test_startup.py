"""验证启动选项，禁止访问真实机器人。"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import vision_web, web_test
from source.hellogo2 import app


class StartupTests(unittest.TestCase):
    def options(self, *flags, **mode):
        with TemporaryDirectory() as folder:
            for name in ("yolov8n.pt", "yolov8n.onnx", "gesture_recognizer.task"):
                (Path(folder) / name).touch()
            argv = ["script.py", "lo", "--models", folder, *flags]
            with patch.object(sys, "argv", argv), patch.object(app, "run") as run:
                app.start(**mode)
                return run.call_args.args[0]

    def test_interaction_defaults_and_compatibility(self):
        for flags in ((), ("--web", "--look", "--dance")):
            args = self.options(*flags)
            self.assertTrue(args.web and args.vision and args.look and args.dance)
            self.assertIsNone(args.trajectory)
        args = self.options("--headless")
        self.assertFalse(args.web)
        self.assertTrue(args.vision and args.look and args.dance)

    def test_torch_default_and_opencv_alternative(self):
        for mode in ({}, {"monitor": True}, {"capture": True}):
            self.assertEqual(self.options(**mode).backend, "torch")
            self.assertEqual(self.options(**mode).device, "auto")
            self.assertEqual(self.options("--backend", "opencv", **mode).backend, "opencv")
        self.assertEqual(self.options("--device", "cpu").device, "cpu")

    def test_gesture_defaults_and_overrides(self):
        self.assertTrue(self.options().allow_forward)
        self.assertFalse(self.options().gesture_clearance)
        self.assertTrue(self.options("--allow-forward").allow_forward)
        args = self.options("--no-forward", "--gesture-clearance")
        self.assertFalse(args.allow_forward)
        self.assertTrue(args.gesture_clearance)
        for mode in (dict(drive=True), dict(monitor=True), dict(capture=True)):
            self.assertFalse(self.options(**mode).allow_forward)

    def test_dashboard_binding(self):
        self.assertEqual(self.options().host, "127.0.0.1")
        self.assertEqual(self.options("--lan").host, "0.0.0.0")
        self.assertEqual(self.options("--host", "0.0.0.0", monitor=True).host, "0.0.0.0")
        self.assertEqual(self.options("--host", "192.168.123.99", drive=True).host, "192.168.123.99")

    def test_speaker_output(self):
        self.assertEqual(self.options().speaker_output, "builtin")
        self.assertFalse(self.options().preload_audio)
        self.assertTrue(self.options("--preload-audio").preload_audio)
        self.assertEqual(self.options("--speaker", "external", "--headless").speaker_output, "external")

    def test_independent_settings(self):
        for flags, expected in [(("--no-look",), (False, True)),
                                (("--no-dance",), (True, False)),
                                (("--no-look", "--no-dance"), (False, False))]:
            args = self.options(*flags)
            self.assertEqual((args.look, args.dance), expected)
            self.assertTrue(args.web and args.vision)

    def test_other_modes(self):
        for mode in (dict(drive=True), dict(monitor=True)):
            args = self.options(**mode)
            self.assertTrue(args.web)
            self.assertFalse(args.look or args.dance)
            headless = self.options("--headless", **mode)
            self.assertFalse(headless.web or headless.vision)
        self.assertTrue(self.options("--headless", "--vision", monitor=True).vision)

    def test_preview_scripts(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "yolov8n.pt").touch()
            for script in (vision_web, web_test):
                for flags in ([], ["--headless"]):
                    argv = ["test.py", "lo", "--models", folder, *flags]
                    with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()), \
                            patch("unitree_sdk2py.core.channel.ChannelFactoryInitialize"), \
                            patch.object(web_test.DisplaySensors, "subscribe"), \
                            patch.object(web_test.SpeakerOutput, "prepare"), \
                            patch.object(script, "Camera") as camera, \
                            patch.object(script, "serve") as serve, \
                            patch.object(script, "Event") as stop, \
                            patch.object(script.signal, "signal"):
                        stop.return_value.is_set.side_effect = [False, True] if script is web_test and not flags else [True]
                        script.main()
                        self.assertEqual(serve.called, not flags)
                        if script is web_test and serve.called:
                            self.assertEqual(serve.call_args.kwargs["speaker"].output, "builtin")
                        self.assertEqual(camera.call_args.kwargs["web"], not flags)
                        self.assertEqual(camera.call_args.kwargs["backend"], "torch")
