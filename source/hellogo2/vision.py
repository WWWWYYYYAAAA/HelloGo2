"""从 Go2 前置相机检测人体与手势。推理在独立线程中进行。"""

import math
import os
import platform
import time
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event, Thread

from .backends import LegacyHands, TorchYolo


@dataclass(frozen=True)
class Scene:
    stamp: float
    person: bool = False
    gesture: str = ""
    boxes: tuple = ()  # x, y, width, height 均为画面占比，最后一列是置信度
    jpeg: bytes = field(default=b"", repr=False)
    fps: float = 0.0
    inference_ms: float = 0.0
    has_yolo: bool = True
    has_gestures: bool = True
    held: bool = False
    hand_landmarks: tuple = ()  # 每只手 21 个点，坐标相对于完整相机画面
    person_gestures: tuple = ()  # 与 boxes 一一对应。gesture 仅表示可供控制器使用的唯一手势。

    # 网页按推理结果发布时刻判断更新情况。控制逻辑始终使用取帧前的 stamp。
    published_at: float = 0.0
    backend: str = "opencv"
    device: str = "cpu"

    def visible_on_web(self, now):
        return bool(self.jpeg) and (self.held or 0 <= now - (self.published_at or self.stamp) <= .75)

    @property
    def interaction_target(self):
        # 近处有人时可抬头，只有手时也可直接互动。不要虚构行人框。
        return self.person or bool(self.hand_landmarks or self.gesture)

    @property
    def gesture_conflict(self):
        return ((not self.boxes and len(self.hand_landmarks) > 2)
                or sum(bool(name) for name in self.person_gestures) > 1)

    @property
    def gesture_box(self):
        if self.gesture and self.gesture in self.person_gestures:
            return self.boxes[self.person_gestures.index(self.gesture)]
        return None


def classify(hands, labels):
    if len(hands) != len(labels):
        return ""
    if len(hands) == 2:
        pointing = labels == ["Pointing_Up", "Pointing_Up"]
        if any(len(hand) != 21 for hand in hands):
            return "double_index" if pointing else ""
        # 双手比心：拇指相接，两食指尖在拇指上方相接，手腕分开。
        left, right = hands

        def gap(i):
            return math.hypot(left[i].x - right[i].x, left[i].y - right[i].y)

        size = sum(math.hypot(h[0].x - h[9].x, h[0].y - h[9].y) for h in hands) / 2
        if (gap(0) > size > 0 and max(gap(4), gap(8)) < 0.65 * size
                and all(h[4].y - h[8].y > 0.4 * size for h in hands)):
            return "heart"
        if pointing:
            return "double_index"
        if labels[0] == labels[1] and size > 0:
            if labels[0] == "Closed_Fist":
                return "two_fists"
            # 双掌和双拇指要求双手分开，避免把一只手的重复检测当成指令。
            if gap(0) > 1.5 * size:
                return {"Open_Palm": "two_palms", "Thumb_Up": "thumbs_up",
                        "Thumb_Down": "thumbs_down"}.get(labels[0], "")
        return ""  # 两手表达不同指令时不猜测
    if len(hands) == 1:
        return {"Open_Palm": "palm", "Victory": "victory",
                "Closed_Fist": "fist"}.get(labels[0], "")
    return ""


class Detector:
    backend = "opencv"
    device = "cpu"

    def __init__(self, directory: Path, stack: ExitStack, *, yolo_only=False,
                 backend="torch", device="auto"):
        import cv2

        # 8 核 Orin NX 上实测 6 线程更快。为相机、手部识别和 DDS 留出 CPU 余量。
        threads = 2
        if platform.machine().lower() in ("arm64", "aarch64"):
            threads = max(2, min(6, (os.cpu_count() or 1) - 2))
        cv2.setNumThreads(threads)
        self.backend = backend
        if backend == "torch":
            self.net = TorchYolo(directory / "yolov8n.pt", device)
            self.device = self.net.device
            # Ultralytics 导入时可能修改 OpenCV 的线程数。
            cv2.setNumThreads(threads)
        elif backend == "opencv" and device in ("cpu", "auto"):
            self.net = cv2.dnn.readNetFromONNX(str(directory / "yolov8n.onnx"))
        else:
            raise ValueError(f"不支持的推理配置 {backend} / {device}")
        self.hands = None
        self.last_near = -math.inf
        if yolo_only:
            return
        if backend == "torch":
            self.hands = LegacyHands(stack)
            return

        from .compat import load_mediapipe

        mp = self.mp = load_mediapipe()
        vision = mp.tasks.vision
        options = vision.GestureRecognizerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(directory / "gesture_recognizer.task")),
            num_hands=3)  # 第三只手用于发现无人体框时的多人冲突，不参与配对。
        self.hands = stack.enter_context(vision.GestureRecognizer.create_from_options(options))

    def people(self, frame):
        """YOLOv8n 的 COCO 第 0 类是人。等比例缩放，补边后还原坐标。"""
        import cv2
        import numpy as np

        height, width = frame.shape[:2]
        scale = 640 / max(height, width)
        w, h = round(width * scale), round(height * scale)
        left, top = (640 - w) // 2, (640 - h) // 2
        square = np.full((640, 640, 3), 114, dtype=np.uint8)
        square[top:top+h, left:left+w] = cv2.resize(frame, (w, h))
        blob = cv2.dnn.blobFromImage(square, 1 / 255.0, swapRB=True)
        if self.backend == "torch":
            rows = self.net.forward(blob)[0].T
        else:
            self.net.setInput(blob)
            rows = self.net.forward()[0].T
        candidates = rows[(rows[:, 4] >= 0.5) & (np.argmax(rows[:, 4:], axis=1) == 0)]
        boxes, scores = [], []
        for cx, cy, bw, bh, score in candidates[:, :5]:
            x1 = max(0, int((cx - bw / 2 - left) / scale))
            y1 = max(0, int((cy - bh / 2 - top) / scale))
            x2 = min(width, int((cx + bw / 2 - left) / scale))
            y2 = min(height, int((cy + bh / 2 - top) / scale))
            if x2 > x1 and y2 > y1:
                boxes.append([x1, y1, x2 - x1, y2 - y1])
                scores.append(float(score))
        keep = cv2.dnn.NMSBoxes(boxes, scores, 0.49, 0.45)
        return [(*boxes[i], scores[i]) for i in np.asarray(keep).flatten()]

    def detect(self, frame, stamp):
        height, width = frame.shape[:2]
        started = time.perf_counter()
        people = self.people(frame)
        inference_ms = (time.perf_counter() - started) * 1000
        boxes = tuple((x / width, y / height, w / width, h / height, score)
                      for x, y, w, h, score in people)
        # 抬头会改变取景，已靠近的人无需在每一帧都越过初始门槛。
        near = {i for i, b in enumerate(boxes) if b[2] > .30 and b[3] > .50}
        if not near and len(people) == 1 and 0 <= stamp - self.last_near < 3:
            if boxes[0][2] > 0.20 and boxes[0][3] > 0.40:
                near = {0}
        if near:
            self.last_near = stamp
        scene = Scene(stamp, bool(near), boxes=boxes, inference_ms=inference_ms,
                      backend=self.backend, device=self.device,
                      has_gestures=self.hands is not None)
        if self.hands is None:
            return scene
        # 每个框独立识别至多两只手，不把不同人的手拼成双手指令。
        gestures, landmarks = [], []
        for box in people:
            name, hands = self._recognize(frame, box, track=len(people) == 1)
            gestures.append(name)
            landmarks.extend(hands)
        participants = [i for i, name in enumerate(gestures) if name]
        gesture = ""
        if len(participants) == 1:
            gesture = gestures[participants[0]]
        if not landmarks or (len(people) == 1 and not gesture):
            # YOLO 漏检、只有手入镜或手在人体框外时，改用整帧坐标。
            # 单框裁切截断手指时也尝试整帧，但不能把双手降级成单手指令。
            name, full_hands = self._recognize(frame, (0, 0, width, height, None))
            if len(full_hands) > len(landmarks) or (name and len(full_hands) == len(landmarks)):
                gesture, landmarks = name, full_hands
            if len(people) > 1 and len(landmarks) > 1:
                gesture = ""
        return replace(scene, gesture=gesture, person_gestures=tuple(gestures),
                       hand_landmarks=tuple(landmarks))

    def _recognize(self, frame, box, *, track=False):
        import cv2

        height, width = frame.shape[:2]
        x, y, w, h, _ = box
        rgb = cv2.cvtColor(frame[y:y+h, x:x+w], cv2.COLOR_BGR2RGB)
        if self.backend == "torch":
            points, labels = self.hands.recognize(rgb, box[:4] if track else None)
        else:
            image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
            result = self.hands.recognize(image)
            points = result.hand_landmarks
            labels = [g[0].category_name if g and g[0].score >= 0.65 else "" for g in result.gestures]
        # MediaPipe 看到的是行人框裁出的图。叠加到网页前还原偏移和缩放，
        # 手势判定仍使用模型输出的原始坐标。
        landmarks = tuple(
            tuple(((x + pt.x * w) / width, (y + pt.y * h) / height) for pt in hand)
            for hand in points
            if len(hand) == 21 and all(math.isfinite(pt.x) and math.isfinite(pt.y) for pt in hand)
        )
        # 一只手的数据损坏时，不能把双手指令误判为单手指令。
        gesture = classify(points, labels) if len(landmarks) == len(points) else ""
        return gesture, landmarks


def decode(data):
    import cv2
    import numpy as np

    raw = bytes(data)
    if not raw or (raw.startswith(b"\xff\xd8") and b"\xff\xd9" not in raw):
        raise ValueError("相机图像不完整")
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("相机图像解码失败")
    return frame


class Camera:
    def __init__(self, directory, web=False, *, yolo_only=False, preview=False, backend="torch", device="auto"):
        self.backend = backend
        self.device = device
        self.preview = preview
        self.yolo_only = yolo_only
        self.web = web
        self.directory = directory
        self._display = None
        self.error = None
        self.warning = ""
        self.stop = Event()
        self.thread = Thread(target=self._run, daemon=True)

    @property
    def display_scene(self):
        """仅供网页显示，可能是损坏帧之前的最后一张有效图像。"""
        return self._display

    @property
    def scene(self):
        """控制器只接收当前有效帧。"""
        current = self._display
        return None if current and current.held else current

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join(timeout=3)

    def _detector(self, stack):
        if self.preview and self.backend == "torch" and not (self.directory / "yolov8n.pt").is_file():
            # --basic 安装的驾驶、监测脚本仍可显示相机。手势控制和 web_test 启动前已核对权重。
            print("未安装模型，只预览相机", flush=True)
            return None
        if not self.preview or self.backend == "torch":
            # 显式选择 torch 时不允许静默退回其他后端。
            return Detector(self.directory, stack, yolo_only=self.yolo_only,
                            backend=self.backend, device=self.device)
        # 只有设备测试页可降级为纯画面。控制程序仍要求完整的视觉输入。
        for yolo_only in (False, True):
            try:
                return Detector(self.directory, stack, yolo_only=yolo_only, backend=self.backend, device=self.device)
            except Exception as error:
                print(f"视觉模型加载失败，{'仅显示视频' if yolo_only else '尝试只运行 YOLO'}。{error}",
                      flush=True)
        return None

    def _run(self):
        try:
            from unitree_sdk2py.go2.video.video_client import VideoClient

            with ExitStack() as stack:
                detector = self._detector(stack)
                if detector:
                    print(f"YOLOv8n {detector.backend} / {detector.device}", flush=True)
                video = VideoClient()
                video.SetTimeout(1.0)
                video.Init()
                import cv2

                previous = None
                bad_frames = 0
                while not self.stop.is_set():
                    # 在请求前计时，避免把耗时过长的推理结果当成新画面。
                    stamp = time.monotonic()
                    code, data = video.GetImageSample()
                    if code or not data:
                        self._display = None
                        self.warning = f"相机暂不可用 ({code})，正在重试"
                        self.stop.wait(0.5)
                        continue
                    try:
                        raw = bytes(data)
                        frame = decode(raw)
                    except (ValueError, cv2.error):
                        # 保留原时间戳和 JPEG，仅用于网页。连续坏帧不重复复制。
                        if self._display and not self._display.held:
                            self._display = replace(self._display, held=True)
                        self.warning = "相机坏帧，正在重试"
                        previous = None
                        bad_frames += 1
                        if bad_frames == 1 or bad_frames % 30 == 0:
                            print(f"已跳过连续 {bad_frames} 帧损坏的图像，继续取帧", flush=True)
                        self.stop.wait(0.05)
                        continue
                    bad_frames = 0
                    try:
                        scene = (detector.detect(frame, stamp) if detector is not None
                                 else Scene(stamp, has_yolo=False, has_gestures=False))
                    except FloatingPointError as exc:
                        # 失效的检测结果不能作为「无人」或仅手部画面触发控制。
                        if self.warning != str(exc):
                            print(exc, flush=True)
                        self.warning = str(exc)
                        self._display = None
                        self.stop.wait(.1)
                        continue
                    if self.web:
                        # 已经成功解码的相机 JPEG 可直接用于网页，不必再次压缩 1080p 图像。
                        if raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
                            jpeg = raw
                        else:
                            ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                            if not ok:
                                raise RuntimeError("网页视频编码失败")
                            jpeg = encoded.tobytes()
                        fps = 1 / (stamp - previous) if previous is not None else 0
                        scene = replace(scene, jpeg=jpeg, fps=fps, published_at=time.monotonic())
                        previous = stamp
                    self.warning = ""
                    self._display = scene
                    self.stop.wait(0.03)
        except Exception as exc:
            self._display = None
            self.error = exc
