"""音响的离线测试，不联网、不访问声卡。"""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.speaker import CLIPS, MAX_CHARS, PLAY, SAY, VOLUME, Speaker, check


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
