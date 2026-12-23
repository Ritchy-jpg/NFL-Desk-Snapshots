"""Verify every public page of the new index before publishing any quote."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from live.inference import frozen
from live.sources import stamp
from live.store import restore

from .markets import LIMITS, status


def check(root, sequence=None):
    state = restore(root, frozen()[1])
    index = json.loads((root / "market-index.json").read_bytes())
    if (
        index["head"] != state["head"]
        or index["sequence"] != state["sequence"]
        or index["as_of"] != state["last"]
        or index["limits"] != LIMITS
        or (sequence is not None and sequence != state["sequence"])
    ):
        raise ValueError("inconsistent read-only index")
    for source in LIMITS:
        meta = index["source"][source]
        counts = Counter()
        for event, game in meta["matches"].items():
            total = 0
            for page in game["pages"]:
                if not re.fullmatch(r"markets/[a-z0-9-]+\.json", page["path"]):
                    raise ValueError("unexpected page")
                data = (root / page["path"]).read_bytes()
                if hashlib.sha256(data).hexdigest() != page["sha256"]:
                    raise ValueError("page digest")
                body = json.loads(data)
                if body["head"] != state["head"]:
                    raise ValueError("mixed pages")
                for r in body["rows"]:
                    if r["match_id"] != event or r["source"] != source:
                        raise ValueError("foreign row")
                    if r["status_at_capture"] == "OPEN":
                        if (
                            status(r, stamp(index["as_of"])) != "OPEN"
                            or not r["decimal"]
                            or r["decimal"] <= 1
                        ):
                            raise ValueError("price")
                        if source == "poly" and any(
                            r[k] is None
                            for k in (
                                "book_at",
                                "bid",
                                "ask",
                                "bid_shares",
                                "ask_shares",
                                "fee_rate",
                            )
                        ):
                            raise ValueError("book")
                    total += 1
                    counts[r["status_at_capture"]] += 1
            if total != game["rows"]:
                raise ValueError("row count")
        if counts != meta["counts"] or counts["OPEN"] != meta["fresh"]:
            raise ValueError("coverage")
        print(
            f"::notice title=Verified NFL::{state['sequence']} {source} {meta['coverage']} fresh={meta['fresh']} rows={sum(counts.values())}"
        )
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    parser.add_argument("--sequence", type=int)
    args = parser.parse_args()
    check(args.root, args.sequence)
