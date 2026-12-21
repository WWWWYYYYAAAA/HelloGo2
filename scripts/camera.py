"""显示 Go2 前置摄像头。运行 python3 scripts/camera.py eth0，按 Q 或 Esc 退出。"""

import argparse
import time

import cv2
import numpy as np
from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from unitree_sdk2py.go2.video.video_client import VideoClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="连接 Go2 的网卡名称")
    args = parser.parse_args()
    ChannelFactoryInitialize(0, args.interface)
    camera = VideoClient()
    camera.SetTimeout(1.0)
    camera.Init()

    try:
        while True:
            code, data = camera.GetImageSample()
            if code != 0 or not data:
                print(f"未收到画面，SDK 返回码 {code}，检查网卡或相机服务")
                time.sleep(0.2)
            else:
                image = cv2.imdecode(np.frombuffer(bytes(data), np.uint8), cv2.IMREAD_COLOR)
                if image is not None:
                    cv2.imshow("Go2 Camera", image)
                else:
                    print("图像解码失败")
            if cv2.waitKey(1) & 0xFF in (27, ord("q"), ord("Q")):
                break
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
