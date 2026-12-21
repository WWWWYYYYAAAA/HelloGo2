"""只读 Web 服务。HTTP 线程只读最新快照，不调用运动接口。"""

import base64
import json
import math
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

BUTTONS = ("R1", "L1", "START", "SELECT", "R2", "L2", "F1", "F3",
           "A", "B", "X", "Y", "↑", "→", "↓", "←")
HTML = Path(__file__).with_name("dashboard.html")
LANGUAGES = HTML.with_name("languages.js")


def number(value):
    return round(value, 3) if math.isfinite(value) else None


def telemetry(inputs, status, command, interface, after=""):
    now = time.monotonic()
    pad, scene = inputs.pad, inputs.scene
    state = dict(interface=interface, status=status, command=command,
                 sport=None, pad=None, distance=None, camera=None)
    if now - inputs.sport_stamp <= 0.5:
        state["sport"] = dict(mode=inputs.mode, error=inputs.error, height=number(inputs.height),
                              velocity=[number(x) for x in inputs.velocity])
    if now - inputs.range_stamp <= 0.5:
        state["distance"] = number(inputs.distance)
    if pad and now - pad.stamp <= 0.3:
        state["pad"] = dict(axes=[number(x) for x in pad.axes],
                            keys=[name for i, name in enumerate(BUTTONS) if pad.keys & (1 << i)])
    if scene and now - scene.stamp <= 0.75 and scene.jpeg:
        camera = dict(stamp=str(scene.stamp), fps=number(scene.fps), boxes=scene.boxes,
                      inference_ms=number(scene.inference_ms),
                      near=scene.person, gesture=scene.gesture)
        if after != camera["stamp"]:
            camera["image"] = base64.b64encode(scene.jpeg).decode("ascii")
        state["camera"] = camera
    return state


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ("/", "/guide"):
            content = self.server.page
            mime = "text/html"
        elif url.path == "/languages.js":
            content = self.server.languages
            mime = "text/javascript"
        elif url.path == "/api/guide":
            inputs, status, _, interface = self.server.latest
            data = dict(interface=interface, status=status, program=self.server.program,
                        dance=self.server.dance, sport=None)
            scene = inputs.scene
            data["streaming"] = bool(scene and time.monotonic() - scene.stamp <= 0.75 and scene.jpeg)
            if time.monotonic() - inputs.sport_stamp <= 0.5:
                data["sport"] = dict(error=inputs.error)
            content = json.dumps(data).encode()
            mime = "application/json"
        elif url.path == "/api/state":
            after = parse_qs(url.query).get("after", [""])[0]
            data = telemetry(*self.server.latest, after=after)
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
def serve(host, port, interface, initial, program="monitor", dance=False):
    with ThreadingHTTPServer((host, port), Handler) as server:
        server.page = HTML.read_bytes()
        if program == "vision":
            server.page = server.page.replace(b'data-view="dashboard"', b'data-view="vision"')
        server.languages = LANGUAGES.read_bytes()
        server.program = program
        server.dance = dance
        server.latest = (initial, "等待数据", "只读", interface)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f"只读看板 http://{host}:{server.server_port}", flush=True)
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
