"""机身扬声器的离线协议测试，不连接设备。"""

import unittest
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
