"""给 USB 音响发一句话或点播录音。用法见 tools/README.md。"""

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import ExitStack
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Timer

SAY = "rt/hellogo2/speaker/say"
PLAY = "rt/hellogo2/speaker/play"
STOP_DANCE = "StopDance"
VOLUME = "rt/hellogo2/speaker/volume"
DEVICE = "plughw:CARD=MCP01,DEV=0"
ROOT = Path(__file__).resolve().parents[1]
CLIPS = {"Hello": "Hello.wav", "Heart": "baby_gowl_heart.wav",
         "Dance1": "dance_music_23sec.wav", "Dance2": "dance2_35sec.wav"}
MAX_CHARS = 120
MAX_VOLUME = 200


def check(topic, data):
    if not data.strip() or len(data) > MAX_CHARS or "\0" in data:
        raise ValueError(f"请输入 1 到 {MAX_CHARS} 个字符，不能全为空白或包含 NUL")
    if topic == PLAY and data.strip() not in CLIPS:
        raise ValueError("未知录音，可用名称为 " + ", ".join(CLIPS))
    if topic == VOLUME and (not re.fullmatch(r"[0-9]{1,3}", data.strip())
                            or int(data.strip()) > MAX_VOLUME):
        raise ValueError(f"音量必须是 0 到 {MAX_VOLUME} 的整数")
    return data.strip()


def amplify_pcm16(data, gain):
    """保持普通音量逐字节不变，增益时对接近满幅的峰值软限幅。"""
    if gain <= 1:
        return data
    import numpy as np

    samples = np.frombuffer(data, dtype="<i2").astype(np.float32) * gain
    knee = 0.85 * 32767
    room = 32767 - knee
    peaks = np.abs(samples) > knee
    values = samples[peaks]
    samples[peaks] = np.sign(values) * (knee + room * np.tanh((np.abs(values) - knee) / room))
    return np.rint(samples).astype("<i2").tobytes()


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


class Synthesizer:
    """仅生成 WAV，机身播放时无需本机声卡或播放器。"""

    def __init__(self, basic=False):
        self.basic = basic
        self.voices = {} if basic else {"en": load_voice(False)}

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
        with wave.open(str(wav) if isinstance(wav, Path) else wav, "wb") as stream:
            stream.setparams((1, 2, audio.sample_rate, 0, "NONE", ""))
            stream.writeframes((samples * 32767).astype("<i2").tobytes())


class Speaker(Synthesizer):
    def __init__(self, device=DEVICE, sink=None, audio_dir=ROOT / "Audio", basic=False):
        self.player = ["paplay", "--device=" + sink] if sink else ["aplay", "-q", "-D", device]
        self.sink = sink
        self.device = device
        self.audio_dir = audio_dir
        self.gain = 1.0
        self.music_lock = Lock()
        self.music_cancel = Event()
        self.music_player = None
        for program in [self.player[0]] + (["espeak-ng"] if basic else []):
            if not shutil.which(program):
                raise RuntimeError(f"找不到 {program}，请按 tools/README.md 安装播放依赖")
        super().__init__(basic)

    def volume(self, value):
        level = int(check(VOLUME, value))
        # 硬件最多 100%，超过部分只作用于本服务的音频。
        percent = f"{min(level, 100)}%"
        target_gain = max(1.0, level / 100)
        if self.sink:
            commands = [["pactl", "set-sink-volume", self.sink, percent]]
        elif self.device == DEVICE:
            # MCP01 有独立的主音量和左右声道音量，只改一组可能仍然很轻。
            mixer = ["amixer", "-q", "-c", "MCP01", "sset"]
            commands = [mixer + ["PCM,1", percent],
                        mixer + ["PCM,0", percent, "unmute" if level else "mute"]]
        else:
            raise ValueError("自定义 ALSA 设备未指定混音器，不更改音量")
        self.gain = min(self.gain, target_gain)
        for command in commands:
            subprocess.run(command, check=True, timeout=3)
        self.gain = target_gain
        print(f"目标音量 {level}%，混音器 {percent}，软件增益 {self.gain:.2f}×", flush=True)

    def stop_dance(self):
        # 只终止本服务启动的舞曲播放器，排队的旧舞曲也不再播放。
        with self.music_lock:
            self.music_cancel.set()
            self.music_cancel = Event()
            if self.music_player is not None:
                self.music_player.terminate()

    def _stream(self, wav, cancel=None):
        # 分块取最新增益，使播放中的录音也能跟随滑块。原文件不变。
        with wave.open(str(wav), "rb") as stream:
            if stream.getsampwidth() != 2 or stream.getcomptype() != "NONE":
                raise ValueError("仅支持 16 位 PCM WAV")
            rate, channels = stream.getframerate(), stream.getnchannels()
            if self.sink:
                fmt = ["--raw", "--format=s16le", f"--rate={rate}", f"--channels={channels}"]
            else:
                fmt = ["-t", "raw", "-f", "S16_LE", "-r", str(rate), "-c", str(channels),
                       "--buffer-time=100000"]
            with subprocess.Popen(self.player + fmt, stdin=subprocess.PIPE) as player:
                if cancel is not None:
                    with self.music_lock:
                        if cancel.is_set():
                            player.terminate()
                            return
                        self.music_player = player
                timer = Timer(90, player.kill)
                timer.start()
                try:
                    with player.stdin as pipe:
                        while cancel is None or not cancel.is_set():
                            block = stream.readframes(max(1, rate // 50))
                            if not block:
                                break
                            pipe.write(amplify_pcm16(block, self.gain))
                    if player.wait() and not (cancel and cancel.is_set()):
                        raise subprocess.CalledProcessError(player.returncode, player.args)
                except BrokenPipeError:
                    if not (cancel and cancel.is_set()):
                        raise
                finally:
                    timer.cancel()
                    if cancel is not None:
                        with self.music_lock:
                            self.music_player = None

    def play(self, topic, data, address=None, music_cancel=None):
        if topic == PLAY:
            # 话题只能选择本地录音名，不能指定文件路径。
            wav = self.audio_dir / CLIPS[data]
            if not wav.is_file():
                raise FileNotFoundError(wav)
            if data in ("Dance1", "Dance2"):
                cancel = music_cancel or self.music_cancel
                if not cancel.is_set():
                    self._stream(wav, cancel)
            else:
                self._stream(wav)
            return
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "speech.wav"
            self.synthesize(data, wav)
            if address and address != usb_address():
                raise RuntimeError("合成期间音响已拔出")
            self._stream(wav)


def usb_address():
    # USB 地址会在重新枚举时改变，即使 ALSA 卡号没有变化。
    try:
        return Path("/proc/asound/MCP01/usbbus").read_text().strip() or None
    except OSError:
        return None


class UsbMixer:
    def __init__(self, speaker, level, prompt=None):
        self.speaker = speaker
        self.level = check(VOLUME, level) if level is not None else None
        self.address = None
        self.prompt = prompt
        self.announced = False
        self.retry = 0
        self.ready = False
        self.lock = Lock()

    def refresh(self, level=None):
        with self.lock:
            if level is not None:
                self.level = check(VOLUME, level)
                self.ready = False
            address = usb_address()
            if address != self.address:
                self.address = address
                self.ready = False
                self.announced = False
                self.retry = 0
                print(f"MCP01 已接入 {address}" if address else "MCP01 已断开", flush=True)
            if not address:
                if level is not None:
                    print(f"MCP01 离线，已记住音量 {self.level}%", flush=True)
                return False
            if not self.ready:
                # 刚插入时 USB 已枚举，混音器可能仍在初始化。下次轮询会重试。
                if self.level is not None:
                    try:
                        self.speaker.volume(self.level)
                    except (OSError, subprocess.SubprocessError):
                        return False
                self.ready = True
            return True

    def announce(self):
        # 仅由播放线程执行。播报期间 DDS 调音量仍能立即生效。
        with self.lock:
            if not self.prompt or not self.ready or self.announced or time.monotonic() < self.retry:
                return
            if self.level is None or int(self.level) == 0:
                self.announced = True
                return
            address = self.address
        try:
            with self.lock:
                if self.address != address or int(self.level) == 0:
                    return
                self.speaker.volume(self.prompt)
            self.speaker.play(SAY, "Speaker connected. I'm ready.", address)
            with self.lock:
                if address == self.address:
                    self.announced = True
                    print("MCP01 就绪提示播放完成", flush=True)
        except (OSError, RuntimeError, ValueError, wave.Error, EOFError, subprocess.SubprocessError) as error:
            print(f"就绪提示失败，将重试。{error}", file=sys.stderr)
            self.retry = time.monotonic() + 5
        finally:
            with self.lock:
                self.ready = False
            self.refresh()


def serve(speaker, level=None, prompt=None):
    from unitree_sdk2py.core.channel import ChannelSubscriber
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    # 两个话题共用一个播放队列。DDS 回调不等待合成和播放。
    pending = Queue(maxsize=4)
    usb = UsbMixer(speaker, level, prompt) if not speaker.sink and speaker.device == DEVICE else None
    if usb:
        if os.environ.get("HELLOGO2_QUIET_START") == "1":
            # 更新服务时只跳过本次启动提示，后续拔插仍正常播报。
            usb.address = usb_address()
            usb.announced = usb.address is not None
        if not usb.refresh():
            print("等待 MCP01 接入，DDS 继续监听", flush=True)
    elif level is not None:
        speaker.volume(level)

    def receive(topic, message):
        try:
            if topic == PLAY and message.data == STOP_DANCE:
                speaker.stop_dance()
                return
            address = usb_address() if usb else None
            if usb and not address:
                print("MCP01 离线，忽略播放请求", file=sys.stderr)
                return
            pending.put_nowait((topic, check(topic, message.data), address, speaker.music_cancel))
        except ValueError as error:
            print(f"忽略消息，{error}", file=sys.stderr)
        except Full:
            print("有 4 句正在排队，忽略新消息", file=sys.stderr)

    def adjust(message):
        try:
            if usb:
                usb.refresh(message.data)
            else:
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
            if usb:
                usb.refresh()
                usb.announce()
            try:
                topic, data, address, music_cancel = pending.get(timeout=0.5 if usb else None)
            except Empty:
                continue
            if usb and (not usb.refresh() or address != usb.address):
                print("MCP01 未就绪或已换设备，忽略旧请求", file=sys.stderr)
                continue
            try:
                speaker.play(topic, data, address, music_cancel)
                print(f"{topic} 播放完成", flush=True)
            except (OSError, RuntimeError, ValueError, wave.Error, EOFError, subprocess.SubprocessError) as error:
                print(f"播放失败，{error}", file=sys.stderr)


def create_publisher(topic):
    from unitree_sdk2py.core.channel import ChannelPublisher
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    publisher = ChannelPublisher(topic, String_)
    publisher.Init()
    return publisher


def stop_dance(publisher):
    """与点播复用同一个 PLAY 发布器，保持请求顺序。"""
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_
    if not publisher.Write(String_(STOP_DANCE), 1.0):
        raise RuntimeError("外置音响未收到停止舞曲请求")


def send(topic, data, publisher=None):
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    message = String_(check(topic, data))
    own_publisher = publisher is None
    if own_publisher:
        publisher = create_publisher(topic)
    try:
        if not publisher.Write(message, 3.0):
            raise RuntimeError("发送失败，请检查服务是否启动、网卡和 DDS 域是否正确")
        print(f"已发送到 {topic}")
    finally:
        if own_publisher:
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
    server.add_argument("--volume", help="启动音量 0 到 200，默认保持不变")
    server.add_argument("--ready-volume", help="MCP01 接入提示音量，需同时指定 --volume")
    volume.add_argument("level", help="音量 0 到 200")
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
            if args.ready_volume is not None:
                check(VOLUME, args.ready_volume)
                if args.volume is None:
                    parser.error("--ready-volume 必须和 --volume 一起使用")
            serve(speaker, args.volume, args.ready_volume)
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
