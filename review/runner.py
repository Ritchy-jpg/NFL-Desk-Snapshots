"""Incremental post-processing. All outputs have their own namespace."""

import json
from datetime import timedelta

from live.sources import fetch, now, stamp
from live.store import encode, sha

from .evaluate import decisions, evaluate
from .metrics import partitions
from .outcomes import collect
from .report import bulletin, hypotheses, journal, select, summary
from .tape import assemble, current, hydrate, index, put, read

VERSION = 1


def save(path, data):
    temp = (
        path.with_suffix(".tmp")
        if path.suffix != ".html"
        else path.parent.parent / "review-site.tmp"
    )
    temp.write_bytes(data)
    temp.replace(path)


def restore(root):
    path = root / "review-index.json"
    if not path.exists():
        if (root / "review-missing").exists() or (
            root / "history/review-ledger"
        ).exists():
            raise ValueError("lost review index")
        return dict(
            version=VERSION,
            head=None,
            sequence=0,
            cycles=[],
            games={},
            weeks={},
            pending={},
            checked={},
            journal=None,
            tip=None,
        )
    state = json.loads(path.read_bytes())
    tip = read(root, "review-ledger", state["tip"])
    if tip["index"] != sha(dict(state, tip=None)) or state["version"] != VERSION:
        raise ValueError("REVIEW index mismatch")
    return state


def planned(state, s, e, at):
    # Retry a missing final on later cycles. Refresh settled games for corrections.
    targets = {}
    for gid, start in s["starts"].items():
        age = at - stamp(start)
        if age < timedelta(hours=2):
            continue
        if gid in s["suspended"]:
            state["pending"][gid] = "suspended"
            continue
        previous = state["checked"].get(gid)
        interval = (
            timedelta(minutes=30)
            if gid not in state["games"] and age < timedelta(days=2)
            else timedelta(hours=6)
            if age < timedelta(days=7)
            else timedelta(days=1)
        )
        if not previous or at - stamp(previous) >= interval:
            targets[gid] = start
    return targets


def refresh(root, state, live, early, at, load, clock):
    targets = planned(state, live, early, at)
    finished = state["games"]
    # Bound cold restores. Leave excess games eligible on the very next cycle.
    updates = {}
    if targets:
        for gid, result, meta in collect(targets, load, clock):
            state["checked"][gid] = clock().isoformat()
            if result is None:
                state["pending"][gid] = "final_unverified"
                continue
            state["pending"].pop(gid, None)
            prev = finished.get(gid, {})
            if sha(result) != prev.get("facts"):
                if len(updates) >= 6:
                    state["pending"][gid] = "queued"
                    state["checked"].pop(gid, None)
                    continue
                proof = put(
                    root,
                    "results",
                    dict(
                        at=clock().isoformat(),
                        sources=meta,
                        data=result,
                        prev=prev.get("proof"),
                    ),
                )
                updates[gid] = (proof, result)
    new = (
        assemble(root, state, {g: targets[g] for g in updates if g not in finished})
        if any(g not in finished for g in updates)
        else {}
    )
    changed = set()
    for gid in sorted(finished.keys() | updates.keys()):
        old = finished.get(gid, {})
        entries = list(decisions(gid, live, early))
        if gid not in updates and old["entries"] == sha(entries):
            continue
        if gid in updates:
            proof, result = updates[gid]
        else:
            proof = old["proof"]
            result = read(root, "review-results", proof)["data"]
        if gid in new:
            case = new[gid]
            source = put(root, "case", case)
        else:
            source = old["case"]
            case = read(root, "review-case", source)
        rows, players, tracks = evaluate(case, result, entries)
        parts = partitions(rows)
        primary = [r for r in rows if r["cohort"] != "OBS"]
        details = put(
            root, "detail", dict(rows=rows, players=players, tracks=tracks, parts=parts)
        )
        selections = put(root, "decisions", primary)
        lessons = hypotheses(gid, primary, case["intel"])
        at_review = clock().isoformat()
        revision = put(
            root,
            "revision",
            dict(
                prev=old.get("revision"),
                at=at_review,
                live=live["head"],
                early=early["head"],
                case=source,
                proof=proof,
                details=details,
                decisions=selections,
                hypotheses=lessons,
                version=VERSION,
            ),
        )
        public = summary(gid, result, case, rows, parts, players)
        public["early_suspended"] = gid in early["suspended"]
        finished[gid] = dict(
            proof=proof,
            facts=sha(result),
            entries=sha(entries),
            case=source,
            revision=revision,
            at=at_review,
            public=public,
            decisions=selections,
            hypotheses=lessons,
        )
        changed.add(gid.split("_")[1])
    for week in sorted(changed):
        expected = sum(g.split("_")[1] == week for g in live["starts"])
        batch = [v for g, v in finished.items() if g.split("_")[1] == week]
        hydrate(root, "review-decisions", [v["decisions"] for v in batch])
        decisions_week = [
            r for g in batch for r in read(root, "review-decisions", g["decisions"])
        ]
        parts = partitions(decisions_week)
        previous = state["weeks"].get(week, {}).get("revision")
        revision = put(
            root,
            "week",
            dict(
                week=week,
                at=clock().isoformat(),
                prev=previous,
                games=[v["revision"] for v in batch],
                scores=parts,
            ),
        )
        state["weeks"][week] = dict(
            week=week,
            count=len(batch),
            expected=expected,
            revision=revision,
            scores=select(parts),
        )
    if changed:
        state["journal"] = put(
            root,
            "lessons",
            dict(
                at=clock().isoformat(),
                prev=state["journal"],
                hypotheses=journal(finished.values()),
            ),
        )


def publish(root, state, live, at):
    html = root / "site/index.html"
    start = "/*REVIEW:START*/"
    end = "/*REVIEW:END*/"
    before, found, tail = html.read_text().partition(start)
    _, finish, after = tail.partition(end)
    if not found or not finish or live["head"] not in before:
        raise ValueError("unlinked page")
    games = [
        dict(
            v["public"],
            reviewed=v["at"],
            revision=v["revision"],
            checked=state["checked"].get(g, v["at"]),
            warning=state["pending"].get(g),
        )
        for g, v in sorted(state["games"].items())
    ]
    weeks = list(state["weeks"].values())
    page = dict(
        head=live["head"],
        at=at,
        games=games,
        weeks=weeks,
        pending=state["pending"],
        journal=state["journal"],
    )
    drafts = [
        dict(id=g["revision"], kind="game", gid=g["gid"], text=bulletin(g))
        for g in games
        if not g["warning"]
    ]
    for w in weeks:
        ready = w["count"] == w["expected"] == 16 and not any(
            g.split("_")[1] == w["week"] for g in state["pending"]
        )
        drafts.append(
            dict(
                id=w["revision"],
                week=w["week"],
                kind="week" if ready else "partial",
                text=bulletin(w, True),
            )
        )
    encoded = encode(page).decode().replace("<", r"\u003c")
    save(
        root / "review-brief.json",
        encode(dict(head=live["head"], at=at, drafts=drafts)),
    )
    save(html, (before + start + encoded + end + after).encode())


def run(root, load=fetch, clock=now):
    (root / "review-ready").unlink(missing_ok=True)
    live, early = current(root)
    state = restore(root)
    at = clock()
    if at < stamp(live["last"]) or any(
        at < stamp(t) for t in state["checked"].values()
    ):
        raise ValueError("review clock rollback")
    previous = state["tip"]
    index(root, state, live)
    refresh(root, state, live, early, at, load, clock)
    if previous is None or read(root, "review-ledger", previous)["index"] != sha(
        dict(state, tip=None)
    ):
        state["tip"] = put(
            root,
            "ledger",
            dict(
                prev=previous,
                index=sha(dict(state, tip=None)),
                head=live["head"],
                at=clock().isoformat(),
                revisions={g: x["revision"] for g, x in state["games"].items()},
                journal=state["journal"],
            ),
        )
    publish(root, state, live, clock().isoformat())
    save(root / "review-index.json", encode(state))
    (root / "review-ready").touch()
    print(
        "REVIEW",
        state["sequence"],
        "cycles",
        len(state["games"]),
        "finals",
        len(state["pending"]),
        "unverified",
    )
    return state
