"""Optional post-processing only. Never write into the quantitative journal."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from .brief import build, schedule
from .catalog import CLUBS, DIRECTORY
from .collect import gather, now
from .news import merge, utc


def encode(doc):
    return json.dumps(
        doc, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def load_journal(root):
    # Consume only the committed read interface.
    from live.store import content, restore

    model = (Path(__file__).parents[1] / "live" / "v2.sha256").read_text().strip()
    s = restore(root, model)
    event = content(root, "events", s["head"])
    if event["at"] != s["last"]:
        raise ValueError("inconsistent clock")
    contexts = content(root, "context", event["context"])
    return s, event, contexts


def enrich(root, online=False, collector=gather, clock=now):
    s, e, ctx = load_journal(root)
    html = root / "site/index.html"
    base = html.read_text()
    if s["head"] not in base:
        raise ValueError("dashboard and journal differ")
    cache_path = root / "intel-cache.json"
    cache = json.loads(cache_path.read_bytes()) if cache_path.exists() else {}
    teams = list(schedule(s, clock()))
    new, checks = (
        collector(teams, cache) if online and teams else ([], cache.get("checks", {}))
    )
    at = clock()
    if at < utc(e["at"]):
        raise ValueError("intel clock rollback")
    records = merge(cache.get("records", []), new, at)
    updated, report, brief = build(s, e, ctx, cache, records, checks, at)
    data = encode(report)
    archived = root / "history" / "intel" / (hashlib.sha256(data).hexdigest() + ".gz")
    archived.parent.mkdir(parents=True, exist_ok=True)
    if not archived.exists():
        save(archived, gzip.compress(data, mtime=0))
    if gzip.decompress(archived.read_bytes()) != data:
        raise ValueError("intel archive")
    js = (
        encode(dict(**report, clubs=CLUBS, directory=DIRECTORY))
        .decode()
        .replace("<", r"\u003c")
    )
    start = "/*INTEL:START*/"
    end = "/*INTEL:END*/"
    before, marker, tail = base.partition(start)
    _, finish, after = tail.partition(end)
    if not marker or not finish:
        raise ValueError("missing integration point")
    updated_page = (before + start + js + end + after).encode()
    save(cache_path, encode(updated))
    save(root / "intel-brief.json", encode(brief))
    save(html, updated_page)
    print(
        "INTEL",
        len(report["games"]),
        "games",
        len(records),
        "dated entries",
        sum(x["status"] == "ok" for x in checks.values()),
        "readable sources out of",
        len(checks),
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    enrich(args.root, args.online)
