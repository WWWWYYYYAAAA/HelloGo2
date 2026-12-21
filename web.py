"""只读网页看板。运行 python web.py eth0。"""

from hellogo2.app import start


if __name__ == "__main__":
    start(monitor=True, web=True)
