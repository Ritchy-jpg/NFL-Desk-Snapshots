"""Verify every public page of the new index before publishing any quote."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from early.journal import restore_early
from live.engine import account
from live.inference import frozen
from live.sources import stamp
from live.store import encode, restore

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


def wallet(book):
    # The scoring ledger includes PASS. live-status and both wallets count PAPER only.
    settled = book["settled"]
    paper = {k: r for k, r in book["primary"].items() if r["action"] == "PAPER"}
    for key, result in settled.items():
        if key not in book["primary"] or (key not in paper and result["profit"] != 0):
            raise ValueError("unmatched settlement or non-paper profit")
    bank, reserved = account(book)
    for row in paper.values():
        at = stamp(row["at"])
        if not (
            0 <= (at - stamp(row["source"])).total_seconds() <= 300
            and at < stamp(row["start"])
        ):
            raise ValueError("unverified entry time")
    if not 0 <= reserved <= bank:
        raise ValueError("invalid exposure")
    return dict(
        bank=bank,
        reserved=reserved,
        positions=len(paper),
        settled=len(paper.keys() & settled.keys()),
    )


def finalize(root, sequence=None):
    index = check(root, sequence)
    digest = frozen()[1]
    state = restore(root, digest)
    live = json.loads((root / "live-status.json").read_bytes())
    confirmed = wallet(state)
    if live["head"] != index["head"] or any(live[k] != v for k, v in confirmed.items()):
        raise ValueError("confirmed wallet mismatch")
    early = (
        restore_early(root, digest) if (root / "early-state.json").is_file() else None
    )
    separate = None
    if early and early["live"] == index["head"]:
        separate = wallet(early)
        if sequence and early["sequence"] != sequence:
            raise ValueError("missing EARLY observations")
    elif sequence:
        raise ValueError("missing EARLY journal")
    index["paper"] = dict(confirmed=confirmed, early=separate)
    if index.get("gap_seconds", 0) and index["gap_seconds"] > 2700:
        print("::warning::More than 45 minutes between LIVE decisions.")
    (root / "market-index.json").write_bytes(encode(index))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    parser.add_argument("--sequence", type=int)
    args = parser.parse_args()
    finalize(args.root, args.sequence)
