"""网页监测，可选机身或外置音响。网页没有运动接口。"""

import argparse
import base64
import json
import math
import secrets
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit

from .audio import SpeakerOutput

BUTTONS = ("R1", "L1", "START", "SELECT", "R2", "L2", "F1", "F3",
           "A", "B", "X", "Y", "↑", "→", "↓", "←")
HTML = Path(__file__).with_name("dashboard.html")
LANGUAGES = HTML.with_name("languages.js")


def add_web_options(parser):
    """默认提供本机网页。保留旧的 --web 写法。"""
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--headless", dest="web", action="store_false",
                       help="关闭默认网页服务，在终端运行")
    group.add_argument("--web", dest="web", action="store_true", help=argparse.SUPPRESS)
    parser.set_defaults(web=True)
    parser.add_argument("--host", default="127.0.0.1", help="网页监听地址，默认仅本机访问")
    parser.add_argument("--port", type=int, default=8080, help="网页端口，默认 8080")


def number(value):
    return round(value, 3) if math.isfinite(value) else None


def telemetry(inputs, status, command, interface, after="", expected=None):
    now = time.monotonic()
    pad, scene = inputs.pad, inputs.scene
    state = dict(interface=interface, status=status, command=command,
                 sport=None, pad=None, distance=None, camera=None)
    if now - inputs.sport_stamp <= 0.5:
        state["sport"] = dict(mode=inputs.mode, error=inputs.error, height=number(inputs.height),
                              ready=not inputs.sport_fault(now, expected),
                              pitch=number(math.degrees(inputs.attitude[1])) if len(inputs.attitude) == 2 else None,
                              velocity=[number(x) for x in inputs.velocity])
    if now - inputs.range_stamp <= 0.5:
        state["distance"] = number(inputs.distance)
    if pad and now - pad.stamp <= 0.3:
        state["pad"] = dict(via_state=pad.via_state, linked=pad.linked, axes=[number(x) for x in pad.axes],
                            keys=[name for i, name in enumerate(BUTTONS) if pad.keys & (1 << i)])
    if scene and scene.jpeg and (scene.held or now - scene.stamp <= 0.75):
        camera = dict(stamp=str(scene.stamp), fps=number(scene.fps), boxes=scene.boxes,
                      held=scene.held,
                      inference_ms=number(scene.inference_ms),
                      has_yolo=scene.has_yolo, has_gestures=scene.has_gestures,
                      near=scene.person, gesture=scene.gesture)
        if after != camera["stamp"]:
            camera["image"] = base64.b64encode(scene.jpeg).decode("ascii")
            if scene.has_gestures and not scene.held:
                camera["hand_landmarks"] = scene.hand_landmarks
        state["camera"] = camera
    return state


def speaker_request(speaker, payload):
    """复用命令行工具的校验，浏览器不能指定任意话题或文件路径。"""
    if not isinstance(payload, dict) or set(payload) != {"action", "value"}:
        raise ValueError("请求格式错误")
    topics = {"say": speaker.SAY, "play": speaker.PLAY, "volume": speaker.VOLUME}
    action, value = payload["action"], payload["value"]
    if not isinstance(action, str) or action not in topics or not isinstance(value, str):
        raise ValueError("无效的音响指令")
    value.encode("utf-8")  # 不允许 JSON 中的孤立代理字符进入 DDS。
    topic = topics[action]
    return topic, speaker.check(topic, value)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        speaker = self.server.speaker
        if self.path != "/api/speaker" or speaker is None:
            self.send_error(404)
            return
        # 仅接受本页主动提交的 JSON。局域网访问另需终端显示的本次启动码。
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        code = self.headers.get("X-Speaker-Code", "")
        if (not host or origin != "http://" + host or not code.isascii()
                or not secrets.compare_digest(code, self.server.speaker_code)):
            self.send_error(403)
            return
        if not self.server.speaker_code and host.split(":")[0] not in ("127.0.0.1", "localhost"):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048 or self.headers.get_content_type() != "application/json":
                raise ValueError
            self.connection.settimeout(5)
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            output = self.server.output
            if (output and isinstance(payload, dict) and set(payload) == {"action", "value"}
                    and payload["action"] == "output"):
                output.select(payload["value"])
                self.send_response(204)
                self.end_headers()
                return
            topic, value = speaker_request(speaker, payload)
        except (ValueError, RecursionError, OSError):
            self.send_error(400)
            return
        volume = topic == speaker.VOLUME
        if self.server.program == "main" and not volume:
            self.send_error(403)
            return
        lock = self.server.volume_lock if volume else self.server.speaker_lock
        if not lock.acquire(blocking=False):
            self.send_error(429)
            return
        try:
            if output:
                target = self.headers.get("X-Speaker-Output", output.output)
                if volume:
                    output.volume(value, target)
                elif output.enqueue(topic, value, target) is None:
                    self.send_error(429)
                    return
            elif volume:
                # 拖动时复用同一发布器，避免每个音量值都重新等待 DDS 发现。
                if self.server.volume_publisher is None:
                    self.server.volume_publisher = speaker.create_publisher(topic)
                speaker.send(topic, value, self.server.volume_publisher)
            else:
                speaker.send(topic, value)
        except ValueError:
            self.send_error(400)
            return
        except Exception as error:
            print(f"音响 DDS 发送失败，{error}", flush=True)
            self.send_error(503)
            return
        finally:
            lock.release()
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ("/", "/guide"):
            content = self.server.page
            mime = "text/html"
        elif url.path == "/languages.js":
            content = self.server.languages
            mime = "text/javascript"
        elif url.path == "/api/speaker" and self.server.speaker:
            config = self.server.output.config() if self.server.output else {}
            content = json.dumps(dict(clips=list(self.server.speaker.CLIPS),
                                      limit=self.server.speaker.MAX_CHARS,
                                      interface=self.server.latest[3],
                                      needsCode=bool(self.server.speaker_code), **config)).encode()
            mime = "application/json"
        elif url.path == "/api/guide":
            inputs, status, _, interface = self.server.latest
            data = dict(interface=interface, status=status, program=self.server.program,
                        dance=self.server.dance, allow_forward=self.server.allow_forward,
                        interacting=self.server.interacting, sport=None)
            scene = inputs.scene
            data["streaming"] = bool(scene and not scene.held and time.monotonic() - scene.stamp <= 0.75 and scene.jpeg)
            if time.monotonic() - inputs.sport_stamp <= 0.5:
                data["sport"] = dict(error=inputs.error, ready=not inputs.sport_fault(
                    time.monotonic(), self.server.expected))
            content = json.dumps(data).encode()
            mime = "application/json"
        elif url.path == "/api/state":
            after = parse_qs(url.query).get("after", [""])[0]
            data = telemetry(*self.server.latest, after=after, expected=self.server.expected)
            data["interacting"] = self.server.interacting
            if self.server.output:
                data["speaker"] = dict(output=self.server.output.output, status=self.server.output.status())
            content = json.dumps(data, allow_nan=False).encode()
            mime = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass


@contextmanager
def serve(host, port, interface, initial, program="monitor", dance=False, *, speaker=None,
          allow_forward=False):
    with ThreadingHTTPServer((host, port), Handler) as server:
        server.page = HTML.read_bytes()
        if program == "vision":
            server.page = server.page.replace(b'data-view="dashboard"', b'data-view="vision"')
        if speaker is not None and program not in ("test", "main"):
            raise ValueError("仅测试和手势互动模式可使用音响")
        server.output = speaker if isinstance(speaker, SpeakerOutput) else None
        server.speaker = server.output.service if server.output else speaker
        server.speaker_lock = Lock()
        server.volume_lock = Lock()
        server.volume_publisher = None
        server.speaker_code = ""
        if speaker is not None:
            mode = b"volume" if program == "main" else b"on"
            server.page = server.page.replace(b'data-speaker="off"', b'data-speaker="' + mode + b'"', 1)
            if not ip_address(server.server_address[0]).is_loopback:
                server.speaker_code = secrets.token_urlsafe(8)
                print("局域网音响测试码", server.speaker_code, flush=True)
        server.languages = LANGUAGES.read_bytes()
        server.program = program
        server.interacting = False
        server.expected = None
        server.dance = dance
        server.allow_forward = allow_forward
        server.latest = (initial, "等待数据", "只读", interface)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f"实时监控 http://{host}:{server.server_port}/", flush=True)
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
            with server.volume_lock:
                if server.volume_publisher is not None:
                    server.volume_publisher.Close()
