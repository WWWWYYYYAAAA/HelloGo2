"""R1 停舞只用模拟运动客户端，覆盖两路按键和延迟回执。"""

import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from source.hellogo2.control import Controller, Inputs, L1, R1, R2, Pad, ZERO
from source.hellogo2.robot import Sensors, SportSession
from source.hellogo2.vision import Scene


class DanceStopTests(unittest.TestCase):
    def setUp(self):
        self.sport = Mock()
        self.sport.StopMove.return_value = self.sport.SwitchJoystick.return_value = 0
        self.long = Mock()
        self.long.SwitchJoystick.return_value = 0
        self.worker = Mock()
        self.future = Future()
        self.future.set_running_or_notify_cancel()
        self.worker.submit.return_value = self.future
        self.stop_audio = Mock()
        self.session = SportSession(self.sport, lambda: self.now, worker=self.worker,
                                    action_client=self.long, stop_audio=self.stop_audio)
        self.controller = Controller(self.session, [(ZERO, 1)], dance=True)
        self.tick(0)
        for i in range(1, 12):
            self.tick(i, L1)
        self.tick(12)

    def tick(self, i, keys=0, gesture="", pad=None, error=0, speed=0., camera=True):
        self.now = t = i / 10
        scene = Scene(t, True, gesture) if camera else None
        self.controller.tick(t, Inputs(pad or Pad(t, keys), 2., t, error, t, scene,
                                       velocity=(speed, 0., 0.)))

    def dance(self, gesture="double_index"):
        for i in range(13, 20):
            self.tick(i, gesture=gesture)
        self.assertTrue(self.controller.interacting)
        self.assertEqual(self.controller.action, "Dance2" if gesture == "double_index" else "Dance1")
        self.sport.reset_mock()

    def test_music_lead_starts_at_playback_ack_and_never_queues_music_twice(self):
        for gesture, name, ticks in [("victory", "Dance1", 30), ("double_index", "Dance2", 10)]:
            with self.subTest(name=name):
                self.setUp()
                started = Future()
                self.session.audio = self.controller.music = Mock(return_value=started)
                self.dance(gesture)
                for i in range(20, 31):
                    self.tick(i)
                started.set_result(3.0)
                for i in range(31, 30 + ticks):
                    self.tick(i)
                    self.worker.submit.assert_not_called()
                self.tick(30 + ticks)
                self.worker.submit.assert_called_once_with(getattr(self.long, name))
                self.session.audio.assert_called_once_with(name)
                self.assertEqual(self.controller.lock_until, self.now + (20 if ticks == 30 else 42))

    def test_stop_during_upload_and_intro_prevents_delayed_dance(self):
        for acknowledged in (False, True):
            with self.subTest(acknowledged=acknowledged):
                self.setUp()
                started = Future()
                self.controller.music = Mock(return_value=started)
                self.dance("victory")
                if acknowledged:
                    started.set_result(self.now)
                self.tick(20, R1)
                if not acknowledged:
                    started.set_result(self.now)
                for i in range(21, 64):
                    self.tick(i)
                self.worker.submit.assert_not_called()
                self.stop_audio.assert_called_once()
                self.assertTrue(self.controller.interacting)
                self.assertFalse(self.controller.action_stopping)

    def test_l1_exit_cancels_intro(self):
        self.controller.music = Mock(return_value=None)
        self.dance("double_index")
        for i in range(20, 33):
            self.tick(i, L1)
        self.worker.submit.assert_not_called()
        self.stop_audio.assert_called_once()
        self.assertFalse(self.controller.interacting)
        self.long.SwitchJoystick.assert_called_once_with(True)

    def test_r2_interrupts_dance2_during_rpc_and_waits_for_release(self):
        self.dance()
        self.tick(20, R2, camera=False)
        self.sport.StopMove.assert_called_once()
        self.long.SwitchJoystick.assert_not_called()
        self.stop_audio.assert_called_once()
        self.assertTrue(self.session.active)
        self.assertTrue(self.controller.interacting)
        for i in range(21, 32):
            self.tick(i, R2)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])
        self.future.set_result(0)
        for i in range(32, 40):
            self.tick(i, speed=.2)
        self.assertTrue(self.controller.action_stopping)
        for i in range(40, 56):
            self.tick(i, gesture="double_index")
        self.assertTrue(self.controller.action_stopping)
        self.assertEqual(self.worker.submit.call_count, 1)
        self.tick(56)
        self.assertFalse(self.controller.action_stopping)
        self.assertEqual(self.controller.action, "")
        self.assertTrue(self.controller.interacting)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])
        self.long.SwitchJoystick.assert_not_called()

    def test_tap_between_ticks_and_after_dance_timeout(self):
        self.dance("victory")
        self.future.set_result(3104)
        sensors = Sensors()
        with patch("time.monotonic", side_effect=[1.95, 1.96, 2.0]):
            for keys in (R1, 0):
                sensors.on_pad(SimpleNamespace(keys=keys, lx=0., ly=0., rx=0., ry=0.))
            pad = sensors.snapshot(None).pad
        self.assertEqual(pad.keys, 0)
        with patch("builtins.print"):
            self.tick(20, pad=pad)
        self.sport.StopMove.assert_called_once()
        self.assertTrue(self.controller.interacting)
        self.long.SwitchJoystick.assert_not_called()

    def test_r1_stops_music_and_dance_once_and_stays_in_gesture_mode(self):
        self.assertEqual(R1, 1)
        self.controller.announce = Mock()
        self.dance()
        for i in range(20, 27):
            self.tick(i, R1)
        self.future.set_result(0)
        for i in range(27, 38):
            self.tick(i)
        self.tick(38, R1)  # 停舞后再按 R1 也不交还手柄
        self.tick(39)
        self.stop_audio.assert_called_once_with()
        self.sport.StopMove.assert_called_once_with()
        self.long.SwitchJoystick.assert_not_called()
        self.assertTrue(self.controller.interacting and self.session.active)
        self.controller.announce.assert_not_called()
        self.assertFalse(self.controller.action_stopping)
        for i in range(40, 48):
            self.tick(i, gesture="palm")
        self.worker.submit.assert_called_with(self.long.Hello)

    def test_r1_cancels_a_dance_before_leveling_finishes(self):
        self.controller.pending_gesture = ("victory", 1.2)
        self.tick(13, R1, gesture="victory")
        self.tick(14, gesture="victory")
        self.worker.submit.assert_not_called()
        self.assertIsNone(self.controller.pending_gesture)
        self.assertTrue(self.controller.interacting)

    def test_dance_end_stops_remaining_audio(self):
        self.dance("victory")
        self.future.set_result(0)
        for i in range(20, 230):
            self.tick(i)
        self.stop_audio.assert_called_once_with()
        self.assertTrue(self.controller.interacting)

    def test_unstarted_dance_is_cancelled_even_if_audio_fails(self):
        queued = self.worker.submit.return_value = Future()
        self.dance()
        self.stop_audio.side_effect = RuntimeError("audio busy")
        with patch("builtins.print"):
            self.tick(20, R2)
        self.assertTrue(queued.cancelled())
        self.assertIsNone(self.session.pending)
        self.assertTrue(self.controller.interacting)
        self.sport.StopMove.assert_called_once()
        self.long.SwitchJoystick.assert_not_called()

    def test_r2_outside_a_dance_keeps_original_handoff(self):
        self.tick(13, R2)
        self.long.SwitchJoystick.assert_called_once_with(True)
        self.assertFalse(self.session.active)

    def test_unconfirmed_stop_does_not_rearm(self):
        self.dance()
        self.sport.StopMove.return_value = 3104
        with patch("builtins.print"):
            self.tick(20, R2)
        self.future.set_result(0)
        for i in range(21, 42):
            self.tick(i, gesture="palm" if i >= 32 else "")
        self.assertEqual(self.worker.submit.call_count, 1)
        self.assertIn("未确认", self.controller.status)
        self.long.SwitchJoystick.assert_not_called()

    def test_other_keys_and_faults_still_release(self):
        self.dance()
        with patch("builtins.print"):
            self.tick(20, R2 | 1)
        self.long.SwitchJoystick.assert_called_once_with(True)
        self.assertFalse(self.session.active)

    def test_release_timeout_is_bounded(self):
        self.long.SwitchJoystick.return_value = 3104
        with patch("builtins.print"):
            self.session.release()
        self.sport.SwitchJoystick.assert_called_with(True)
        self.assertFalse(self.session.active)

    def test_persistent_timeout_is_not_reported_as_success(self):
        self.long.SwitchJoystick.return_value = self.sport.SwitchJoystick.return_value = 3104
        with patch("builtins.print"), self.assertRaisesRegex(RuntimeError, "未确认.*3104"):
            self.session.release()
        self.assertTrue(self.session.active)
        self.long.SwitchJoystick.assert_called_once_with(True)
        self.assertEqual(self.sport.SwitchJoystick.call_count, 2)
