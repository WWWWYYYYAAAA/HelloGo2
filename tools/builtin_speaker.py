"""Go2 机身扬声器实验。默认只读，--say 才发送一次临时语音。

参考 https://legion1581.github.io/unitree_webrtc_sdk/go2/audio-hub/
本工具用 Unitree SDK2 直接访问 DDS，不需要 WebRTC 或 PC2 的 USB 音响。
"""
import argparse
import base64
import json
import tempfile
import time
import wave
from pathlib import Path

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber
from unitree_sdk2py.go2.vui.vui_client import VuiClient
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_
from unitree_sdk2py.rpc.client import Client

LIST, MODE = 1001, 1010
ENTER, EXIT, UPLOAD = 4001, 4002, 4003


def speech(text):
    import numpy as np
    from tools.speaker import Speaker, check, SAY

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.wav"
        Speaker(device="null").synthesize(check(SAY, text), path)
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


def play_once(call, encoded, duration):
    size = 16384
    count = (len(encoded) + size - 1) // size
    call(ENTER)
    try:
        for i in range(count):
            chunk = encoded[i * size:(i + 1) * size]
            call(UPLOAD, current_block_index=i + 1, total_block_number=count,
                 current_block_size=len(chunk), block_content=chunk)
        time.sleep(duration + 1.0)
    finally:
        call(EXIT)


def run(interface, text):
    clip = speech(text) if text is not None else None
    ChannelFactoryInitialize(0, interface)
    hub = Client("audiohub", False)
    hub.SetTimeout(2)
    for api in (LIST, MODE, ENTER, EXIT, UPLOAD):
        hub._RegistApi(api, 0)

    def request(api, **data):
        code, response = hub._Call(api, json.dumps(data))
        if code:
            raise RuntimeError(f"AudioHub {api} 返回 {code}")
        return response

    state = None

    def observe(message):
        nonlocal state
        try:
            data = json.loads(message.data)
            state = (time.monotonic(), data["play_state"], data["is_playing"])
        except (KeyError, TypeError, ValueError):
            state = None

    sub = ChannelSubscriber("rt/audiohub/player/state", String_)
    sub.Init(observe, 4)
    try:
        vui = VuiClient()
        vui.Init()
        vui.SetTimeout(2)
        code, volume = vui.GetVolume()
        if code:
            raise RuntimeError(f"VUI 查询音量返回 {code}")
        mode = json.loads(request(MODE))["play_mode"]
        count = len(json.loads(request(LIST))["audio_list"])
        print(f"Go2 机身音量 {volume}/10，模式 {mode}，音频数 {count}")
        current = state
        if not current or time.monotonic() - current[0] > 1:
            raise RuntimeError("没有最新的播放器状态")
        print("播放器状态", current[1:])
        if clip is not None:
            if current[1:] != ("not_in_use", False):
                raise RuntimeError("播放器正在使用，跳过试音")
            play_once(request, *clip)
            print("临时语音已发送，已退出扩音模式")
    finally:
        sub.Close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="直连机器狗的网卡")
    parser.add_argument("--say", help="合成并发送一句低电平语音。省略时只查询")
    args = parser.parse_args()
    try:
        run(args.interface, args.say)
    except (ValueError, RuntimeError, ImportError, OSError) as error:
        parser.exit(1, f"{error}\n")
