"""机身扬声器的离线协议测试，不连接设备。"""

import base64
import io
import json
import threading
import time
import unittest
import wave
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from tools import speaker
from unittest.mock import Mock, call, patch

try:
    from tools import builtin_speaker as hub
except ImportError:
    hub = None


@unittest.skipIf(hub is None, "需要 Unitree SDK2")
class AudioHubTests(unittest.TestCase):
    @patch("time.sleep")
    def test_announcement(self, sleep):
        rpc = Mock()
        audio = "abcd" * 4100
        hub.play_once(rpc, audio, 1.5)
        self.assertEqual(rpc.call_args_list[0], call(4001))
        self.assertEqual(rpc.call_args_list[-1], call(4002))
        chunks = rpc.call_args_list[1:-1]
        self.assertEqual(len(chunks), 2)
        self.assertEqual("".join(c.kwargs["block_content"] for c in chunks), audio)
        for i, c in enumerate(chunks, 1):
            self.assertEqual(c.args, (4003,))
            self.assertEqual(c.kwargs["current_block_index"], i)
            self.assertEqual(c.kwargs["total_block_number"], len(chunks))
            self.assertEqual(c.kwargs["current_block_size"], len(c.kwargs["block_content"]))
            self.assertLessEqual(c.kwargs["current_block_size"], 16384)
        sleep.assert_called_once_with(2.5)

    def test_exit_after_failed_upload(self):
        rpc = Mock(side_effect=[None, RuntimeError("upload failed"), None])
        with self.assertRaises(RuntimeError):
            hub.play_once(rpc, "abcd", 1)
        self.assertEqual(rpc.call_args_list[-1], call(4002))

    def test_rejected_entry_does_not_end_another_session(self):
        rpc = Mock(side_effect=RuntimeError("busy"))
        with self.assertRaises(RuntimeError):
            hub.play_once(rpc, "abcd", 1)
        rpc.assert_called_once_with(4001)

@unittest.skipIf(hub is None, "需要 Unitree SDK2")
class LibraryTests(unittest.TestCase):
    def setUp(self):
        with patch.object(hub, "Client"), patch.object(hub, "ChannelSubscriber"):
            self.player = hub.AudioHub()
        self.cancel = threading.Event()
        self.items = []
        self.blocks = []

        def request(api, **data):
            if api == hub.LIST:
                return json.dumps({"audio_list": self.items})
            if api == hub.STORE:
                self.blocks.append(data)
                if data["current_block_index"] == data["total_block_number"]:
                    self.items.append(dict(CUSTOM_NAME=data["file_name"], UNIQUE_ID="id"))
                return ""
            raise AssertionError(api)

        self.player.request = Mock(side_effect=request)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "Audio").mkdir()
        for option in (patch.object(speaker, "ROOT", root),
                       patch.object(speaker, "CLIPS", {"Dance1": "demo.wav"})):
            option.start()
            self.addCleanup(option.stop)
        self.wav = root / "Audio/demo.wav"
        with wave.open(str(self.wav), "wb") as stream:
            stream.setparams((1, 2, 24000, 0, "NONE", ""))
            stream.writeframes(bytes(24000 * 2 * 7))

    def test_no_write_by_default_preload_once_and_skip_existing(self):
        self.player.prepare(False, self.cancel)
        self.player.request.assert_not_called()
        self.assertIn("Dance1", self.player.clips)
        self.player.prepare(True, self.cancel)
        self.assertEqual(len(self.blocks), 2)
        self.assertEqual([b["current_block_index"] for b in self.blocks], [1, 2])
        data = base64.b64decode("".join(b["block_content"] for b in self.blocks))
        self.assertEqual(data, self.wav.read_bytes())
        self.assertEqual(self.blocks[0]["file_size"], len(data))
        self.assertEqual(len(self.blocks[0]["file_md5"]), 32)
        self.player.clips.clear()
        self.player.prepare(True, self.cancel)
        self.assertEqual(len(self.blocks), 2)
        self.assertEqual(len(self.items), 1)

    def test_fast_path_starts_only_after_final_block(self):
        started = Future()
        events = []
        self.cancel.wait = Mock()
        def request(api, **data):
            events.append((api, started.done()))
        hub.play_once(request, "a" * 300000, 5., self.cancel, started=started, size=hub.BLOCK_SIZE)
        self.assertEqual(events, [(4001, False), (4003, False), (4003, False), (4002, True)])

    def test_cached_play_uses_one_rpc_and_cancels_only_the_matching_track(self):
        self.player.library["track"] = "mine"
        for uid in ("mine", "other"):
            self.cancel.clear()
            def play(api, **data):
                self.player.state = time.monotonic(), "in_use", True, uid
                self.cancel.set()
            self.player.request = Mock(side_effect=play)
            self.player._play_library("track", 20, self.cancel, None)
            expected = [call(hub.PLAY_ONCE, unique_id="mine")]
            if uid == "mine":
                expected.append(call(hub.PAUSE))
            self.assertEqual(self.player.request.call_args_list, expected)

    def test_early_stop_switches_to_temporary_playback_once(self):
        self.player.prepare(True, self.cancel)
        self.player.player_state = Mock(return_value=("not_in_use", False))
        self.player.state = time.monotonic() + .7, "not_in_use", False, ""
        self.player.request = Mock()
        with patch.object(hub, "play_once") as fallback:
            for _ in range(2):
                self.player.play(speaker.PLAY, "Dance1", self.cancel)
        self.assertEqual(fallback.call_count, 2)
        self.player.request.assert_called_once_with(hub.PLAY_ONCE, unique_id="id")
