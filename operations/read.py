"""Read-only NFL snapshot lookup, without a trading or credential interface."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from live.sources import now

from .markets import BASE, LIMITS, lookup


def read_public(path):
    with urlopen(BASE + path, timeout=15) as response:
        data = response.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("unexpected page size")
    return data


def query(read, source=None, event=None, market="*", clock=now):
    index = json.loads(read("market-index.json"))
    if (
        index.get("league") != "NFL"
        or index.get("schema") != 1
        or index["limits"] != LIMITS
    ):
        raise ValueError("unknown index")
    result = {k: index[k] for k in ("as_of", "head", "sequence")}
    result["coverage"] = {k: value["coverage"] for k, value in index["source"].items()}
    if not event:
        result["matches"] = {
            k: {event_id: game["match"] for event_id, game in v["matches"].items()}
            for k, v in index["source"].items()
            if not source or source == k
        }
    else:
        if source not in LIMITS:
            raise ValueError("choose a source")
        # Use the time at the end of the download for freshness classification.
        data = {
            page["path"]: read(page["path"])
            for page in index["source"][source]["matches"]
            .get(event, {})
            .get("pages", [])
            if safe(page["path"], source, event)
        }
        at = clock()
        result["rows"] = lookup(index, source, event, market, at, data.__getitem__)
        result["checked_at"] = at.isoformat()
    return result


def safe(path, source, event):
    import re

    if not re.fullmatch(r"[a-z0-9-]{1,90}", event) or not re.fullmatch(
        r"markets/" + source + "-" + event + r"-[0-9]+\.json", path
    ):
        raise ValueError("foreign page")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path)
    parser.add_argument("source", choices=LIMITS, nargs="?")
    parser.add_argument("event", nargs="?")
    parser.add_argument("market", nargs="?", default="*")
    args = parser.parse_args()
    reader = (
        read_public if not args.root else lambda path: (args.root / path).read_bytes()
    )
    try:
        print(
            json.dumps(
                query(reader, args.source, args.event, args.market),
                ensure_ascii=False,
                allow_nan=False,
            )
        )
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit(
            "NOT_COLLECTED · snapshot unavailable or inconsistent"
        ) from None
