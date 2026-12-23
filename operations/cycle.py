"""One NFL cycle. Collectors have separate deadlines and never share price clocks."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from astra.pipeline import GP
from live.__main__ import run
from live.sources import csv_rows, now, stamp

MANIFEST = "gp_nfl_manifest.json"


def published_gp(folder, at):
    """Reuse a new verified GP push only if every timestamp is still usable."""
    try:
        hashes = json.loads((folder / MANIFEST).read_bytes())["files"]
        observed = []
        for name in GP:
            raw = (folder / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != hashes[name]:
                return False
            observed.extend(stamp(row["source_observed_at"]) for row in csv_rows(raw))
        return (
            bool(observed)
            and min(observed) >= (at - timedelta(seconds=300))
            and max(observed) <= at
        )
    except (OSError, ValueError, TypeError, KeyError):
        return False


def execute(args, seconds):
    start = now()
    try:
        proc = subprocess.run([sys.executable, *args], timeout=seconds, check=False)
        status = "ok" if proc.returncode == 0 else "error"
    except (OSError, subprocess.TimeoutExpired):
        status = "timeout"
    return dict(started=start.isoformat(), ended=now().isoformat(), status=status)


def pipeline(root, output=Path("output"), use_push=False):
    from .markets import export

    started = now()
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        source = Path(folder)
        for f in ("pinnacle_nfl_board.csv", "pinnacle_nfl_metadata.json"):
            if (output / f).is_file():
                shutil.copyfile(output / f, source / f)

        def feed():
            if use_push and published_gp(output, started):
                for f in (*GP, MANIFEST):
                    shutil.copyfile(output / f, source / f)
                return dict(
                    status="ok",
                    mode="push",
                    started=started.isoformat(),
                    ended=now().isoformat(),
                )
            return dict(
                execute(["-m", "operations.gp", str(source)], 65), mode="direct"
            )

        with ThreadPoolExecutor(2) as pool:
            gp = pool.submit(feed)
            poly = execute(
                ["polymarket_scanner.py", "--nfl-only", "--output-dir", str(source)], 70
            )
            gp = gp.result()
        if gp["status"] != "ok" and (source / MANIFEST).exists():
            (source / MANIFEST).rename(source / "unusable-manifest")
        quotes = source / "polymarket_quotes.csv"
        # A non-zero exit with diagnostics can contain individual valid books.
        if not (source / "diagnostics.json").exists():
            quotes = None
        inputs = dict(
            gp=gp,
            poly=poly,
            started=started.isoformat(),
            trigger=os.getenv("GITHUB_EVENT_NAME"),
            run_id=os.getenv("GITHUB_RUN_ID"),
            cron=os.getenv("CRON_PATTERN") or None,
        )
        data = run(root, quotes, source)
        inputs.update(processed=data["at"], completed=now().isoformat())
        coverage = export(root, source, inputs)
        print("NFL cycle", json.dumps(inputs, sort_keys=True))
        print(
            "::notice title=ASTRA NFL::cycle",
            data["sequence"],
            "GP",
            coverage["gp"]["fresh"],
            "Polymarket",
            coverage["poly"]["fresh"],
            "book outcomes",
        )
        if not coverage["gp"]["fresh"] or not coverage["poly"]["fresh"]:
            print("::warning::Incomplete NFL market coverage. Check market-index.json.")
        return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    pipeline(args.root, use_push=args.push)
