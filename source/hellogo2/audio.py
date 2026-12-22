"""在同一个 SDK2 域里选择 Go2 机身或外置 DDS 音响，播放不阻塞控制。"""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Event, Lock


def add_speaker_option(parser):
    parser.add_argument("--speaker", dest="speaker_output", choices=("builtin", "external"),
                        default="builtin", help="默认 builtin 机身喇叭，external 外置 DDS 音响")


class SpeakerOutput:
    def __init__(self, service, output):
        self.service = service
        self.output = output
        self.lock = Lock()
        self.volume_lock = Lock()
        self.cancel = Event()
        self.music_cancel = Event()
        self.external_music = None
        self.hub = None
        self.vui = None
        self.external_volume = None
        self.volume_publisher = None
        self.publishers = {}
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.slots = BoundedSemaphore(4)
        self.last_job = None

    def close(self):
        self.cancel.set()
        self.stop_playback()
        self.worker.shutdown(wait=True)
        if self.hub is not None:
            self.hub.close()
        for publisher in self.publishers.values():
            publisher.Close()
        with self.volume_lock:
            if self.volume_publisher is not None:
                self.volume_publisher.Close()

    def select(self, output):
        if output not in ("builtin", "external"):
            raise ValueError("未知音响")
        with self.lock:
            if self.output != output:
                # 清除旧目标的待播项目，不把旧消息转发给另一个扬声器。
                self.cancel.set()
                self.cancel = Event()
                self._cancel_music()
                self.output = output
                self.last_job = None

    def stop_playback(self):
        """只取消本次舞曲，保留网页朗读和后续播放。"""
        with self.lock:
            self._cancel_music()

    def _cancel_music(self):
        old = self.music_cancel
        old.set()
        self.music_cancel = Event()
        # 和点播走同一个工作线程及 DDS 发布器，避免停止指令抢在音乐前面。
        if self.output == "external":
            self.worker.submit(self._stop_external, old)

    def _stop_external(self, old):
        if self.external_music is not old:
            return
        self.external_music = None
        try:
            self.service.stop_dance(self.publishers[self.service.PLAY])
        except Exception as exc:
            print(f"停止外置舞曲失败，{exc}", flush=True)

    def _vui(self):
        if self.vui is None:
            from tools.builtin_speaker import vui_client
            self.vui = vui_client()
        return self.vui

    def config(self):
        output = self.output
        with self.volume_lock:
            if output == "external":
                return dict(output=output, maximum=200, level=self.external_volume)
            try:
                code, level = self._vui().GetVolume()
                if code or not isinstance(level, int) or not 0 <= level <= 10:
                    level = None
            except Exception as exc:
                print(f"机身音量暂不可用，{exc}", flush=True)
                level = None
        return dict(output=output, maximum=10, level=level)

    def volume(self, value, target):
        with self.volume_lock:
            if target != self.output or self.cancel.is_set():
                raise ValueError("音响已切换，请刷新")
            level = int(self.service.check(self.service.VOLUME, value))
            if target == "builtin":
                if level > 10:
                    raise ValueError("机身音量范围 0–10")
                code = self._vui().SetVolume(level)
                if code:
                    raise RuntimeError(f"机身音量设置失败，VUI 返回 {code}")
            else:
                if self.volume_publisher is None:
                    self.volume_publisher = self.service.create_publisher(self.service.VOLUME)
                self.service.send(self.service.VOLUME, value, self.volume_publisher)
                self.external_volume = level

    def enqueue(self, topic, value, target=None):
        if topic not in (self.service.PLAY, self.service.SAY):
            raise ValueError("未知音频操作")
        value = self.service.check(topic, value)
        with self.lock:
            if target is not None and target != self.output:
                raise ValueError("音响已切换，请刷新")
            if self.cancel.is_set() or not self.slots.acquire(blocking=False):
                return None
            music = topic == self.service.PLAY and value in ("Dance1", "Dance2")
            cancel = self.music_cancel if music else self.cancel
            job = self.worker.submit(self._send, self.output, cancel, topic, value)
            job.add_done_callback(lambda _: self.slots.release())
            self.last_job = job
            return job

    def _send(self, output, cancel, topic, value):
        if cancel.is_set():
            return False
        try:
            if output == "builtin":
                if self.hub is None:
                    from tools.builtin_speaker import AudioHub
                    self.hub = AudioHub()
                self.hub.play(topic, value, cancel)
            else:
                if topic not in self.publishers:
                    self.publishers[topic] = self.service.create_publisher(topic)
                if not cancel.is_set():
                    self.service.send(topic, value, self.publishers[topic])
                    if topic == self.service.PLAY and value in ("Dance1", "Dance2"):
                        self.external_music = cancel
            return not cancel.is_set()
        except Exception as exc:
            print(f"音频发送失败（{output}），{exc}", flush=True)
            return False

    def status(self):
        job = self.last_job
        if job is None:
            return "idle"
        if not job.done():
            return "pending"
        return "sent" if job.result() else "error"
