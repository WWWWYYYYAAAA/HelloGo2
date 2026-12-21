"""只读网页看板。运行 python3 scripts/web.py eth0。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from hellogo2.app import start


if __name__ == "__main__":
    start(monitor=True, web=True)
