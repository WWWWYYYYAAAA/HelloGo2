"""音响选择、切换和停止测试，不连接 DDS 或真实声卡。"""

import base64
import io
import threading
import unittest
import wave
from unittest.mock import Mock, patch

from source.hellogo2.audio import SpeakerOutput
from tools import speaker

try:
    from tools import builtin_speaker
except ImportError:
    builtin_speaker = None


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.output = SpeakerOutput(speaker, "builtin")
        self.addCleanup(self.output.close)
        self.output.hub = Mock()
        self.output.vui = Mock()
        self.output.vui.GetVolume.return_value = 0, 7
        self.output.vui.SetVolume.return_value = 0

    def test_volume_separation_and_no_automatic_write(self):
        self.assertEqual(self.output.config(), dict(output="builtin", maximum=10, level=7))
        self.output.vui.SetVolume.assert_not_called()
        with self.assertRaises(ValueError):
            self.output.volume("11", "builtin")
        self.output.volume("3", "builtin")
        self.output.vui.SetVolume.assert_called_once_with(3)
        with patch.object(speaker, "send") as send, patch.object(speaker, "create_publisher") as pub:
            self.output.select("external")
            self.output.volume("200", "external")
            send.assert_called_once_with(speaker.VOLUME, "200", pub.return_value)
            self.output.select("builtin")
            with self.assertRaises(ValueError):
                self.output.volume("8", "external")
        self.output.vui.SetVolume.assert_called_once_with(3)
        with self.assertRaises(ValueError):
            self.output.select("unknown")

    def test_action_preempts_web_test_and_reports_start_before_end(self):
        speaking = threading.Event()
        def play(topic, value, cancel, started=None):
            if started is not None:
                started.set_result(12.)
            else:
                speaking.set()
            cancel.wait(2)

        self.output.hub.play.side_effect = play
        text = self.output.enqueue(speaker.SAY, "test", "builtin")
        self.assertTrue(speaking.wait(1))
        started = self.output.play_action("Dance1")
        self.assertFalse(text.result(1))
        self.assertEqual(started.result(1), 12.)
        self.assertFalse(self.output.last_job.done())
        self.output.stop_playback()
        self.assertFalse(self.output.last_job.result(1))

    def test_audio_failure_resolves_start_signal(self):
        self.output.hub.play.side_effect = RuntimeError("busy")
        with patch("builtins.print"):
            self.assertIsNone(self.output.play_action("Dance2").result(1))

    def test_stop_dance_keeps_output_available(self):
        started = threading.Event()

        def play(topic, value, cancel):
            started.set()
            cancel.wait(1)

        self.output.hub.play.side_effect = play
        dance = self.output.enqueue(speaker.PLAY, "Dance1")
        self.assertTrue(started.wait(1))
        self.output.stop_playback()
        self.assertFalse(dance.result(2))
        self.assertEqual(self.output.output, "builtin")
        self.output.hub.play.side_effect = None
        self.assertTrue(self.output.enqueue(speaker.PLAY, "Hello").result(1))

    def test_switch_cancels_active_and_queued_clips(self):
        started = threading.Event()

        def play(topic, value, cancel):
            started.set()
            cancel.wait(1)

        self.output.hub.play.side_effect = play
        current = self.output.enqueue(speaker.PLAY, "Dance2")
        self.assertTrue(started.wait(1))
        queued = self.output.enqueue(speaker.SAY, "This should not be played.")
        self.output.select("external")
        self.assertFalse(current.result(2))
        self.assertFalse(queued.result(2))
        self.output.hub.play.assert_called_once()
        with patch.object(speaker, "send") as send, patch.object(speaker, "create_publisher"):
            self.assertTrue(self.output.enqueue(speaker.PLAY, "Hello").result(1))
            self.assertEqual(send.call_args.args[:2], (speaker.PLAY, "Hello"))
        with patch.object(speaker, "stop_clip") as stop:
            self.output.select("builtin")
            self.output.hub.play.side_effect = None
            self.assertTrue(self.output.enqueue(speaker.SAY, "Gesture mode.").result(1))
            stop.assert_called_once_with(self.output.publishers[speaker.PLAY], "Hello")
        self.assertEqual(self.output.hub.play.call_args.args[:2], (speaker.SAY, "Gesture mode."))

    def test_stop_external_dance_is_ordered_and_does_not_mute_speech(self):
        self.output.select("external")
        calls = []
        with patch.object(speaker, "create_publisher", side_effect=lambda topic: topic), \
                patch.object(speaker, "send", side_effect=lambda t, v, p: calls.append((p, v))), \
                patch.object(speaker, "stop_clip", side_effect=lambda p, name: calls.append((p, "stop " + name))):
            self.assertTrue(self.output.enqueue(speaker.PLAY, "Dance2").result(1))
            self.output.stop_playback()
            self.output.stop_playback()
            self.assertTrue(self.output.enqueue(speaker.SAY, "Hi").result(1))
            self.assertEqual(calls, [(speaker.PLAY, "Dance2"), (speaker.PLAY, "stop Dance2"),
                                     (speaker.SAY, "Hi")])
            self.output.publishers.clear()

    def test_stop_cancels_queued_greeting_but_keeps_text(self):
        gate = threading.Event()
        self.output.hub.play.side_effect = lambda *_: gate.wait(1)
        text = self.output.enqueue(speaker.SAY, "Hello!")
        greeting = self.output.enqueue(speaker.PLAY, "Hello")
        self.output.stop_playback()
        gate.set()
        self.assertTrue(text.result(2))
        self.assertFalse(greeting.result(2))
        self.output.hub.play.assert_called_once()

    def test_audio_error_does_not_abort_control_or_fallback(self):
        with patch.object(speaker, "send") as send, patch("builtins.print"):
            self.output.hub.play.side_effect = RuntimeError("busy")
            self.assertFalse(self.output.enqueue(speaker.PLAY, "Heart").result(1))
            self.assertEqual(self.output.status(), "error")
            send.assert_not_called()
        with self.assertRaises(ValueError):
            self.output.enqueue(speaker.PLAY, "../not-a-clip")

    @unittest.skipIf(builtin_speaker is None, "需要 SDK2")
    def test_in_memory_wave_and_cancelled_upload(self):
        data = io.BytesIO()
        with wave.open(data, "wb") as wav:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            wav.writeframes(bytes(48000 * 4))
        data.seek(0)
        encoded, duration = builtin_speaker.encode_wav(data)
        self.assertEqual(duration, 1.0)
        with wave.open(io.BytesIO(base64.b64decode(encoded))) as decoded:
            self.assertEqual(decoded.getnchannels(), 1)
            self.assertEqual(decoded.getframerate(), 24000)
        cancelled = threading.Event()
        sequence = []

        def call(api, **kwargs):
            sequence.append(api)
            if api == builtin_speaker.UPLOAD:
                cancelled.set()

        builtin_speaker.play_once(call, encoded, duration, cancelled)
        self.assertEqual(sequence, [4001, 4003, 4002])
