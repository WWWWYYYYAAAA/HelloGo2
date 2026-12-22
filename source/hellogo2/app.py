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

from .audio import SpeakerOutput, add_speaker_option
from .backends import add_vision_options, check_vision_options
from .compat import configure_dds
from .dashboard import add_web_options, serve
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
    for i in range(40):
        now = i / 10
        pad = Pad(now, L1 if 1 <= i < 13 or 28 <= i <= 39 else 0)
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
    return play, sd.stop


def voice_prompts(speaker, stack, *, clips=False):
    """语音在独立线程中发送，音响不在线也不阻塞运动循环。"""
    if not isinstance(speaker, SpeakerOutput):
        speaker = SpeakerOutput(speaker, "external")
        stack.callback(speaker.close)
    if clips:
        return speaker.play_action
    return lambda text: speaker.enqueue(speaker.service.SAY, text)


def run(args):
    capture = args.capture
    configure_dds()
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
        output = None
        if args.speaker:
            output = SpeakerOutput(args.speaker, args.speaker_output)
            stack.callback(output.close)
            print("音响输出", args.speaker_output, flush=True)
            if not args.audio:
                output.prepare(args.preload_audio, stop)
            if stop.is_set():
                return
        web = None
        if args.web:
            program = "monitor" if args.monitor else "drive" if args.drive else "main"
            if capture:
                program = "capture"
            web = stack.enter_context(serve(args.host, args.port, args.interface,
                                            sensors.snapshot(None), program, args.dance,
                                            speaker=output, allow_forward=args.allow_forward,
                                            gesture_clearance=args.gesture_clearance))
        # 驾驶和基本监测的网页可以只预览视频，无需额外安装手势模型。
        camera = None
        if args.vision or args.web:
            camera = stack.enter_context(Camera(
                args.models, args.web or bool(capture), preview=not args.vision,
                backend=args.backend, device=args.device))
        if not args.monitor:
            play, stop_audio = audio_player(args.audio, stack) if args.audio else (None, None)
            announce = voice_prompts(output, stack) if output else None
            if output and play is None:
                play = voice_prompts(output, stack, clips=True)
                stop_audio = output.stop_playback
            # 与参考工程一致，长动作和交还手柄允许等待 10 秒。独立客户端
            # 避免招手等动作阻塞姿态刷新、网页和 L1 退出检测。
            worker = None if args.drive else stack.enter_context(ThreadPoolExecutor(max_workers=1))
            session = SportSession(connect_sport(), audio=play, worker=worker, stop_audio=stop_audio,
                                   action_client=connect_sport(timeout=10.0) if worker else None)
            controller = Controller(session, route, drive=args.drive, dance=args.dance, music=play,
                                    look=args.look, announce=announce, allow_forward=args.allow_forward,
                                    gesture_clearance=args.gesture_clearance)
            stack.callback(controller.close)
            if not args.drive:
                print(f"抬头{'开启' if args.look else '关闭'}，舞蹈{'开启' if args.dance else '关闭'}。")
                if not capture:
                    print(f"前跳和前扑{'长按 L2 一秒解锁一次，前方须超过 1.50 米' if args.allow_forward else '仅预览'}，"
                          f"普通动作测距{'开启' if args.gesture_clearance else '关闭'}，请确认前方及落点无人。")
            print("真机模式，请先确认原厂手柄可用、机器狗已站稳、场地已清空。")
        else:
            print("只读监测，原厂手柄仍有效。")
        # 互动主循环跟随参考 C++ 控制器的 50 Hz 目标。
        period = 0.05 if args.monitor or args.drive else 1.0 / 50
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
                          f" | sport mode={inputs.mode} code={inputs.error} | {inputs.scene}", flush=True)
                    last_print = now
                command = "只读监测"
            else:
                if web and web.gesture_settings is not None:
                    controller.configure(web.gesture_settings)
                if capture:
                    capture.tick(controller, now, inputs)
                else:
                    controller.tick(now, inputs)
                status, command = controller.status, session.command
                if camera and camera.warning and inputs.scene is None and not controller.action:
                    status = camera.warning
                if web:
                    web.interacting = controller.interacting
                    web.action_locked = controller.interacting and (bool(controller.action) or controller.action_stopping)
                    web.forward_unlocked = controller.unlocked_at is not None
                    web.expected = controller.expected
                if status != last_status:
                    detail = f"（当前 {inputs.distance:.2f} m）" if status.startswith(("前方距离不足", "请保持周围空旷")) else ""
                    prefix = "手势互动中 · " if controller.interacting else ""
                    print(prefix + status + detail, flush=True)
                    last_status = status
            if web:
                display = replace(inputs, scene=camera.display_scene) if camera else inputs
                web.latest = (display, status, command, args.interface)
            stop.wait(max(0, period - (time.monotonic() - now)))


def start(*, monitor=False, drive=False, speaker=None, capture=None):
    parser = argparse.ArgumentParser(description="Go2 只读检查" if monitor else "Go2 高层控制")
    parser.add_argument("interface", help="连接 Go2 的网卡名")
    parser.set_defaults(capture=capture, monitor=monitor, drive=drive, speaker=speaker, vision=not drive and not monitor,
                        trajectory=None, audio=None, look=False, dance=False, allow_forward=False,
                        gesture_clearance=False)
    add_web_options(parser)
    add_vision_options(parser)
    parser.add_argument("--models", type=Path, default=Path(__file__).resolve().parents[2] / "models")
    if monitor:
        parser.add_argument("--vision", action="store_true", help="要求完整视觉模型，关闭网页时仍检查视觉")
    elif capture:
        parser.set_defaults(look=True, gesture_clearance=True)
    elif not drive:
        add_speaker_option(parser)
        parser.add_argument("--trajectory", type=Path, help="循环轨迹 CSV，默认原地")
        forward = parser.add_mutually_exclusive_group()
        forward.add_argument("--no-forward", dest="allow_forward", action="store_false",
                             help="前跳和前扑改为仅预览，默认允许执行")
        forward.add_argument("--allow-forward", action="store_true", help=argparse.SUPPRESS)
        parser.add_argument("--gesture-clearance", action="store_true",
                            help="开启普通动作测距。前跳和前扑始终要求长按 L2 解锁且前方超过 1.50 米")
        parser.set_defaults(dance=True, look=True, allow_forward=True)
        for name, description in (("look", "行人靠近时抬头"), ("dance", "手势触发舞蹈")):
            group = parser.add_mutually_exclusive_group()
            group.add_argument("--no-" + name, dest=name, action="store_false",
                               help="关闭默认启用的" + description)
            group.add_argument("--" + name, dest=name, action="store_true", help=argparse.SUPPRESS)
        parser.add_argument("--audio", type=Path, help="仅动作录音改为从本机声卡播放")
    args = parser.parse_args()
    if getattr(args, "preload_audio", False) and (args.audio or args.speaker_output != "builtin"):
        parser.error("--preload-audio 仅适用于机身扬声器，不可同时使用 --audio 或 --speaker external")
    check_vision_options(parser, args, required=args.vision)
    try:
        run(args)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"退出，原因是 {exc}\n")
