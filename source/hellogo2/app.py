"""高层控制、只读检查与离线演示的公共入口。"""

import argparse
import signal
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from threading import Event

from .dashboard import serve
from .control import Controller, Inputs, L1, Pad, ZERO, load_route
from .robot import Sensors, SportSession, connect_sport
from .vision import Camera, Scene


def demo():
    class Console:
        def __getattr__(self, name):
            def show(*args):
                print(f"  SportClient.{name}({', '.join(map(str, args))})")
                return 0
            return show

    session = SportSession(Console(), clock=lambda: now)
    controller = Controller(session, [(ZERO, 10)], announce=print)
    print("离线演示 · 无网络连接")
    for i in range(30):
        now = i / 10
        pad = Pad(now, L1 if 1 <= i < 13 or i == 28 else 0)
        scene = Scene(now, i >= 16, "palm" if i >= 16 else "")
        old = controller.status
        controller.tick(now, Inputs(pad, 2.0, now, 0, now, scene))
        if controller.status != old:
            print(controller.status)


def audio_player(directory, stack):
    import numpy as np
    import sounddevice as sd

    sounds = {}
    for action, filename in {"Hello": "Hello.wav", "Heart": "baby_gowl_heart.wav",
                             "Dance1": "dance_music_23sec.wav", "Dance2": "dance2_35sec.wav"}.items():
        path = directory / filename
        if path.is_file():
            with wave.open(str(path)) as wav:
                if wav.getsampwidth() != 2:
                    raise ValueError(f"{path} 需为 16 位 PCM")
                data = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
                sounds[action] = (data.reshape(-1, wav.getnchannels()), wav.getframerate())

    def play(action):
        if action in sounds:
            sd.play(*sounds[action], blocking=False)

    stack.callback(sd.stop)
    return play


def voice_prompts(speaker, stack):
    """语音在独立线程中发送，音响不在线也不阻塞运动循环。"""
    from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

    publisher = speaker.create_publisher(speaker.SAY)
    stack.callback(publisher.Close)
    worker = stack.enter_context(ThreadPoolExecutor(max_workers=1))

    def send(text):
        try:
            if not publisher.Write(String_(text), 0.4):
                print("语音未送达，请检查 PC2 音响服务。", flush=True)
        except Exception as error:
            print(f"发送语音提示失败，{error}", flush=True)

    return lambda text: worker.submit(send, text)


def run(args):
    from unitree_sdk2py.core.channel import ChannelFactoryInitialize

    route = load_route(args.trajectory) if args.trajectory else [(ZERO, 10)]
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    try:
        ChannelFactoryInitialize(0, args.interface)
    except Exception as exc:
        raise RuntimeError(f"DDS 初始化失败，请检查网卡 {args.interface}") from exc
    with ExitStack() as stack:
        sensors = Sensors()
        sensors.subscribe(stack)
        web = None
        if args.web:
            program = "monitor" if args.monitor else "drive" if args.drive else "main"
            web = stack.enter_context(serve(args.host, args.port, args.interface,
                                            sensors.snapshot(None), program, args.dance,
                                            speaker=args.speaker))
        camera = stack.enter_context(Camera(args.models, args.web)) if args.vision else None
        if not args.monitor:
            play = audio_player(args.audio, stack) if args.audio else None
            announce = voice_prompts(args.speaker, stack) if args.speaker else None
            session = SportSession(connect_sport(), audio=play)
            controller = Controller(session, route, drive=args.drive, dance=args.dance,
                                    look=args.look, announce=announce)
            stack.callback(controller.close)
            print("真机模式，请先确认原厂手柄可用、机器狗已站稳、场地已清空。")
        else:
            print("只读监测，原厂手柄仍有效。")
        last_status = ""
        last_print = 0
        while not stop.is_set():
            if camera and camera.error and not args.monitor:
                raise RuntimeError(f"视觉线程异常，检查模型和相机服务。{camera.error}")
            inputs = sensors.snapshot(camera.scene if camera else None)
            now = time.monotonic()
            if args.monitor:
                status = inputs.fault(now, args.vision) or "数据正常"
                if camera and camera.warning:
                    status = camera.warning
                if camera and camera.error:
                    status = f"视觉异常 {camera.error}"
                if now - last_print > 0.5:
                    print(f"{status} | {inputs.pad} | 前方 {inputs.distance:.2f} m"
                          f" | sport error={inputs.error} | {inputs.scene}", flush=True)
                    last_print = now
                command = "只读监测"
            else:
                controller.tick(now, inputs)
                status, command = controller.status, session.command
                if web:
                    web.interacting = controller.interacting
                if status != last_status:
                    print(status, flush=True)
                    last_status = status
            if web:
                display = replace(inputs, scene=camera.display_scene) if camera else inputs
                web.latest = (display, status, command, args.interface)
            stop.wait(max(0, 0.05 - (time.monotonic() - now)))


def start(*, monitor=False, drive=False, web=False, speaker=None):
    parser = argparse.ArgumentParser(description="Go2 只读检查" if monitor else "Go2 高层控制")
    parser.add_argument("interface", help="连接 Go2 的网卡名")
    parser.set_defaults(monitor=monitor, drive=drive, speaker=speaker, vision=not drive and not monitor,
                        trajectory=None, audio=None, look=False, dance=False)
    parser.add_argument("--web", action="store_true", default=web, help="开启网页监控，互动模式可调节 PC2 的提示音量")
    parser.add_argument("--host", default="127.0.0.1", help="网页监听地址，默认只允许本机访问")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--models", type=Path, default=Path(__file__).resolve().parents[2] / "models")
    if monitor:
        parser.add_argument("--vision", action="store_true", help="同时检查视觉")
    elif not drive:
        parser.add_argument("--trajectory", type=Path, help="循环轨迹 CSV，默认原地")
        parser.add_argument("--dance", action="store_true", help="允许舞蹈手势")
        parser.add_argument("--look", action="store_true", help="行人靠近时小幅抬头")
        parser.add_argument("--audio", type=Path, help="可选本地音效目录")
    args = parser.parse_args()
    args.vision = args.vision or args.web
    if args.vision and any(not (args.models / name).is_file()
                           for name in ("gesture_recognizer.task", "yolov8n.onnx")):
        parser.error("缺少视觉模型，请先运行 python3 scripts/download_models.py")
    try:
        run(args)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"退出，原因是 {exc}\n")
