import math
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call

from source.hellogo2.control import Controller, GestureSettings, Inputs, L1, R1, MAX_SPEED, Pad, ZERO, load_route
from source.hellogo2.robot import Sensors, SportSession
from source.hellogo2.vision import Scene, classify


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.sport = Mock()
        for name in ("SwitchJoystick", "StopMove", "Move", "Hello", "Heart",
                     "Dance1", "Dance2", "BalanceStand", "Euler"):
            getattr(self.sport, name).return_value = 0
        self.session = SportSession(self.sport, clock=lambda: self.now)
        self.control = Controller(self.session, [((0.1, 0, 0), 1), (ZERO, 1)])

    def step(self, i, keys=L1, person=False, gesture="", axes=(0, 0, 0, 0), **changes):
        self.now = t = i / 10
        inputs = Inputs(Pad(t, keys, *axes), 1.5, t, 0, t, Scene(t, person, gesture))
        self.control.tick(t, replace(inputs, **changes))

    def arm(self):
        self.step(0, 0)
        for i in range(1, 12):
            self.step(i)
        self.assertEqual(self.sport.method_calls, [call.SwitchJoystick(False), call.StopMove()])

    def test_r1_stops_route_without_auto_resume(self):
        self.arm()
        self.step(12, 0)
        self.assertTrue(self.session.moving)
        self.sport.reset_mock()
        self.step(13, R1)
        for i in range(14, 65):
            self.step(i, 0)
        self.assertTrue(self.control.interacting)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])

    def test_starts_held(self):
        for i in range(20):
            self.step(i)
        self.assertFalse(self.sport.method_calls)

    def test_no_mixed_keys(self):
        for bit in range(16):
            if 1 << bit != L1:
                self.step(0, 0)
                for i in range(1, 14):
                    self.step(i, L1 | (1 << bit))
        self.assertFalse(self.sport.method_calls)

    def test_no_old_sample_after_switch(self):
        self.arm()
        self.step(12, pad=Pad(1.09, L1))
        self.sport.Move.assert_not_called()

    def test_brief_release_between_ticks(self):
        self.arm()
        self.step(12, pad=Pad(1.2, L1, changes=2))
        self.assertTrue(self.session.active)
        self.sport.Move.assert_not_called()
        for i in range(13, 21):
            self.step(i, pad=Pad(i/10, L1, changes=2))
        self.step(21, pad=Pad(2.1, L1, changes=4))
        self.step(22, pad=Pad(2.2, L1, changes=4))
        self.assertTrue(self.session.active)
        self.assertEqual(self.control.exit_since, 2.1)

    def test_stale_or_fault_requires_rearming(self):
        for fault in (dict(pad=None), dict(pad=Pad(0, L1)),
                      dict(pad=Pad(1.3, L1, math.inf)), dict(sport_stamp=0), dict(error=2)):
            with self.subTest(fault=fault):
                self.setUp()
                self.arm()
                self.step(12)
                self.step(13, **fault)
                self.step(14)
                self.assertEqual(self.sport.method_calls[-2:],
                                 [call.StopMove(), call.SwitchJoystick(True)])
                self.assertFalse(self.session.active)

    def test_release_with_stick_deflected_stops_before_handoff(self):
        self.control.drive = True
        self.arm()
        self.step(12, axes=(0, 1, 0, 0))
        self.step(13, 0, axes=(0, 1, 0, 0))
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())
        self.assertTrue(self.session.active)
        self.step(14, 0)
        self.assertFalse(self.session.active)

    def test_time_gap(self):
        self.arm()
        self.step(12)
        self.step(18)
        self.assertFalse(self.session.active)

    def test_drive_dead_zone_signs_and_limits(self):
        self.control.drive = True
        self.arm()
        self.step(12, axes=(1, 1, 1, 0), scene=None)
        x, y, yaw = self.sport.Move.call_args.args
        self.assertAlmostEqual(math.hypot(x, y), MAX_SPEED)
        self.assertTrue(y < 0 < x and yaw < 0)
        self.step(13, axes=(0.05, 0, 0, 0))
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())

    def test_gesture_hold_and_cancel_during_action(self):
        self.arm()
        self.step(12)
        for i in range(13, 17):
            self.step(i, person=True, gesture="palm")
        self.sport.Hello.assert_not_called()
        for i in range(17, 80):
            self.step(i, person=True, gesture="palm")
        self.sport.Hello.assert_called_once()
        self.step(80, person=True)
        for i in range(81, 88):
            self.step(i, person=True, gesture="heart")
        self.sport.Heart.assert_called_once()
        self.step(88, 0)
        self.assertTrue(self.session.active)
        for i in range(89, 99):
            self.step(i, L1)
            self.assertTrue(self.session.active)
        self.step(99, L1)
        self.assertFalse(self.session.active)

    def test_interaction_toggle_and_voice(self):
        say = Mock()
        self.control.announce = say
        self.arm()
        self.step(12, pad=Pad(1.2, 0, changes=1))
        for i in range(13, 23):
            self.step(i, pad=Pad(i / 10, 0, changes=1))
        self.assertTrue(self.session.active)
        self.assertTrue(self.control.interacting)
        say.assert_called_once_with("Gesture mode.")
        self.step(23, pad=Pad(2.3, L1, changes=2))
        for i in range(24, 39):
            self.step(i, pad=Pad(i / 10, L1, changes=2))
        self.assertFalse(self.session.active)
        self.assertEqual(say.call_args_list, [call("Gesture mode."), call("Speed mode.")])
        self.assertEqual(self.sport.SwitchJoystick.call_count, 2)

    def test_short_press_does_not_exit(self):
        self.control.announce = Mock()
        self.arm()
        self.step(12, 0)
        self.step(13, pad=Pad(1.3, 0, changes=2))
        for i in range(14, 22):
            self.step(i, L1)
        self.step(22, 0)
        self.assertTrue(self.control.interacting)
        self.control.announce.assert_called_once_with("Gesture mode.")

    def test_clearance_stops_route_without_leaving_interaction(self):
        self.arm()
        self.step(12, 0)
        self.sport.Move.assert_called_once()
        self.step(13, 0, distance=.40)
        self.assertTrue(self.control.interacting)
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())
        for i in range(14, 54):
            self.step(i, 0)
        self.assertFalse(self.control.blocked)
        self.sport.Move.assert_called_once()
        self.assertTrue(self.session.active)

    def test_missing_perception_stops_route_without_handoff(self):
        for change in (dict(distance=0), dict(distance=math.nan), dict(distance=-.1),
                       dict(range_stamp=0), dict(scene=None), dict(scene=Scene(0))):
            with self.subTest(change=change):
                self.setUp()
                self.arm()
                self.step(12, 0)
                self.step(13, 0, **change)
                self.assertTrue(self.control.interacting)
                self.assertEqual(self.sport.method_calls[-1], call.StopMove())
                self.step(14, 0)
                self.sport.Move.assert_called_once()
                self.sport.SwitchJoystick.assert_called_once_with(False)

    def test_route_keeps_its_own_threshold(self):
        self.control.configure(GestureSettings(True, True, .1, 1.5))
        self.arm()
        self.step(12, 0)
        self.step(13, 0, distance=.35)
        self.assertFalse(self.control.blocked)
        self.assertTrue(self.control.route_stopped)
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())

    def test_route_range_loss_when_person_appears(self):
        self.arm()
        self.step(12, 0)
        self.step(13, 0, person=True, distance=math.nan)
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())
        for i in range(14, 60):
            self.step(i, 0)
        self.assertTrue(self.control.route_stopped)
        self.sport.Move.assert_called_once()

    def test_drive_requires_clearance(self):
        self.control.drive = True
        self.arm()
        self.step(12, distance=.4)
        self.assertFalse(self.session.active)

    def test_faults_still_cancel(self):
        for reason in (dict(pad=Pad(1.4, 0, changes=3, last_other=1.35)), dict(error=1)):
            with self.subTest(reason=reason):
                self.setUp()
                self.control.announce = Mock()
                self.arm()
                self.step(12)
                self.step(13, pad=Pad(1.3, 0, changes=1))
                self.step(14, 0, **reason)
                self.assertFalse(self.session.active)
                self.assertFalse(self.control.interacting)
                self.control.announce.assert_called_with("Speed mode.")

    def test_drive_still_exits_on_release(self):
        self.control.drive = True
        self.arm()
        self.step(12, 0)
        self.assertFalse(self.session.active)

    def test_no_immediate_reentry(self):
        self.arm()
        self.step(12, 0)
        self.step(13, 0, axes=(.4, 0, 0, 0))
        self.assertFalse(self.control.interacting)
        self.step(14, 0)
        self.assertFalse(self.session.active)

    def test_temporary_manual_then_center(self):
        say = self.control.announce = Mock()
        self.arm()
        self.step(12, 0, person=True)
        self.step(13, 0, axes=(0, .7, 0, 0))
        self.assertTrue(self.control.manual_override)
        self.assertFalse(self.session.active)
        self.sport.SwitchJoystick.assert_called_with(True)
        for i in range(14, 24):
            self.step(i, 0, axes=(.3, 0, 0, 0))
        self.step(24, 0)
        self.step(25, 0, velocity=(.2, 0, 0))
        for i in range(26, 31):
            self.step(i, 0)
        self.assertFalse(self.session.active)
        self.step(31, 0)
        self.step(32, 0)
        self.assertTrue(self.control.interacting)
        self.assertEqual(self.sport.SwitchJoystick.call_args_list,
                         [call(False), call(True), call(False)])
        self.sport.Move.assert_not_called()
        self.assertEqual(say.call_args_list, [call("Gesture mode."), call("Speed mode."),
                                             call("Gesture mode.")])

    def test_manual_cancel_no_auto_resume(self):
        for fault in (dict(pad=None), dict(keys=1), dict(error=9)):
            with self.subTest(fault=fault):
                self.setUp()
                self.arm()
                self.step(12, 0)
                self.step(13, 0, axes=(0, 0, 0, -.4))
                self.step(14, **dict({"keys": 0}, **fault))
                for i in range(15, 24):
                    self.step(i, 0)
                self.assertFalse(self.session.active)
                self.assertFalse(self.control.manual_override)

    def test_stick_during_action_never_causes_delayed_handoff(self):
        for gesture in ("palm", "heart", "victory", "double_index"):
            with self.subTest(gesture=gesture):
                self.setUp()
                self.control.dance = True
                self.arm()
                for i in range(12, 20):
                    self.step(i, 0, True, gesture)
                self.assertTrue(self.control.action)
                end = int(10 * self.control.lock_until) + 3
                for i in range(20, end):
                    self.step(i, 0, axes=(0, -.75, 0, 0))
                self.sport.SwitchJoystick.assert_called_once_with(False)
                self.assertTrue(self.control.interacting)
                self.step(end, 0)
                self.step(end+1, 0, axes=(0, -.75, 0, 0))
                self.assertTrue(self.control.manual_override)

    def test_dances_opt_in(self):
        self.arm()
        for i in range(12, 22):
            self.step(i, person=True, gesture="victory")
        self.sport.Dance1.assert_not_called()
        self.control.dance = True
        self.step(22, person=True, gesture="victory")
        self.sport.Dance1.assert_called_once()

    def test_route_paused_and_level_restored(self):
        self.control.look = True
        self.arm()
        self.step(12)
        self.step(13)
        for i in range(14, 30):
            self.step(i, person=True)
        for i in range(30, 61):
            self.step(i)
        self.assertAlmostEqual(self.control.elapsed, 0.3)
        self.sport.Euler.assert_called_with(0.0, 0.0, 0.0)
        for i in range(61, 70):
            self.step(i)
        self.assertEqual(self.control.index, 1)
        self.assertEqual(self.sport.method_calls[-1], call.StopMove())

    def test_failed_stop_still_restores(self):
        self.arm()
        self.sport.StopMove.return_value = 1
        with self.assertRaises(RuntimeError):
            self.session.release()
        self.sport.SwitchJoystick.assert_called_with(True)

    def test_rejected_takeover_never_moves(self):
        self.sport.SwitchJoystick.side_effect = [1, 0]
        with self.assertRaises(RuntimeError):
            self.arm()
        self.session.release()
        self.sport.Move.assert_not_called()
        self.sport.SwitchJoystick.assert_called_with(True)

    def test_route_validation(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "route.csv"
            for row in ("", "nan,0,0,1", "0,0,0,0", "1,0,0,2", "0,0,inf,1", "0,0,0,-1"):
                path.write_text("vx,vy,wz,time\n" + row)
                with self.assertRaises(ValueError):
                    load_route(path)
            path.write_text("vx,vy,wz,duration\n0,0,0,2")
            self.assertEqual(load_route(path), [(ZERO, 2)])

    def test_callback_keeps_key_changes(self):
        sensors = Sensors()
        for keys in [L1, L1, 0, L1]:
            sensors.on_pad(SimpleNamespace(keys=keys, lx=0, ly=0, rx=0, ry=0))
        self.assertEqual(sensors.snapshot(None).pad.changes, 2)

    def test_gesture_labels(self):
        self.assertEqual(classify([[]], ["Victory"]), "victory")
        self.assertEqual(classify([[]], ["Open_Palm"]), "palm")
        self.assertEqual(classify([[], []], ["Pointing_Up"] * 2), "double_index")
        self.assertEqual(classify([[]], ["ILoveYou"]), "")


if __name__ == "__main__":
    unittest.main()
