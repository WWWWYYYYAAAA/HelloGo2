"""给 USB 音响发一句话或点播录音。用法见 tools/README.md。"""

import argparse
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import wave
from contextlib import ExitStack
from pathlib import Path
from queue import Full, Queue

SAY = "rt/hellogo2/speaker/say"
PLAY = "rt/hellogo2/speaker/play"
VOLUME = "rt/hellogo2/speaker/volume"
DEVICE = "plughw:CARD=MCP01,DEV=0"
ROOT = Path(__file__).resolve().parents[1]
CLIPS = {"Hello": "Hello.wav", "Heart": "baby_gowl_heart.wav",
         "Dance1": "dance_music_23sec.wav", "Dance2": "dance2_35sec.wav"}
MAX_CHARS = 120


def check(topic, data):
    if not data.strip() or len(data) > MAX_CHARS or "\0" in data:
        raise ValueError(f"请输入 1 到 {MAX_CHARS} 个字符，不能全为空白或包含 NUL")
    if topic == PLAY and data.strip() not in CLIPS:
        raise ValueError("未知录音，可用名称为 " + ", ".join(CLIPS))
    if topic == VOLUME and not re.fullmatch(r"100|[0-9]{1,2}", data.strip()):
        raise ValueError("音量必须是 0 到 100 的整数")
    return data.strip()


def load_voice(chinese):
    import sherpa_onnx as sherpa

    if chinese:
        folder = ROOT / "models/vits-melo-tts-zh_en"
        model = folder / "model.onnx"
        options = {"lexicon": str(folder / "lexicon.txt")}
    else:
        folder = ROOT / "models/vits-piper-en_US-lessac-medium"
        model = folder / "en_US-lessac-medium.onnx"
        options = {"data_dir": str(folder / "espeak-ng-data")}
    if not model.is_file():
        raise RuntimeError("缺少语音模型，请运行 bash tools/download_voice.sh " + ("zh" if chinese else "en"))
    vits = sherpa.OfflineTtsVitsModelConfig(
        model=str(model), tokens=str(folder / "tokens.txt"), **options)
    config = sherpa.OfflineTtsConfig(
        model=sherpa.OfflineTtsModelConfig(vits=vits, num_threads=2))
    if not config.validate():
        raise RuntimeError(f"请检查模型目录 {folder}")
    return sherpa.OfflineTts(config)


class Speaker:
    def __init__(self, device=DEVICE, sink=None, audio_dir=ROOT / "Audio", basic=False):
        self.player = ["paplay", "--device=" + sink] if sink else ["aplay", "-q", "-D", device]
        self.sink = sink
        self.device = device
        self.audio_dir = audio_dir
        self.basic = basic
        for program in [self.player[0]] + (["espeak-ng"] if basic else []):
            if not shutil.which(program):
                raise RuntimeError(f"找不到 {program}，请按 tools/README.md 安装播放依赖")
        # 常驻英文模型，只在收到中文时加载第二个模型。
        self.voices = {} if basic else {"en": load_voice(False)}

    def volume(self, value):
        level = int(check(VOLUME, value))
        percent = f"{level}%"
        if self.sink:
            commands = [["pactl", "set-sink-volume", self.sink, percent]]
        elif self.device == DEVICE:
            # MCP01 有独立的主音量和左右声道音量，只改一组可能仍然很轻。
            mixer = ["amixer", "-q", "-c", "MCP01", "sset"]
            commands = [mixer + ["PCM,1", percent],
                        mixer + ["PCM,0", percent, "unmute" if level else "mute"]]
        else:
            raise ValueError("自定义 ALSA 设备未指定混音器，不更改音量")
        for command in commands:
            subprocess.run(command, check=True, timeout=3)
        print(f"音量已设置为 {percent}", flush=True)

    def synthesize(self, text, wav):
        lang = "zh" if re.search(r"[\u3400-\u9fff]", text) else "en"
        if self.basic:
            # 指定空设备，避免 eSpeak NG 1.50 在合成时唤醒 PulseAudio 抢占声卡。
            voice = "cmn" if lang == "zh" else "en-us"
            subprocess.run(["espeak-ng", "-d", "null", "-v", voice, "-s", "155",
                            "-b", "1", "--stdin", "-w", str(wav)],
                           input=text.encode("utf-8"), check=True, timeout=10)
            return

        import numpy as np

        if lang not in self.voices:
            self.voices[lang] = load_voice(True)
        audio = self.voices[lang].generate(text=text, sid=0, speed=0.97)
        samples = np.asarray(audio.samples, dtype=np.float32)
        if not samples.size or not np.isfinite(samples).all() or not samples.any():
            raise ValueError("没有合成有效语音")
        # 提高偏轻的语音电平，保留峰值余量，不改系统音量。
        samples *= min(8.0, 0.93 / np.max(np.abs(samples)))
        with wave.open(str(wav), "wb") as stream:
            stream.setparams((1, 2, audio.sample_rate, 0, "NONE", ""))
            stream.writeframes((samples * 32767).astype("<i2").tobytes())

    def play(self, topic, data):
        if topic == PLAY:
            # 话题只能选择本地录音名，不能指定文件路径。
            wav = self.audio_dir / CLIPS[data]
            if not wav.is_file():
                raise FileNotFoundError(wav)
            subprocess.run(self.player + [str(wav)], check=True, timeout=90)
            return
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "speech.wav"
            self.synthesize(data, wav)
            subprocess.run(self.player + [str(wav)], check=True, timeout=90)


def serve(speaker):
    from unitree_sdk2py.core.channel import ChannelSubscriber
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    # 两个话题共用一个播放队列。DDS 回调不等待合成和播放。
    pending = Queue(maxsize=4)

    def receive(topic, message):
        try:
            pending.put_nowait((topic, check(topic, message.data)))
        except ValueError as error:
            print(f"忽略消息，{error}", file=sys.stderr)
        except Full:
            print("有 4 句正在排队，忽略新消息", file=sys.stderr)

    def adjust(message):
        try:
            speaker.volume(message.data)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(f"调节音量失败，{error}", file=sys.stderr)

    with ExitStack() as stack:
        # SDK 单独处理音量消息，正在播放的录音也能立即调整。
        volume = ChannelSubscriber(VOLUME, String_)
        volume.Init(adjust, 8)
        stack.callback(volume.Close)
        for topic in (SAY, PLAY):
            subscriber = ChannelSubscriber(topic, String_)
            subscriber.Init(lambda message, key=topic: receive(key, message))
            stack.callback(subscriber.Close)
        print(f"正在监听 {SAY}、{PLAY} 和 {VOLUME}，输出到 {speaker.player[-1]}", flush=True)
        while True:
            topic, data = pending.get()
            try:
                speaker.play(topic, data)
                print(f"{topic} 播放完成", flush=True)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                print(f"播放失败，{error}", file=sys.stderr)


def send(topic, data):
    from unitree_sdk2py.core.channel import ChannelPublisher
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    message = String_(check(topic, data))
    publisher = ChannelPublisher(topic, String_)
    publisher.Init()
    try:
        if not publisher.Write(message, 3.0):
            raise RuntimeError("发送失败，请检查服务是否启动、网卡和 DDS 域是否正确")
        print(f"已发送到 {topic}")
    finally:
        publisher.Close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    server = commands.add_parser("serve", help="在接音响的电脑上运行 DDS 服务")
    sender = commands.add_parser("say", help="发送一句话")
    clip = commands.add_parser("play", help="点播 PC2 上的录音")
    volume = commands.add_parser("volume", help="调整音量，0 为静音")
    test = commands.add_parser("test", help="直接测试音响，无需 DDS")
    for cmd in (server, sender, clip, volume):
        cmd.add_argument("interface", help="连接 Go2 的网卡名，本机测试用 lo")
        cmd.add_argument("--domain", type=int, default=0, help="DDS 域，默认 0")
    for cmd in (server, test):
        output = cmd.add_mutually_exclusive_group()
        output.add_argument("--device", default=DEVICE, help=f"ALSA 设备，默认 {DEVICE}")
        output.add_argument("--sink", help="改用桌面 PulseAudio 的指定输出名称")
        cmd.add_argument("--basic", action="store_true", help="改用轻量的 eSpeak NG")
    server.add_argument("--audio-dir", type=Path, default=ROOT / "Audio", help="录音目录")
    server.add_argument("--volume", help="启动音量 0 到 100，默认保持不变")
    volume.add_argument("level", help="音量 0 到 100")
    sender.add_argument("text", help="要说的文字")
    clip.add_argument("name", choices=CLIPS)
    test.add_argument("text", nargs="?", default="Hello! I'm your robot dog. Nice to meet you!")
    args = parser.parse_args()

    try:
        if args.command == "test":
            Speaker(args.device, args.sink, basic=args.basic).play(SAY, check(SAY, args.text))
            return

        from unitree_sdk2py.core.channel import ChannelFactoryInitialize

        try:
            ChannelFactoryInitialize(args.domain, args.interface)
        except Exception as error:
            raise RuntimeError(f"DDS 初始化失败，请检查网卡 {args.interface} 和域 {args.domain}") from error

        if args.command == "serve":
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            speaker = Speaker(args.device, args.sink, args.audio_dir, args.basic)
            if args.volume is not None:
                speaker.volume(args.volume)
            serve(speaker)
        elif args.command == "say":
            send(SAY, args.text)
        elif args.command == "volume":
            send(VOLUME, args.level)
        else:
            send(PLAY, args.name)
    except KeyboardInterrupt:
        pass
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"退出，原因是 {error}\n")


if __name__ == "__main__":
    main()
