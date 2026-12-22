"""本机 DDS 集成测试。只用 lo 和独立域 87，无需 Go2。"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Event

import cv2
import numpy as np
from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelPublisher, ChannelSubscriber
from unitree_sdk2py.go2.video.video_client import VideoClient
from unitree_sdk2py.idl.default import (
    geometry_msgs_msg_dds__PointStamped_, unitree_go_msg_dds__SportModeState_)
from unitree_sdk2py.idl.unitree_api.msg.dds_ import Request_, Response_, ResponseHeader_, ResponseStatus_
from unitree_sdk2py.idl.unitree_go.msg.dds_ import WirelessController_
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import speaker
from hellogo2.app import voice_prompts
from hellogo2.audio import SpeakerOutput
from hellogo2.robot import Sensors, SportSession, connect_sport
from hellogo2.vision import decode


def test_loopback(stack):
    ChannelFactoryInitialize(87, "lo")
    sensors = Sensors()
    sensors.subscribe(stack)

    def publisher(topic, kind):
        pub = ChannelPublisher(topic, kind)
        pub.Init()
        stack.callback(pub.Close)
        return pub

    requests = []
    slow_handoff = False
    hold_dance = False
    dancing = Event()
    delayed_response = None
    stop_priorities = []
    response = publisher("rt/api/sport/response", Response_)
    image_response = publisher("rt/api/videohub/response", Response_)
    image = cv2.imencode(".jpg", np.zeros((24, 32, 3), np.uint8))[1].tolist()

    def handle(request):
        nonlocal delayed_response
        identity = request.header.identity
        requests.append((identity.api_id, request.parameter))
        # 模拟动作执行完才回复，以及交还手柄晚于原有 250 ms 超时。
        if identity.api_id == 1016 or (identity.api_id == 1027 and
                                       json.loads(request.parameter)["data"] and slow_handoff):
            time.sleep(0.40)
        header = ResponseHeader_(identity, ResponseStatus_(0))
        if hold_dance and identity.api_id == 1023:
            # 舞蹈请求占用普通队列。只有优先级停车才提前返回舞蹈回执。
            delayed_response = Response_(header, "", [])
            dancing.set()
            return
        if identity.api_id == 1003:
            stop_priorities.append(request.header.policy.priority)
            if delayed_response is not None and request.header.policy.priority == 1:
                response.Write(delayed_response)
                delayed_response = None
        if not request.header.policy.noreply:
            if identity.api_id == 1001:
                image_response.Write(Response_(header, "", image))
            else:
                response.Write(Response_(header, "", []))

    for service in ("sport", "videohub"):
        sub = ChannelSubscriber(f"rt/api/{service}/request", Request_)
        sub.Init(handle, 10)
        stack.callback(sub.Close)

    distance = geometry_msgs_msg_dds__PointStamped_()
    distance.point.x = 2.0
    state = unitree_go_msg_dds__SportModeState_()
    pad = WirelessController_(0.0, 0.0, 0.0, 0.0, 2)
    pubs = [(publisher(topic, type(msg)), msg) for topic, msg in [
        ("rt/utlidar/range_info", distance), ("rt/sportmodestate", state),
        ("rt/wirelesscontroller", pad)]]
    for pub, msg in pubs:
        assert pub.Write(msg, 1)
    time.sleep(0.08)
    inputs = sensors.snapshot(None)
    assert not inputs.fault(time.monotonic(), False), inputs
    assert inputs.pad.keys == 2 and inputs.distance == 2
    session = SportSession(connect_sport())
    try:
        session.acquire()
        session.move((0.1, 0.0, 0.0))
    finally:
        session.release()
    assert [r[0] for r in requests] == [1027, 1003, 1008, 1003, 1027], requests
    assert json.loads(requests[0][1]) == {"data": False}
    assert json.loads(requests[-1][1]) == {"data": True}
    requests.clear()
    try:
        session.acquire()
        session.request_pose()
        for _ in range(5):
            session.look_up()
        session.level()
        assert session.active and session.pose_started is None
        assert [r[0] for r in requests] == [1027, 1003, 1008, 1028] + [1002, 1007] * 5 + [1007, 1003]
        assert json.loads(requests[2][1]) == {"x": 0., "y": 0., "z": 0.}
        assert json.loads(requests[3][1]) == {"data": True}
        assert all(json.loads(r[1])["y"] == -0.78 for r in requests[5:-2:2])
        assert json.loads(requests[-2][1])["y"] == 0.0
    finally:
        session.release()
    requests.clear()
    slow_handoff = True
    worker = stack.enter_context(ThreadPoolExecutor(max_workers=1))
    clips = []
    receiver = ChannelSubscriber(speaker.PLAY, String_)
    receiver.Init(lambda msg: clips.append(msg.data), 10)
    stack.callback(receiver.Close)
    play_output = SpeakerOutput(speaker, "external")
    stack.callback(play_output.close)
    play = voice_prompts(play_output, stack, clips=True)
    session = SportSession(session.sport, action_client=connect_sport(timeout=10.0),
                           worker=worker, audio=play)
    try:
        session.acquire()
        session.action("Hello")
        assert session.action_pending()
        assert session.pending.result(timeout=2) == 0
        assert not session.action_pending()
    finally:
        session.release()
    assert [r[0] for r in requests] == [1027, 1003, 1016, 1003, 1027], requests
    assert clips == ["Hello"], clips
    # 仅发往上面的回环模拟服务，核对各手势对应的真实 SDK2 方法和编号。
    requests.clear()
    for name in ("Stretch", "Love", "Scrape", "FrontJump", "Sit", "RiseSit", "FrontPounce", "Dance1", "Dance2"):
        session.action(name)
        assert session.pending.result(timeout=2) == 0
        assert not session.action_pending()
    assert [r[0] for r in requests] == [1017, 1036, 1029, 1031, 1009, 1010, 1032, 1022, 1023], requests
    until = time.monotonic() + 2
    while len(clips) < 4 and time.monotonic() < until:
        time.sleep(.02)
    assert clips == ["Hello", "Heart", "Dance1", "Dance2"], clips
    play_output.stop_playback()
    until = time.monotonic() + 2
    while len(clips) < 5 and time.monotonic() < until:
        time.sleep(.02)
    assert clips[-1] == speaker.STOP_DANCE, clips
    assert play_output.enqueue(speaker.PLAY, "Heart").result(1)
    play_output.stop_playback()
    until = time.monotonic() + 2
    while len(clips) < 7 and time.monotonic() < until:
        time.sleep(.02)
    assert clips[-2:] == ["Heart", speaker.STOP_CLIP], clips
    requests.clear()
    hold_dance = True
    session.audio = None
    session.action("Dance2")
    assert dancing.wait(2) and session.action_pending()
    assert session.interrupt_action() == 0
    assert session.pending.result(timeout=2) == 0
    assert not session.action_pending()
    assert [r[0] for r in requests] == [1023, 1003], requests
    assert stop_priorities[-1] == 1
    camera = VideoClient()
    camera.Init()
    code, data = camera.GetImageSample()
    assert code == 0 and decode(data).shape == (24, 32, 3)
    print("DDS、SportClient、VideoClient 回环测试通过")


if __name__ == "__main__":
    with ExitStack() as resources:
        test_loopback(resources)
