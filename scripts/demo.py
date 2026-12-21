import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from hellogo2.app import demo


if __name__ == "__main__":
    demo()
