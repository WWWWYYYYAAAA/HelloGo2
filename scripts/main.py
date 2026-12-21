import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT)]
from tools import speaker
from hellogo2.app import start


if __name__ == "__main__":
    start(speaker=speaker)
