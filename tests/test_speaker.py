"""音响的离线测试，不联网、不访问声卡。"""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, call, patch

from tools.speaker import CLIPS, MAX_CHARS, PLAY, SAY, VOLUME, Speaker, UsbMixer, amplify_pcm16, check


class SpeakerTests(unittest.TestCase):
    def setUp(self):
        with patch("tools.speaker.shutil.which", return_value="/usr/bin/fake"):
            self.speaker = Speaker(basic=True)

    def test_inputs(self):
        self.assertEqual(check(SAY, " Hi! "), "Hi!")
        self.assertEqual(check(SAY, "你好"), "你好")
        for value in ("", " ", "Hi\0", "a" * (MAX_CHARS + 1)):
            with self.assertRaises(ValueError):
                check(SAY, value)
        for value in ("-1", "201", "300", "75%", "3.5", "1; echo x"):
            with self.assertRaises(ValueError):
                check(VOLUME, value)
        for value in ("100", "101", "150", "200"):
            self.assertEqual(check(VOLUME, value), value)

    @patch("tools.speaker.subprocess.run")
    def test_boost(self, run):
        import struct
        raw = struct.pack("<5h", 0, 5000, -5000, 32767, -32768)
        with redirect_stdout(io.StringIO()):
            self.speaker.volume("200")
            self.assertEqual(run.call_args_list[-1].args[0][-2:], ["100%", "unmute"])
            boosted = amplify_pcm16(raw, self.speaker.gain)
            self.assertEqual(struct.unpack("<5h", boosted), (0, 10000, -10000, 32767, -32767))
            self.speaker.volume("100")
            self.assertEqual(amplify_pcm16(raw, self.speaker.gain), raw)
            self.speaker.volume("150")
            self.assertEqual(self.speaker.gain, 1.5)
            self.speaker.volume("0")
            self.assertEqual(self.speaker.gain, 1.0)


    @patch("tools.speaker.subprocess.run")
    def test_volume(self, run):
        with redirect_stdout(io.StringIO()):
            self.speaker.volume("0")
            self.speaker.volume("75")
        self.assertEqual([call.args[0][5:] for call in run.call_args_list], [
            ["PCM,1", "0%"], ["PCM,0", "0%", "mute"],
            ["PCM,1", "75%"], ["PCM,0", "75%", "unmute"]])
        self.speaker.device = "null"
        with self.assertRaises(ValueError):
            self.speaker.volume("80")
        self.assertEqual(run.call_count, 4)

    @patch("tools.speaker.subprocess.run")
    def test_text_only_on_stdin(self, run):
        text = "--help $(echo hello)"
        with patch.object(self.speaker, "_stream") as stream:
            self.speaker.play(SAY, text)
        synth = run.call_args
        self.assertEqual(synth.kwargs["input"], text.encode())
        self.assertNotIn(text, synth.args[0])
        self.assertIn("en-us", synth.args[0])
        self.assertEqual(str(stream.call_args.args[0]), synth.args[0][-1])
        self.assertFalse(stream.call_args.args[0].exists())

    @patch.object(Speaker, "_stream")
    def test_clip_allowlist(self, stream):
        with tempfile.TemporaryDirectory() as folder:
            self.speaker.audio_dir = Path(folder)
            with self.assertRaises(ValueError):
                check(PLAY, "../Hello.wav")
            with self.assertRaises(FileNotFoundError):
                self.speaker.play(PLAY, "Hello")
            path = Path(folder) / CLIPS["Hello"]
            path.touch()
            self.speaker.play(PLAY, "Hello")
            stream.assert_called_once_with(path, self.speaker.clip_cancel)

    @patch.object(Speaker, "_stream")
    def test_stop_interrupts_clip_and_discards_queued_clips(self, stream):
        with tempfile.TemporaryDirectory() as folder:
            self.speaker.audio_dir = Path(folder)
            wav = Path(folder) / CLIPS["Heart"]
            wav.touch()
            old = self.speaker.clip_cancel
            player = self.speaker.clip_player = Mock()
            self.speaker.stop_clip()
            player.terminate.assert_called_once_with()
            self.speaker.play(PLAY, "Heart", clip_cancel=old)
            stream.assert_not_called()
            self.speaker.play(PLAY, "Heart")
            stream.assert_called_once_with(wav, self.speaker.clip_cancel)


@patch("tools.speaker.usb_address")
class HotPlugTests(unittest.TestCase):
    def setUp(self):
        self.speaker = Mock()
        self.usb = UsbMixer(self.speaker, "75", "60")
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_offline_volume_then_reinsert(self, address):
        address.return_value = None
        self.assertFalse(self.usb.refresh("20"))
        self.speaker.volume.assert_not_called()
        address.return_value = "001/005"
        self.assertTrue(self.usb.refresh())
        self.usb.announce()
        self.usb.announce()
        self.speaker.play.assert_called_once_with(SAY, "Speaker connected. I'm ready.", "001/005")
        self.assertEqual(self.speaker.volume.call_args_list, [call("20"), call("60"), call("20")])
        address.return_value = "001/006"
        self.usb.refresh()
        self.usb.announce()
        self.assertEqual(self.speaker.play.call_count, 2)

    def test_muted_reconnect_stays_muted(self, address):
        address.return_value = "001/005"
        self.usb.refresh("0")
        self.usb.announce()
        self.speaker.volume.assert_called_once_with("0")
        self.speaker.play.assert_not_called()

    def test_dds_adjustment_during_prompt_wins(self, address):
        address.return_value = "001/005"
        self.usb.refresh()
        self.speaker.play.side_effect = lambda *args: self.usb.refresh("35")
        self.usb.announce()
        self.speaker.volume.assert_called_with("35")

    def test_mixer_not_ready(self, address):
        address.return_value = "001/005"
        self.speaker.volume.side_effect = [OSError(), None]
        self.assertFalse(self.usb.refresh())
        self.assertTrue(self.usb.refresh())
