"""Go2 机身扬声器。默认只读，--say 才发送一次临时语音。

参考 https://legion1581.github.io/unitree_webrtc_sdk/go2/audio-hub/
本工具用 Unitree SDK2 直接访问 DDS，不需要 WebRTC 或 PC2 的 USB 音响。
"""
import argparse
import base64
import json
import io
import tempfile
import time
import wave
from pathlib import Path
from threading import Event

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber
from unitree_sdk2py.go2.vui.vui_client import VuiClient
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_
from unitree_sdk2py.rpc.client import Client

LIST, MODE = 1001, 1010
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


def play_once(call, encoded, duration, cancel=None):
    size = 16384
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


class AudioHub:
    """复用已经初始化的 DDS 网卡与域。每次仅在播放器空闲时临时占用。"""

    def __init__(self):
        self.hub = Client("audiohub", False)
        self.hub.SetTimeout(2)
        for api in (LIST, MODE, ENTER, EXIT, UPLOAD):
            self.hub._RegistApi(api, 0)
        self.state = None
        self.ready = Event()
        self.sub = ChannelSubscriber("rt/audiohub/player/state", String_)
        self.sub.Init(self.observe, 4)
        self.tts = None

    def observe(self, message):
        try:
            data = json.loads(message.data)
            self.state = time.monotonic(), data["play_state"], data["is_playing"]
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
        return current[1:]

    def play(self, topic, value, cancel):
        from tools import speaker
        if topic == speaker.PLAY:
            wav = speaker.ROOT / "Audio" / speaker.CLIPS[value]
            if not wav.is_file():
                raise FileNotFoundError(f"缺少动作录音 {wav}")
        else:
            if self.tts is None:
                self.tts = speaker.Synthesizer()
            wav = io.BytesIO()
            self.tts.synthesize(value, wav)
            wav.seek(0)
        encoded, duration = encode_wav(wav)
        if cancel.is_set():
            return
        if self.player_state() != ("not_in_use", False):
            raise RuntimeError("机身播放器正在使用")
        try:
            play_once(self.request, encoded, duration, cancel)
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
