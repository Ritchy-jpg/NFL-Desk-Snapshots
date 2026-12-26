"""One autonomous public-input cycle or a complete offline audit."""

import argparse
from copy import deepcopy
from pathlib import Path

from operations.settlement import restrict

from astra.pipeline import GP, fresh_book

from .engine import KINDS, account, cycle, metrics
from .inference import HERE, frozen
from .sources import collect, now, stamp
from .store import append, encode, restore, verify


def render(root, s, d, rows, rejected):
    keys = (
        "key",
        "gid",
        "player",
        "market",
        "line",
        "p",
        "positive",
        "our_fair",
        "ev",
        "price",
        "market_p",
        "reason",
        "action",
        "source",
        "start",
        "at",
    )

    def compact(row):
        return {k: row[k] for k in keys}

    books = [
        {
            k: q.get(k)
            for k in (
                "question",
                "outcome",
                "observed_at_utc",
                "book_at_utc",
                "ask",
                "ask_shares",
                "fee_rate",
                "net_at_10_pusd",
                "shares_at_10_pusd",
            )
        }
        for q in d["books"]
    ]
    history = [
        dict(compact(r), close=s["closes"].get(key), outcome=s["settled"].get(key))
        for key, r in sorted(
            s["primary"].items(), key=lambda i: i[1]["at"], reverse=True
        )
    ]
    payload = dict(
        at=s["last"],
        model=s["model"],
        head=s["head"],
        sequence=s["sequence"],
        balance=account(s),
        metrics=metrics(s),
        markets=[metrics(s, k) for k in KINDS],
        alerts=d["alerts"],
        history=history,
        timeline=s.get("timeline", []),
        rows=[compact(r) for r in rows],
        books=books,
        raw_books=d["raw_books"],
        sources=d["sources"],
        context=d["context"],
        rejected=rejected,
        coverage=len({r["gid"] for r in rows}),
        fresh=len({r["gid"] for r in rows if r["reason"] != "STALE"}),
        calendar=len(d["games"]),
        raw=sum(map(len, d["gp"].values())),
    )
    # Minimal interface for the companion's private notifier. Never export
    # credentials, recipient identifiers, selection text or free-form messages.
    paper = [r for r in history if r["action"] == "PAPER"]
    summary = dict(
        schema=1,
        model=s["model"],
        head=s["head"],
        sequence=s["sequence"],
        at=s["last"],
        bank=payload["balance"][0],
        reserved=payload["balance"][1],
        decisions=len(history),
        positions=len(paper),
        settled=sum(r["outcome"] is not None for r in paper),
        fresh=payload["fresh"],
        books=len(books),
        alerts=len(d["alerts"]),
        roi=payload["metrics"]["roi"],
        clv=payload["metrics"]["clv"],
    )
    (root / "live-status.json").write_bytes(encode(summary))
    site = root / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(
        (HERE / "dashboard.html")
        .read_text()
        .replace("__PAYLOAD__", encode(payload).decode().replace("<", r"\u003c"))
    )
    return payload


def run(root, poly=None, provider=Path("output")):
    model, digest = frozen()
    old = restore(root, digest)
    s = deepcopy(old)
    d = collect(root, model, poly, provider)
    cutoff = now()
    restrict(root, old, d, cutoff)
    at = now()
    d["books"] = [r for r in d["books"] if fresh_book(r, at)]
    for name in GP:
        try:
            timestamps = [stamp(r["source_observed_at"]) for r in d["gp"][name]]
            d["sources"][name].update(
                oldest=min(timestamps).isoformat(), latest=max(timestamps).isoformat()
            )
            if max(timestamps) > at:
                d["alerts"].append("GP · horodatage futur · " + name)
            if (at - min(timestamps)).total_seconds() > 300:
                d["alerts"].append(
                    "GP · export partiellement ou entièrement périmé · " + name
                )
        except (ValueError, TypeError, KeyError):
            d["alerts"].append("GP · horodatage incomplet")
    rows, rejected = cycle(s, d, model, at)
    # Do not backdate an inference that stalled across kickoff.
    completed = now()
    if any(stamp(r["start"]) <= completed for r in rows):
        raise ValueError("processing exceeded pregame deadline")
    append(root, old, s, d, rows, rejected)
    data = render(root, s, d, rows, rejected)
    print(
        s["last"],
        s["head"],
        len(rows),
        "observations",
        len(s["primary"]),
        "primary",
        data["balance"],
        "EUR paper",
        len(d["books"]),
        "eligible NFL books out of",
        d["raw_books"],
    )
    for issue in d["alerts"]:
        print("::warning::" + issue)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path(".astra/live"))
    p.add_argument("--poly", type=Path)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.verify:
        print(verify(args.root, frozen()[1]), "verified")
    else:
        run(args.root, args.poly)
