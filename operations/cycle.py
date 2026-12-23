"""One NFL cycle. The private GP publisher is the sole GP collector."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from astra.pipeline import GP
from live.__main__ import run
from live.inference import frozen
from live.sources import csv_rows, now, stamp
from live.store import restore

from .markets import export

MANIFEST = "gp_nfl_manifest.json"


def published_gp(folder, at):
    """Report source clocks, never a checkout time or a manifest generation time."""
    try:
        meta = json.loads((folder / MANIFEST).read_bytes())
        observed = []
        for name in GP:
            raw = (folder / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != meta["files"][name]:
                raise ValueError("GP digest")
            observed.extend(stamp(row["source_observed_at"]) for row in csv_rows(raw))
        if not observed or max(observed) > at:
            raise ValueError("GP timestamp")
        result = dict(
            status="ok",
            oldest=min(observed).isoformat(),
            latest=max(observed).isoformat(),
            generated=meta.get("generated_at"),
        )
        coverage = folder / "nfl_gp_coverage.json"
        if meta.get("coverage_sha256") and coverage.is_file():
            raw = coverage.read_bytes()
            if hashlib.sha256(raw).hexdigest() == meta["coverage_sha256"]:
                c = json.loads(raw)
                result["complete"] = (
                    c.get("complete") is True
                    and bool(c.get("expected_events"))
                    and c.get("expected_events") == c.get("successful_events")
                    and c.get("props", 0) + c.get("main_contracts", 0) == len(observed)
                )
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return dict(status="invalid")


def scan(folder):
    started = now()
    args = [
        sys.executable,
        "polymarket_scanner.py",
        "--nfl-only",
        "--output-dir",
        str(folder),
    ]
    try:
        proc = subprocess.run(args, timeout=70, check=False)
        status = "ok" if proc.returncode == 0 else "error"
    except (OSError, subprocess.TimeoutExpired):
        status = "timeout"
    return dict(started=started.isoformat(), ended=now().isoformat(), status=status)


def due(root, event, at):
    # A fallback must never displace the processing of a new GP snapshot.
    if event != "schedule":
        return True
    s = restore(root, frozen()[1])
    return not s["last"] or not 0 <= (at - stamp(s["last"])).total_seconds() < 1200


def pipeline(root, output=Path("output")):
    started = now()
    root.mkdir(exist_ok=True, parents=True)
    gp = published_gp(output, started)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        source = Path(folder)
        poly = scan(source)
        quotes = (
            source / "polymarket_quotes.csv"
            if (source / "diagnostics.json").is_file()
            else None
        )
        inputs = dict(
            gp=gp,
            poly=poly,
            started=started.isoformat(),
            trigger=os.getenv("GITHUB_EVENT_NAME"),
            run_id=os.getenv("GITHUB_RUN_ID"),
            snapshot=os.getenv("GITHUB_SHA"),
            cron=os.getenv("CRON_PATTERN") or None,
        )
        # GP is verified again during archival. Stale rows keep their original clock.
        data = run(root, quotes, output)
        inputs.update(processed=data["at"], completed=now().isoformat())
        coverage = export(root, source, inputs)
        print("NFL cycle", json.dumps(inputs, sort_keys=True))
        if not coverage["gp"]["fresh"] or not coverage["poly"]["fresh"]:
            print("::warning::Incomplete NFL market coverage. Check market-index.json.")
        return data


if __name__ == "__main__":
    root = Path(".astra/live")
    if due(root, os.getenv("GITHUB_EVENT_NAME"), now()):
        pipeline(root)
    else:
        print("A recent LIVE cycle already covered this fallback slot.")
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("duplicate=true", file=out)
