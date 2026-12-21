"""本机 DDS 集成测试。只用 lo 和独立域 87，无需 Go2。"""

import json
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import cv2
import numpy as np
from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelPublisher, ChannelSubscriber
from unitree_sdk2py.go2.video.video_client import VideoClient
from unitree_sdk2py.idl.default import (
    geometry_msgs_msg_dds__PointStamped_, unitree_go_msg_dds__SportModeState_)
from unitree_sdk2py.idl.unitree_api.msg.dds_ import Request_, Response_, ResponseHeader_, ResponseStatus_
from unitree_sdk2py.idl.unitree_go.msg.dds_ import WirelessController_

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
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
    response = publisher("rt/api/sport/response", Response_)
    image_response = publisher("rt/api/videohub/response", Response_)
    image = cv2.imencode(".jpg", np.zeros((24, 32, 3), np.uint8))[1].tolist()

    def handle(request):
        identity = request.header.identity
        requests.append((identity.api_id, request.parameter))
        header = ResponseHeader_(identity, ResponseStatus_(0))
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
        session.look_up()
        session.level()
        assert session.active and session.pose_started is None
        assert [r[0] for r in requests] == [1027, 1003, 1028, 1007, 1007, 1003]
        assert json.loads(requests[2][1]) == {"data": True}
        assert json.loads(requests[3][1])["y"] == -0.15
        assert json.loads(requests[4][1])["y"] == 0.0
    finally:
        session.release()
    camera = VideoClient()
    camera.Init()
    code, data = camera.GetImageSample()
    assert code == 0 and decode(data).shape == (24, 32, 3)
    print("DDS、SportClient、VideoClient 回环测试通过")


if __name__ == "__main__":
    with ExitStack() as resources:
        test_loopback(resources)
