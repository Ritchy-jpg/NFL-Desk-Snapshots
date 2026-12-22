"""Reproduce the study using frozen features, or rebuild from verified raw inputs."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from threadpoolctl import threadpool_limits

from . import evaluate, features, fit, inputs, players
from .inputs import ROOT
from .summary import write_summary

CACHE = Path(__file__).with_name("frozen")
FILES = [
    "teams.parquet",
    "players.parquet",
    "player_quotes.parquet",
    "player_coverage.json",
    "games.json.gz",
    "offers.json.gz",
]


def rebuild():
    inputs.verify()
    raw = inputs.games()
    fields = "game_id gameday gametime home_score away_score spread_line home_spread_odds away_spread_odds total_line over_odds under_odds home_moneyline away_moneyline".split()
    info = [{k: g[k] for k in fields} for g in raw]
    quotes, coverage = inputs.snapshots(raw)
    (ROOT / "offers.json").write_text(
        json.dumps(dict(quotes=quotes, coverage=coverage))
    )
    (ROOT / "games.json.gz").write_bytes(
        gzip.compress(json.dumps(info).encode(), mtime=0)
    )
    (ROOT / "offers.json.gz").write_bytes(
        gzip.compress((ROOT / "offers.json").read_bytes(), mtime=0)
    )
    features.build()
    players.build()


def restore():
    ROOT.mkdir(parents=True, exist_ok=True)
    hashes = json.loads((CACHE / "hashes.json").read_text())
    for name in FILES:
        content = (CACHE / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != hashes[name]:
            raise ValueError(name)
        (ROOT / name).write_bytes(content)
    (ROOT / "offers.json").write_bytes(
        gzip.decompress((ROOT / "offers.json.gz").read_bytes())
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Use locked source downloads and full Git history",
    )
    args = parser.parse_args()
    with threadpool_limits(1):
        if args.rebuild:
            rebuild()
        else:
            restore()
        fit.build()
        evaluate.generate()
        write_summary()


if __name__ == "__main__":
    main()
