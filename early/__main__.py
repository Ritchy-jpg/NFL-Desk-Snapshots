"""Append an independent early cycle and render the public and Telegram companions."""

import argparse
from pathlib import Path

from operations.settlement import early_loader

from live.engine import account
from live.inference import frozen
from live.store import content, encode

from .engine import summarize
from .journal import restore_early, update, verify

FIELDS = (
    "gid",
    "market",
    "line",
    "positive",
    "player",
    "price",
    "p",
    "source",
    "at",
    "start",
    "risks",
    "proof",
)


def select(row, fields):
    return {k: row[k] for k in fields}


def reports(s, live, at):
    meta = dict(schema=1, sequence=s["sequence"], head=s["live"], at=at)
    alerts = []
    for action, key in s["notices"]:
        r = s["watch" if action == "WATCH" else "primary"][key]
        alerts.append(dict(action=action, **select(r, FIELDS)))
    brief = dict(**meta, notices=alerts, balance=account(s))
    rows = []
    for group in ("primary", "watch"):
        for key, r in s[group].items():
            primary = group == "primary"
            rows.append(
                dict(
                    **select(
                        r, (*FIELDS, "action", "reason", "ev", "market_p", "our_fair")
                    ),
                    locked=not primary and key in s["primary"],
                    close=s["closes"].get(key) if primary else None,
                    outcome=s["settled"].get(key) if primary else None,
                    suspended=r["gid"] in s["suspended"],
                )
            )
    rows.sort(key=lambda r: (r["action"] == "PAPER", r["at"], r["ev"]), reverse=True)
    prices = []
    for k, first in sorted(s["arrival"].items()):
        gid, kind, _ = k.split("|")
        prices.append(
            dict(
                gid=gid,
                market=kind,
                first=first,
                latest=s["latest"].get(k),
                paired=s["paired"].get(k),
            )
        )
    early = summarize(s, True)
    confirmed = summarize(live, False)
    common = set(s["primary"]) & set(live["primary"])
    matched = sum(
        all(
            s["primary"][k][field] == live["primary"][k][field]
            for field in ("start", "club", "line", "event")
        )
        for k in common
    )
    return dict(
        **meta,
        activated=s["activated"],
        journal=s["head"],
        early=early,
        confirmed=confirmed,
        matched=matched,
        rows=rows,
        prices=prices,
        moves=s["moves"],
        lines=s["lines"],
        pairs=len(s["paired"]),
        fresh=len(s["first"]),
        suspended=s["suspended"],
    ), brief


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def publish(root, s, live):
    tip = content(root, "early", s["head"])
    report, brief = reports(s, live, tip["processed"] or s["last"])
    path = root / "site/index.html"
    start = "/*EARLY:START*/"
    end = "/*EARLY:END*/"
    page = path.read_text()
    before, found, tail = page.partition(start)
    _, finish, after = tail.partition(end)
    if live["head"] not in page or not found or not finish:
        raise ValueError("dashboard and LIVE differ")
    payload = encode(report).decode().replace("<", r"\u003c")
    save(root / "early-brief.json", encode(brief))
    save(path, (before + start + payload + end + after).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra/live"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--history-only", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print("EARLY · replay verified", verify(args.root))
    else:
        before = restore_early(args.root, frozen()[1])
        state, live = update(
            args.root, args.history_only, load=early_loader(args.root, before)
        )
        if not args.history_only:
            publish(args.root, state, live)
        print(
            "EARLY",
            len(state["first"]),
            "markets",
            len(state["paired"]),
            "paired",
            len(state["watch"]),
            "watch",
            len(state["primary"]),
            "decisions",
            account(state),
        )
