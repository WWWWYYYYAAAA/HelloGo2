"""Go2 机身扬声器。默认只读，--say 才发送一次临时语音。

参考 https://legion1581.github.io/unitree_webrtc_sdk/go2/audio-hub/
本工具用 Unitree SDK2 直接访问 DDS，不需要 WebRTC 或 PC2 的 USB 音响。
"""
import argparse
import base64
import hashlib
import io
import json
import tempfile
import time
import wave
from pathlib import Path
from threading import Event

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber
from unitree_sdk2py.go2.vui.vui_client import VuiClient
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_
from unitree_sdk2py.rpc.client import Client

LIST, PAUSE, MODE, PLAY_ONCE, STORE = 1001, 1003, 1010, 1011, 2001
BLOCK_SIZE = 256 * 1024  # SDK2 有线 DDS 实测，减少逐块 RPC 往返
ENTER, EXIT, UPLOAD = 4001, 4002, 4003


def speech(text):
    import numpy as np
    from tools.speaker import Synthesizer, check, SAY

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.wav"
        Synthesizer().synthesize(check(SAY, text), path)
        with wave.open(str(path), "rb") as src:
            params = src.getparams()
            samples = np.frombuffer(src.readframes(params.nframes), dtype="<i2")
        duration = params.nframes / params.framerate
        if duration > 10:
            raise ValueError("试音请使用 10 秒以内的短句")
        # 只减小测试文件的振幅，机身 0 到 10 档的音量设置保持原样。
        with wave.open(str(path), "wb") as dst:
            dst.setparams(params)
            dst.writeframes((samples * 0.125).astype("<i2").tobytes())
        return base64.b64encode(path.read_bytes()).decode("ascii"), duration


def play_once(call, encoded, duration, cancel=None, *, started=None, size=16384):
    count = (len(encoded) + size - 1) // size
    if cancel is not None and cancel.is_set():
        return
    call(ENTER)
    try:
        for i in range(count):
            if cancel is not None and cancel.is_set():
                return
            chunk = encoded[i * size:(i + 1) * size]
            call(UPLOAD, current_block_index=i + 1, total_block_number=count,
                 current_block_size=len(chunk), block_content=chunk)
        if started is not None:
            started.set_result(time.monotonic())
        if cancel is None:
            time.sleep(duration + 1.0)
        else:
            cancel.wait(duration + 0.25)
    finally:
        call(EXIT)


def vui_client():
    vui = VuiClient()
    vui.Init()
    vui.SetTimeout(2)
    return vui


def encode_wav(source):
    """机身只接收 WAV。将长录音转成单声道，减少 DDS 分块。"""
    import audioop

    with wave.open(str(source) if isinstance(source, Path) else source, "rb") as wav:
        rate, channels = wav.getframerate(), wav.getnchannels()
        if wav.getsampwidth() != 2 or channels not in (1, 2) or wav.getcomptype() != "NONE":
            raise ValueError("机身播放需要 16 位单声道或双声道 PCM WAV")
        duration = wav.getnframes() / rate
        if not 0 < duration <= 60:
            raise ValueError("机身播放支持 60 秒以内的录音")
        pcm = wav.readframes(wav.getnframes())
    if channels == 2:
        pcm = audioop.tomono(pcm, 2, .5, .5)
    if rate > 24000:
        pcm, _ = audioop.ratecv(pcm, 2, 1, rate, 24000, None)
        rate = 24000
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        wav.writeframes(pcm)
    return base64.b64encode(data.getvalue()).decode("ascii"), duration


def library_name(key, encoded):
    # 内容变化后使用新名字。旧文件留给机主自行管理。
    digest = hashlib.sha256(encoded.encode("ascii")).hexdigest()[:12]
    return f"HG_{key}_{digest}"


def upload_clip(request, name, encoded, cancel):
    raw = base64.b64decode(encoded, validate=True)
    count = (len(encoded) + BLOCK_SIZE - 1) // BLOCK_SIZE
    metadata = dict(file_name=name, file_type="wav", file_size=len(raw),
                    file_md5=hashlib.md5(raw).hexdigest(),  # 兼容旧版 AudioHub 文件校验字段
                    create_time=int(time.time() * 1000), total_block_number=count)
    start = last = time.monotonic()
    print(f"{name} 开始上传，共 {count} 块", flush=True)
    for i in range(count):
        if cancel.is_set():
            return
        block = encoded[i * BLOCK_SIZE:(i + 1) * BLOCK_SIZE]
        request(STORE, **metadata, current_block_index=i + 1,
                current_block_size=len(block), block_content=block)
        now = time.monotonic()
        if now - last >= 1 or i + 1 == count:
            print(f"{name} 已传 {i+1}/{count} 块，耗时 {now-start:.2f} 秒", flush=True)
            last = now


class AudioHub:
    """使用已初始化的 DDS 域。固定录音优先按机身音频库 ID 点播。"""

    def __init__(self):
        self.hub = Client("audiohub", False)
        self.hub.SetTimeout(2)
        for api in (LIST, MODE, PAUSE, PLAY_ONCE, STORE, ENTER, EXIT, UPLOAD):
            self.hub._RegistApi(api, 0)
        self.state = None
        self.ready = Event()
        self.sub = ChannelSubscriber("rt/audiohub/player/state", String_)
        self.sub.Init(self.observe, 4)
        self.tts = None
        self.clips = {}
        self.library = {}
        self.paused_id = None
        self.library_failed = False

    def observe(self, message):
        try:
            data = json.loads(message.data)
            self.state = (time.monotonic(), data["play_state"], data["is_playing"],
                          data.get("current_audio_unique_id"))
        except (KeyError, TypeError, ValueError):
            self.state = None
        self.ready.set()

    def request(self, api, **data):
        code, response = self.hub._Call(api, json.dumps(data))
        if code:
            raise RuntimeError(f"AudioHub {api} 返回 {code}")
        return response

    def player_state(self):
        self.ready.wait(1.5)
        current = self.state
        if not current or time.monotonic() - current[0] > 1:
            raise RuntimeError("没有最新的播放器状态")
        return current[1:3]

    def _library(self):
        items = json.loads(self.request(LIST))["audio_list"]
        return {row["CUSTOM_NAME"]: row["UNIQUE_ID"] for row in items
                if isinstance(row, dict) and isinstance(row.get("CUSTOM_NAME"), str)
                and isinstance(row.get("UNIQUE_ID"), str) and row["UNIQUE_ID"]}

    def _clip(self, key):
        from tools import speaker
        path = speaker.ROOT / "Audio" / speaker.CLIPS[key]
        info = path.stat()
        version = (info.st_mtime_ns, info.st_size)
        cached = self.clips.get(key)
        if not cached or cached[0] != version:
            encoded, duration = encode_wav(path)
            cached = (version, library_name(key, encoded), encoded, duration)
            self.clips[key] = cached
        return cached[1:]

    def prepare(self, preload, cancel):
        """在音频工作线程预编码。只有显式要求预存时才写入机身。"""
        from tools import speaker
        for key in speaker.CLIPS:
            if cancel.is_set():
                return
            try:
                self._clip(key)
            except (OSError, ValueError, wave.Error, EOFError) as exc:
                print(f"跳过录音 {key}，{exc}", flush=True)
        if not self.clips or cancel.is_set() or not preload:
            return
        self.library = self._library()
        if any(clip[1] not in self.library for clip in self.clips.values()):
            self.hub.SetTimeout(10)
            try:
                for _, name, encoded, _ in self.clips.values():
                    if cancel.is_set():
                        return
                    if name in self.library:
                        continue
                    upload_clip(self.request, name, encoded, cancel)
                    if cancel.is_set():
                        return
                    print("等待机身音频库确认", flush=True)
                    for _ in range(3):
                        self.library = self._library()
                        if name in self.library:
                            break
                        if cancel.wait(.25):
                            return
                    else:
                        raise RuntimeError(f"音频库未确认 {name}")
            finally:
                self.hub.SetTimeout(2)
        hits = sum(clip[1] in self.library for clip in self.clips.values())
        print(f"机身音频库已匹配 {hits}/{len(self.clips)} 个录音", flush=True)

    def _play_library(self, name, duration, cancel, started):
        uid = self.library[name]
        self.ready.clear()
        start = time.monotonic()
        try:
            self.request(PLAY_ONCE, unique_id=uid)
            print(f"机身点播 {name}，回执耗时 {(time.monotonic()-start)*1000:.0f} ms", flush=True)
        except RuntimeError:
            # 超时也可能已经播放。仅让下次触发回退，避免本次重复播放。
            self.library.pop(name, None)
            raise
        self.paused_id = None
        acknowledged = time.monotonic()
        # 部分固件 1011 返回成功，随后播放器在一秒内自动退出。
        # 只在确认提前空闲时回退，不能抢占其他播放，也不能在取消后重播。
        if duration > 3:
            while not cancel.is_set() and time.monotonic() - acknowledged < 1.2:
                state = self.state
                if state and state[0] > acknowledged + .4 and state[1:3] == ("not_in_use", False):
                    self.library_failed = True
                    print("机身音频库提前停止，本次运行改用快速临时播放", flush=True)
                    return False
                if state and state[2] and state[3] and state[3] != uid:
                    raise RuntimeError("机身播放已切换到其他录音")
                cancel.wait(.025)
        if started is not None and not cancel.is_set():
            started.set_result(acknowledged)
        if not cancel.wait(max(0, duration + .25 - (time.monotonic() - acknowledged))):
            return True
        # Pause 是全局命令。确认仍在播放本次点播的录音，避免打断别的播放器。
        deadline = time.monotonic() + .55
        while time.monotonic() < deadline:
            self.ready.clear()
            state = self.state
            if state and start <= state[0] and time.monotonic() - state[0] <= 1 and state[2]:
                if state[3] == uid:
                    self.request(PAUSE)
                    self.paused_id = uid
                else:
                    print("当前播放 ID 不匹配，跳过全局暂停", flush=True)
                return True
            self.ready.wait(max(0., deadline - time.monotonic()))
        print("未确认机身仍在播放本次录音，跳过全局暂停", flush=True)
        return True

    def play(self, topic, value, cancel, started=None):
        from tools import speaker
        name = None
        if topic == speaker.PLAY:
            name, encoded, duration = self._clip(value)
        else:
            if self.tts is None:
                self.tts = speaker.Synthesizer()
            wav = io.BytesIO()
            self.tts.synthesize(value, wav)
            wav.seek(0)
            encoded, duration = encode_wav(wav)
        if cancel.is_set():
            return
        state = self.player_state()
        paused = (self.paused_id and self.state and self.state[3] == self.paused_id
                  and state == ("in_use", False))
        if state != ("not_in_use", False) and not paused:
            raise RuntimeError("机身播放器正在使用")
        if cancel.is_set():
            return
        try:
            if name in self.library and not self.library_failed:
                if self._play_library(name, duration, cancel, started):
                    return
            # 临时扩音只上传一次，最后一块确认后才开始计算舞蹈前奏。
            play_once(self.request, encoded, duration, cancel, started=started, size=BLOCK_SIZE)
        finally:
            self.ready.clear()

    def close(self):
        self.sub.Close()


def run(interface, text):
    clip = speech(text) if text is not None else None
    ChannelFactoryInitialize(0, interface)
    hub = AudioHub()
    try:
        code, volume = vui_client().GetVolume()
        if code:
            raise RuntimeError(f"VUI 查询音量返回 {code}")
        mode = json.loads(hub.request(MODE))["play_mode"]
        count = len(json.loads(hub.request(LIST))["audio_list"])
        print(f"Go2 机身音量 {volume}/10，模式 {mode}，音频数 {count}")
        current = hub.player_state()
        print("播放器状态", current)
        if clip is not None:
            if current != ("not_in_use", False):
                raise RuntimeError("播放器正在使用，跳过试音")
            play_once(hub.request, *clip)
            print("临时语音已发送，已退出扩音模式")
    finally:
        hub.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="直连机器狗的网卡")
    parser.add_argument("--say", help="合成并发送一句低电平语音。省略时只查询")
    args = parser.parse_args()
    try:
        run(args.interface, args.say)
    except (ValueError, RuntimeError, ImportError, OSError) as error:
        parser.exit(1, f"{error}\n")
