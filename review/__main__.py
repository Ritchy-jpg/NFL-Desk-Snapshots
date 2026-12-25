import argparse
from pathlib import Path

from .runner import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    run(parser.parse_args().root)
