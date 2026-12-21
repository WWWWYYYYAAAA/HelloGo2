"""打印手柄按键。运行 python3 scripts/controller.py eth0，按 Ctrl+C 退出。"""

import argparse
import time

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber
from unitree_sdk2py.idl.unitree_go.msg.dds_ import WirelessController_

# keys 是 16 位整数，从最低位到最高位分别表示下列按键。
BUTTONS = ("R1", "L1", "START", "SELECT", "R2", "L2", "F1", "F3",
           "A", "B", "X", "Y", "↑", "→", "↓", "←")


def names(keys):
    return "+".join(name for i, name in enumerate(BUTTONS) if keys & (1 << i)) or "无"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="连接 Go2 的网卡名称")
    args = parser.parse_args()
    ChannelFactoryInitialize(0, args.interface)
    previous = None

    def on_input(msg):
        nonlocal previous
        keys = msg.keys
        if previous is None:
            print(f"已连接，当前按键 {names(keys)}", flush=True)
        elif keys != previous:
            print(f"按下 {names(keys & ~previous)} | 松开 {names(previous & ~keys)}"
                  f" | 当前 {names(keys)} (0x{keys:04X})", flush=True)
        previous = keys

    print("等待手柄数据。脚本只读，原厂动作键仍然有效！")
    subscriber = ChannelSubscriber("rt/wirelesscontroller", WirelessController_)
    subscriber.Init(on_input, 10)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        subscriber.Close()


if __name__ == "__main__":
    main()
