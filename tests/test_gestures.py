"""离线回放手部检测和九个动作。无需机器狗或网络。"""
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call

from source.hellogo2.control import ACTIONS, FORWARD, Controller, GestureSettings, Inputs, L1, L2, R1, Pad, ZERO
from source.hellogo2.dashboard import telemetry
from source.hellogo2.robot import SportSession
from source.hellogo2.vision import Detector, Scene, classify


def hand(x):
    points = [SimpleNamespace(x=x, y=.4) for _ in range(21)]
    points[0].y = .6
    return points


class HandTests(unittest.TestCase):
    def test_each_person_has_separate_hands_and_multi_person_conflict(self):
        import numpy as np

        detector = Detector.__new__(Detector)
        detector.people = Mock(return_value=[(0, 0, 180, 200, .95), (220, 0, 180, 200, .91)])
        detector.mp = Mock()
        detector.hands = Mock()
        frame = np.zeros((200, 400, 3), dtype=np.uint8)

        def result(*names):
            return SimpleNamespace(hand_landmarks=[hand(x) for x in (.2, .8)[:len(names)]],
                                   gestures=[[SimpleNamespace(score=.9, category_name=n)] for n in names])

        for left, right, names, chosen in [
                ((), ("Victory",), ("", "victory"), "victory"),
                (("Open_Palm",), ("Open_Palm",), ("palm", "palm"), ""),
                (("Open_Palm",), ("Victory",), ("palm", "victory"), ""),
                (("Closed_Fist", "Closed_Fist"), ("Open_Palm", "Open_Palm"),
                 ("two_fists", "two_palms"), ""),
                (("Pointing_Up",), ("Pointing_Up",), ("", ""), "")]:
            with self.subTest(names=names):
                detector.hands.recognize.side_effect = [result(*left), result(*right)]
                scene = detector.detect(frame, time.monotonic())
                self.assertEqual(scene.person_gestures, names)
                self.assertEqual(scene.gesture, chosen)
                self.assertEqual(scene.gesture_conflict, all(names))
                self.assertEqual(len(scene.hand_landmarks), len(left) + len(right))
                self.assertAlmostEqual(scene.hand_landmarks[len(left)][0][0], .64)
                camera = telemetry(Inputs(scene=replace(scene, jpeg=b"frame")), "", "", "")["camera"]
                self.assertEqual(camera["person_gestures"], names)
                self.assertEqual(camera["gesture_conflict"], all(names))

    def test_gesture_does_not_depend_on_person_box_size(self):
        import numpy as np

        detector = Detector.__new__(Detector)
        detector.hands = Mock()
        detector.people = Mock(return_value=[(0, 0, 180, 200, .95), (300, 0, 80, 90, .91)])
        points = (((.8, .2),) * 21,)
        detector._recognize = Mock(side_effect=[("", ()), ("fist", points)])
        scene = detector.detect(np.zeros((200, 400, 3), dtype=np.uint8), time.monotonic())
        self.assertTrue(scene.person)
        self.assertEqual(scene.person_gestures, ("", "fist"))
        self.assertEqual(scene.gesture, "fist")
        self.assertEqual(scene.gesture_box, scene.boxes[1])

    def test_full_frame_without_boxes_and_hand_outside_a_box(self):
        import numpy as np

        frame = np.zeros((200, 400, 3), dtype=np.uint8)
        detector = Detector.__new__(Detector)
        detector.people = Mock(return_value=[])
        detector.mp = Mock()
        detector.hands = Mock()
        detector.last_near = -float("inf")
        palm = SimpleNamespace(hand_landmarks=[hand(.7)], gestures=[
            [SimpleNamespace(score=.9, category_name="Open_Palm")]])
        empty = SimpleNamespace(hand_landmarks=[], gestures=[])
        detector.hands.recognize.side_effect = [palm, empty, palm, empty, empty]
        scene = detector.detect(frame, time.monotonic())
        self.assertEqual(scene.gesture, "palm")
        self.assertTrue(scene.interaction_target)
        self.assertFalse(scene.person or scene.boxes)
        self.assertEqual(scene.hand_landmarks[0][0], (.7, .6))
        camera = telemetry(Inputs(scene=replace(scene, jpeg=b"frame")), "", "", "")["camera"]
        self.assertTrue(camera["hands_visible"])
        self.assertFalse(camera["boxes"] or camera["near"])
        detector.people.return_value = [(10, 10, 150, 160, .95)]
        scene = detector.detect(frame, time.monotonic())
        self.assertEqual(scene.gesture, "palm")
        self.assertIsNone(scene.gesture_box)
        self.assertEqual(scene.hand_landmarks[0][0], (.7, .6))
        self.assertFalse(detector.detect(frame, time.monotonic()).gesture)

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
        unboxed = detector.detect(frame, time.monotonic())
        self.assertEqual(unboxed.hand_landmarks[0][0], (.25, .6))
        self.assertFalse(unboxed.gesture)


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

    def group(self, i, left, right):
        self.now = t = i / 10
        pairs = [((.01, .1, .4, .8, .95), left), ((.55, .1, .4, .8, .91), right)]
        if i % 2:
            pairs.reverse()  # YOLO 的检测顺序不代表人的身份
        boxes, names = zip(*pairs)
        gesture = "" if left and right else left or right
        scene = Scene(t, True, gesture, boxes, person_gestures=names)
        self.ctrl.tick(t, Inputs(Pad(t, 0), 4., t, 0, t, scene, attitude=(0., 0.)))

    def test_multi_person_wait_then_respond_to_one_stable_gesture(self):
        self.arm()
        for i in range(12, 25):
            self.group(i, "heart", "heart" if i < 20 else "palm")
        self.assertIn("多人", self.ctrl.status)
        for i in range(25, 28):
            self.group(i, "heart", "")
        for i in range(28, 31):
            self.group(i, "", "heart")
        self.sport.Heart.assert_not_called()
        self.sport.Hello.assert_not_called()
        for i in range(31, 40):
            self.group(i, "", "heart")
        self.sport.Heart.assert_called_once_with()
        self.assertTrue(self.ctrl.interacting)

    def test_conflict_cancels_pending_gesture_during_leveling(self):
        self.arm()
        self.ctrl.pending_gesture = ("heart", 1.1)
        self.group(12, "heart", "victory")
        self.assertIsNone(self.ctrl.pending_gesture)
        self.sport.Heart.assert_not_called()
        for i in range(13, 22):
            self.group(i, "", "victory")
        self.sport.Dance1.assert_called_once_with()

    def unlock(self, start=12):
        for i in range(start, start + 12):
            self.frame(i, "", keys=L2)
        self.frame(start + 12, "")
        self.assertIsNotNone(self.ctrl.unlocked_at)
        return start + 13

    def test_one_person_can_signal_forward_but_two_signals_conflict(self):
        self.arm()
        start = self.unlock()
        for i in range(start, start + 8):
            self.group(i, "thumbs_up", "thumbs_up")
        self.sport.FrontJump.assert_not_called()
        for i in range(start + 8, start + 16):
            self.group(i, "thumbs_up", "")
        self.sport.FrontJump.assert_called_once()

    def test_r1_cancels_each_action_once_without_handoff(self):
        for gesture, (action, _) in ACTIONS.items():
            with self.subTest(gesture=gesture):
                self.arm()
                self.session.stop_audio = Mock()
                start = self.unlock() if gesture in FORWARD else 12
                for i in range(start, start + 8):
                    self.frame(i, gesture)
                self.assertEqual(self.ctrl.action, action)
                self.sport.reset_mock()
                for i in range(start + 8, start + 24):
                    self.frame(i, gesture, keys=R1 if i < start + 11 else 0)
                self.assertTrue(self.ctrl.action_stopping)
                self.frame(start + 24, "")
                self.assertFalse(self.ctrl.action_stopping)
                self.assertTrue(self.ctrl.interacting and self.session.active)
                self.assertEqual(self.sport.method_calls, [call.StopMove()])
                self.session.stop_audio.assert_called_once_with()
                for i in range(start + 25, start + 33):
                    self.frame(i, "palm")
                self.sport.Hello.assert_called_once()

    def test_r1_cancels_recognition_and_all_pending_actions(self):
        for gesture in ACTIONS:
            for pending in (False, True):
                with self.subTest(gesture=gesture, pending=pending):
                    self.arm()
                    start = self.unlock() if gesture in FORWARD else 12
                    self.frame(start, gesture)
                    if pending:
                        self.ctrl.pending_gesture = (gesture, self.now)
                    self.sport.reset_mock()
                    self.frame(start + 1, gesture, keys=R1)
                    for i in range(start + 2, start + 18):
                        self.frame(i, gesture)
                    self.assertIsNone(self.ctrl.pending_gesture)
                    self.assertIsNone(self.ctrl.unlocked_at)
                    self.assertTrue(self.ctrl.interacting)
                    self.assertFalse(self.sport.method_calls)

    def test_nine_actions(self):
        methods = dict(two_palms="Stretch", palm="Hello", heart="Heart", two_fists="Scrape",
                       thumbs_up="FrontJump", fist="Sit", thumbs_down="FrontPounce",
                       victory="Dance1", double_index="Dance2")
        self.assertEqual(methods.keys(), ACTIONS.keys())
        for gesture, method in methods.items():
            with self.subTest(gesture=gesture):
                self.arm()
                start = self.unlock() if gesture in FORWARD else 12
                for i in range(start, start + 12):
                    distance = 1.51 if gesture in FORWARD else (.1 if i % 2 else float("nan"))
                    self.frame(i, gesture, distance=distance)
                self.assertFalse(self.ctrl.blocked)
                getattr(self.sport, method).assert_called_once_with()
                if gesture == "heart":
                    self.assertEqual(self.session.command, "Love")
                if method in ("Hello", "Heart", "Dance1", "Dance2"):
                    self.audio.assert_called_once_with(method)
                else:
                    self.audio.assert_not_called()

    def test_l2_toggle_once_per_hold_and_relock_during_leveling(self):
        self.arm()
        self.frame(12, "")
        self.ctrl.announce = Mock()
        for i in range(13, 21):
            self.frame(i, "", L2)
        self.frame(21, "")
        self.assertIsNone(self.ctrl.unlocked_at)
        for i in range(22, 47):
            self.frame(i, "thumbs_up", L2)
        self.ctrl.announce.assert_called_once_with("Jump and pounce unlocked.")
        self.assertIsNotNone(self.ctrl.unlocked_at)
        self.frame(47, "")
        self.ctrl.pending_gesture = ("thumbs_up", self.now)
        for i in range(48, 73):
            self.frame(i, "thumbs_up", L2)
        self.assertIsNone(self.ctrl.unlocked_at)
        self.assertIsNone(self.ctrl.pending_gesture)
        self.assertEqual(self.ctrl.announce.call_args_list, [
            call("Jump and pounce unlocked."), call("Jump and pounce locked.")])
        self.sport.FrontJump.assert_not_called()

    def test_forward_always_requires_unlock_and_fresh_clearance(self):
        for name in FORWARD:
            for enabled, held, distance in [(False, True, 4.), (True, False, 4.),
                                           (True, True, 1.5), (True, True, 1.49),
                                           (True, True, float("nan")), (True, True, float("inf"))]:
                with self.subTest(name=name, enabled=enabled, held=held, distance=distance):
                    self.arm(allow_forward=enabled)
                    for i in range(12, 24):
                        self.frame(i, "", L2 if held else 0)
                    for i in range(24, 39):
                        self.frame(i, name, distance=distance)
                    getattr(self.sport, ACTIONS[name][0]).assert_not_called()
                    self.assertTrue(self.ctrl.interacting)

    def test_stale_or_invalid_range_does_not_consume_unlock(self):
        self.arm()
        start = self.unlock()
        for i in range(start, start + 8):
            self.now = t = i / 10
            self.ctrl.tick(t, Inputs(Pad(t, 0), 4., t - .51, 0, t, Scene(t, gesture="thumbs_up")))
        self.sport.FrontJump.assert_not_called()
        self.assertIsNotNone(self.ctrl.unlocked_at)
        self.frame(start + 8, "")
        for i in range(start + 9, start + 16):
            self.frame(i, "thumbs_up", x=.32, distance=1.51)
        self.sport.FrontJump.assert_called_once()

    def test_settings_change_and_mode_exit_revoke_unlock(self):
        self.arm()
        self.unlock()
        self.ctrl.configure(GestureSettings(forward_distance=2.0))
        self.assertIsNone(self.ctrl.unlocked_at)
        start = self.unlock(25)
        for i in range(start, start + 12):
            self.frame(i, "", L1)
        self.assertFalse(self.ctrl.interacting)
        self.assertIsNone(self.ctrl.unlocked_at)

    def test_forward_consumes_unlock_and_waits_for_new_range_after_leveling(self):
        for name in FORWARD:
            with self.subTest(gesture=name):
                self.arm()
                start = self.unlock()
                self.ctrl.pending_gesture = (name, self.now)
                since = self.now
                for i in range(start, start + 4):
                    self.now = t = i / 10
                    self.ctrl.tick(t, Inputs(Pad(t, 0), 4., since, 0, t, Scene(t)))
                method = getattr(self.sport, ACTIONS[name][0])
                method.assert_not_called()
                self.frame(start + 4, "palm", distance=1.51)
                method.assert_called_once()
                self.assertIsNone(self.ctrl.unlocked_at)
                for i in range(start + 5, start + 75):
                    self.frame(i, "" if i < start + 60 else name)
                method.assert_called_once()
                self.sport.Hello.assert_not_called()

    def test_live_settings_drop_pending_and_require_new_gesture(self):
        self.arm(allow_forward=False)
        self.ctrl.pending_gesture = ("thumbs_up", 1.1)
        self.ctrl.configure(GestureSettings())
        for i in range(12, 36):
            self.frame(i, "thumbs_up")
        self.sport.FrontJump.assert_not_called()
        self.frame(36, "")
        start = self.unlock(37)
        for i in range(start, start + 10):
            self.frame(i, "thumbs_up")
        self.sport.FrontJump.assert_called_once()

    def test_custom_thresholds(self):
        for gesture, method, limit in (("heart", "Heart", .8), ("thumbs_down", "FrontPounce", 2.4)):
            for delta in (0, .02):
                with self.subTest(gesture=gesture, delta=delta):
                    self.arm()
                    self.ctrl.configure(GestureSettings(True, True, .8, 2.4))
                    self.frame(12, "")
                    start = self.unlock(13) if gesture in FORWARD else 13
                    for i in range(start, start + 12):
                        self.frame(i, gesture, distance=limit+delta)
                    self.assertEqual(getattr(self.sport, method).call_count, int(delta > 0))

    def test_hand_only_gestures_do_not_require_a_person_or_start_look_up(self):
        for name, (action, _) in ACTIONS.items():
            with self.subTest(name=name):
                self.arm()
                start = self.unlock() if name in FORWARD else 12
                self.ctrl.look = True
                for i in range(start, start + 6):
                    self.now = t = i / 10
                    scene = Scene(t, gesture=name, hand_landmarks=(((.3, .4),) * 21,))
                    self.ctrl.tick(t, Inputs(Pad(t, 0), 4., t, 0, t, scene, attitude=(0., 0.)))
                self.sport.Pose.assert_not_called()
                self.sport.Euler.assert_not_called()
                getattr(self.sport, "Heart" if action == "Love" else action).assert_called_once()
                self.assertTrue(self.ctrl.interacting)

    def test_confirmed_gesture_survives_empty_frame_or_another_sign(self):
        for sign in ("", "fist", "victory"):
            with self.subTest(sign=sign):
                self.arm()
                self.ctrl.pending_gesture = ("victory", 1.1)
                for i in range(12, 63):
                    self.now = t = i / 10
                    scene = Scene(t, gesture=sign)
                    self.ctrl.tick(t, Inputs(Pad(t, 0), 1., t, 0, t, scene,
                                             attitude=(0., -.1 if i < 60 else 0.)))
                    if i < 60:
                        self.sport.Dance1.assert_not_called()
                self.sport.Dance1.assert_called_once_with()
                self.sport.Sit.assert_not_called()
                self.assertIsNone(self.ctrl.pending_gesture)

    def test_level_timeout_drops_action_at_five_seconds(self):
        self.arm()
        self.ctrl.pending_gesture = ("heart", 1.1)
        for i in range(12, 64):
            self.frame(i, "", pitch=-.1 if i < 62 else 0.)
        self.sport.Heart.assert_not_called()
        self.assertIsNone(self.ctrl.pending_gesture)

    def test_one_or_two_missed_camera_frames_keep_hold_time(self):
        for misses in (1, 2, 3):
            with self.subTest(misses=misses):
                self.arm()
                for i in range(12, 15):
                    self.frame(i, "heart")
                for i in range(15, 15 + misses):
                    for _ in range(5):  # 同一帧被控制循环重复读取
                        self.now = t = i / 10
                        self.ctrl.tick(t, Inputs(Pad(t, 0), 2., t, 0, t, Scene(t, i % 2 == 0)))
                    self.sport.Heart.assert_not_called()
                self.frame(15 + misses, "heart")
                self.assertEqual(self.sport.Heart.call_count, int(misses < 3))
                for i in range(16 + misses, 28):
                    self.frame(i, "heart")
                self.sport.Heart.assert_called_once_with()

    def test_different_gesture_before_confirmation_starts_new_timer(self):
        self.arm()
        for i, name in enumerate(["heart", "heart", "heart", "", "victory", "victory"], 12):
            self.frame(i, name)
        self.sport.Heart.assert_not_called()
        self.sport.Dance1.assert_not_called()
        for i in range(18, 24):
            self.frame(i, "victory")
        self.sport.Dance1.assert_called_once_with()

    def test_fallback_cannot_unlock_a_forward_action(self):
        self.arm()
        for i in range(12, 32):
            self.now = t = i / 10
            scene = Scene(t, True, "thumbs_up", ((.01, .1, .32, .8, .92),),
                          hand_landmarks=(((.7, .4),) * 21, ((.9, .4),) * 21),
                          person_gestures=("",))
            self.ctrl.tick(t, Inputs(Pad(t, 0), 4., t, 0, t, scene, attitude=(0., 0.)))
        self.sport.FrontJump.assert_not_called()
        self.assertIn("长按 L2", self.ctrl.status)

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
