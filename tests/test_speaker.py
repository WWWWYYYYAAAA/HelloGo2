"""音响的离线测试，不联网、不访问声卡。"""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, call, patch

from tools.speaker import CLIPS, MAX_CHARS, PLAY, SAY, VOLUME, Speaker, UsbMixer, check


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
        for value in ("-1", "101", "75%", "3.5", "1; echo x"):
            with self.assertRaises(ValueError):
                check(VOLUME, value)
        self.assertEqual(check(VOLUME, "100"), "100")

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
        self.speaker.play(SAY, text)
        synth, player = run.call_args_list
        self.assertEqual(synth.kwargs["input"], text.encode())
        self.assertNotIn(text, synth.args[0])
        self.assertIn("en-us", synth.args[0])
        self.assertEqual(player.args[0][-1], synth.args[0][-1])
        self.assertFalse(Path(player.args[0][-1]).exists())

    @patch("tools.speaker.subprocess.run")
    def test_clip_allowlist(self, run):
        with tempfile.TemporaryDirectory() as folder:
            self.speaker.audio_dir = Path(folder)
            with self.assertRaises(ValueError):
                check(PLAY, "../Hello.wav")
            with self.assertRaises(FileNotFoundError):
                self.speaker.play(PLAY, "Hello")
            path = Path(folder) / CLIPS["Hello"]
            path.touch()
            self.speaker.play(PLAY, "Hello")
            self.assertEqual(run.call_args.args[0][-1], str(path))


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
