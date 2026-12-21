"""临时采集 Go2 抬头后的手势照片。运行 python3 scripts/capture.py eth0。"""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from hellogo2.app import start
from hellogo2.control import ACTIONS


class Capture:
    def __init__(self, directory, writer):
        self.directory = directory
        self.writer = writer
        self.pending = None
        self.ready_at = None
        self.last = {}
        self.count = {}

    def tick(self, controller, now, inputs):
        # 只有看板和存档保留手势。控制器始终收到空手势，仍负责 L1 和姿态。
        scene = inputs.scene
        if scene:
            inputs = replace(inputs, scene=replace(scene, gesture=""))
        controller.tick(now, inputs)
        if self.pending and self.pending.done():
            self.pending.result()
            self.pending = None
        if not (controller.interacting and controller.session.tilted and
                controller.look_sent is None and controller.exit_since is None and
                len(inputs.attitude) == 2 and inputs.attitude[1] <= -0.05 and
                0 <= now - inputs.sport_stamp <= 0.5):
            self.ready_at = None
            return
        if self.ready_at is None:
            self.ready_at = now + 5
            print("已确认抬头，5 秒后开始采集。", flush=True)
        if (not scene or scene.stamp < self.ready_at or not 0 <= now - scene.stamp <= .75
                or scene.held or not scene.jpeg or not scene.hand_landmarks
                or scene.gesture not in ACTIONS or len(scene.boxes) != 1 or self.pending):
            return
        name = scene.gesture
        if scene.stamp - self.last.get(name, -10) < .45:
            return
        self.last[name] = scene.stamp
        # 每种手势滚动保留最近 12 张，避免长时间运行占满磁盘。
        index = self.count.get(name, 0)
        self.count[name] = index + 1
        self.pending = self.writer.submit(self.save, scene, index % 12)

    def save(self, scene, index):
        path = self.directory / f"{scene.gesture}-{index:02d}.jpg"
        path.write_bytes(scene.jpeg)
        meta = dict(gesture=scene.gesture, boxes=scene.boxes, stamp=scene.stamp,
                    hand_landmarks=scene.hand_landmarks)
        path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
        print("已采集", path.name, flush=True)


if __name__ == "__main__":
    directory = Path(tempfile.mkdtemp(prefix="hellogo2-capture-"))
    print("仅抬头，手势不会触发动作。照片目录", directory, flush=True)
    with ThreadPoolExecutor(max_workers=1) as writer:
        capture = Capture(directory, writer)
        start(capture=capture)
        if capture.pending:
            capture.pending.result()
