"""离线回放手部检测和九个动作。无需机器狗或网络。"""
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call

from source.hellogo2.control import ACTIONS, Controller, GestureSettings, Inputs, L1, Pad, ZERO
from source.hellogo2.dashboard import telemetry
from source.hellogo2.robot import SportSession
from source.hellogo2.vision import Detector, Scene, classify


def hand(x):
    points = [SimpleNamespace(x=x, y=.4) for _ in range(21)]
    points[0].y = .6
    return points


class HandTests(unittest.TestCase):
    def test_gestures(self):
        for labels, gesture in [
                (["Open_Palm"], "palm"), (["Closed_Fist"], "fist"), (["Victory"], "victory"),
                (["Closed_Fist"] * 2, "two_fists"), (["Open_Palm"] * 2, "two_palms"),
                (["Thumb_Up"] * 2, "thumbs_up"), (["Thumb_Down"] * 2, "thumbs_down"),
                (["Pointing_Up"] * 2, "double_index"),
                (["Victory", "Open_Palm"], ""), (["Thumb_Up", ""], "")]:
            with self.subTest(labels=labels):
                self.assertEqual(classify([hand(.2), hand(.8)][:len(labels)], labels), gesture)
        self.assertEqual(classify([hand(.4), hand(.41)], ["Thumb_Up"] * 2), "")
        hands = [hand(.2), hand(.8)]
        for h in hands:
            h[4].x = h[8].x = .5
            h[8].y = .22
        self.assertEqual(classify(hands, ["", ""]), "heart")
        self.assertEqual(ACTIONS["heart"][0], "Love")

    def test_overlay_tracks_image_without_requiring_a_named_gesture(self):
        import numpy as np

        detector = Detector.__new__(Detector)
        detector.people = Mock(return_value=[(80, 30, 200, 150, .9)])
        detector.mp = Mock()
        detector.hands = Mock()
        result = detector.hands.recognize.return_value
        result.hand_landmarks = [hand(.25), hand(.75)]
        result.gestures = [[SimpleNamespace(score=.2, category_name="Thumb_Up")]] * 2
        frame = np.zeros((200, 400, 3), dtype=np.uint8)
        scene = replace(detector.detect(frame, time.monotonic()), jpeg=b"frame")
        self.assertFalse(scene.gesture)
        self.assertEqual([len(h) for h in scene.hand_landmarks], [21, 21])
        self.assertEqual(scene.hand_landmarks[0][0], (.325, .6))
        self.assertEqual(scene.hand_landmarks[1][9], (.575, .45))
        inputs = Inputs(scene=scene)
        camera = telemetry(inputs, "", "", "")["camera"]
        self.assertEqual(camera["hand_landmarks"], scene.hand_landmarks)
        self.assertNotIn("hand_landmarks", telemetry(inputs, "", "", "", camera["stamp"])["camera"])
        held = Inputs(scene=replace(scene, held=True))
        self.assertNotIn("hand_landmarks", telemetry(held, "", "", "")["camera"])
        detector.people.return_value = []
        self.assertFalse(detector.detect(frame, time.monotonic()).hand_landmarks)
        detector.hands.recognize.assert_called_once()


class GestureControlTests(unittest.TestCase):
    def arm(self, **options):
        self.sport = Mock()
        for name in ("SwitchJoystick", "StopMove", "Hello", "Stretch", "Heart", "Scrape",
                     "FrontJump", "FrontPounce", "Sit", "Dance1", "Dance2"):
            getattr(self.sport, name).return_value = 0
        self.audio = Mock()
        self.session = SportSession(self.sport, lambda: self.now, audio=self.audio)
        self.ctrl = Controller(self.session, [(ZERO, 1)], dance=True, **options)
        for i in range(12):
            self.frame(i, "", keys=L1 if i else 0)

    def frame(self, i, gesture, keys=0, x=.01, distance=4., pitch=0., lx=0.):
        self.now = t = i / 10
        scene = Scene(t, True, gesture, ((x, .15, .32, .7, .95),))
        data = Inputs(Pad(t, keys, lx=lx), distance, t, 0, t, scene, attitude=(0., pitch))
        self.ctrl.tick(t, data)

    def test_nine_actions(self):
        methods = dict(two_palms="Stretch", palm="Hello", heart="Heart", two_fists="Scrape",
                       thumbs_up="FrontJump", fist="Sit", thumbs_down="FrontPounce",
                       victory="Dance1", double_index="Dance2")
        self.assertEqual(methods.keys(), ACTIONS.keys())
        for gesture, method in methods.items():
            with self.subTest(gesture=gesture):
                self.arm()
                for i in range(12, 32):
                    self.frame(i, gesture, distance=.1 if i % 2 else float("nan"))
                self.assertFalse(self.ctrl.blocked)
                getattr(self.sport, method).assert_called_once_with()
                if gesture == "heart":
                    self.assertEqual(self.session.command, "Love")
                if method in ("Hello", "Heart", "Dance1", "Dance2"):
                    self.audio.assert_called_once_with(method)
                else:
                    self.audio.assert_not_called()

    def test_forward_gates_and_opt_out(self):
        for enabled, params in [(False, {}), (True, dict(x=.32)),
                                (True, dict(distance=3.)), (True, dict(pitch=.15))]:
            self.arm(allow_forward=enabled, gesture_clearance="distance" in params)
            for i in range(12, 32):
                self.frame(i, "thumbs_up", **params)
            self.sport.FrontJump.assert_not_called()
        self.arm(allow_forward=False)
        for i in range(12, 32):
            self.frame(i, "thumbs_down")
        self.sport.FrontPounce.assert_not_called()

    def test_forward_requires_new_range_and_same_gesture_after_leveling(self):
        for changed in ("gone", "other", "old_range", "two_people", "still_valid"):
            with self.subTest(changed=changed):
                self.arm(gesture_clearance=True)
                self.ctrl.pending_gesture = ("thumbs_up", 1.2)
                self.now = t = 1.3
                boxes = ((.01, .15, .32, .7, .95),)
                gesture = {"gone": "", "other": "thumbs_down"}.get(changed, "thumbs_up")
                scene = Scene(t, True, gesture, boxes * (2 if changed == "two_people" else 1))
                data = Inputs(Pad(t, 0), 4., 1.1 if changed == "old_range" else t,
                              0, t, scene, attitude=(0., 0.))
                self.ctrl.tick(t, data)
                self.assertEqual(self.sport.FrontJump.call_count, int(changed == "still_valid"))
                self.sport.FrontPounce.assert_not_called()

    def test_live_settings_drop_pending_and_require_new_gesture(self):
        self.arm(allow_forward=False)
        self.ctrl.pending_gesture = ("thumbs_up", 1.1)
        self.ctrl.configure(GestureSettings())
        for i in range(12, 36):
            self.frame(i, "thumbs_up")
        self.sport.FrontJump.assert_not_called()
        self.frame(36, "")
        for i in range(37, 54):
            self.frame(i, "thumbs_up")
        self.sport.FrontJump.assert_called_once()

    def test_custom_thresholds(self):
        for gesture, method, limit in (("heart", "Heart", .8), ("thumbs_down", "FrontPounce", 2.4)):
            for delta in (0, .02):
                with self.subTest(gesture=gesture, delta=delta):
                    self.arm()
                    self.ctrl.configure(GestureSettings(True, True, .8, 2.4))
                    self.frame(12, "")
                    for i in range(13, 36):
                        self.frame(i, gesture, distance=limit+delta)
                    self.assertEqual(getattr(self.sport, method).call_count, int(delta > 0))

    def test_no_person_no_action(self):
        self.arm()
        for i in range(12, 34):
            self.now = t = i / 10
            self.ctrl.tick(t, Inputs(Pad(t, 0), .1, t, 0, t, Scene(t, False, "victory")))
        self.sport.Dance1.assert_not_called()
        self.ctrl.pending_gesture = ("victory", t)
        self.now = t = t + .1
        self.ctrl.tick(t, Inputs(Pad(t, 0), .1, t, 0, t, Scene(t, False, "")))
        self.sport.Dance1.assert_not_called()

    def test_seated_keeps_control_after_recentering_until_long_l1(self):
        self.arm()
        for i in range(12, 72):
            self.frame(i, "fist", lx=.8 if i > 60 else 0.)
        self.assertTrue(self.session.active)
        self.frame(72, "")
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.action, "Sit")
        self.assertEqual(self.sport.method_calls, [call.SwitchJoystick(False), call.StopMove(), call.Sit()])
        self.frame(73, "", keys=L1)
        self.frame(74, "")
        self.assertTrue(self.session.active)
        for i in range(75, 86):
            self.frame(i, "", keys=L1)
        self.assertFalse(self.session.active)
        self.assertEqual(self.sport.method_calls[-1], call.SwitchJoystick(True))
        self.sport.RiseSit.assert_not_called()
        self.sport.StandUp.assert_not_called()
