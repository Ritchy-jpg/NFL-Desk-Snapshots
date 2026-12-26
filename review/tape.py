"""Index the existing append-only tapes once, even with a sparse Actions checkout."""

import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from astra.pipeline import archive
from live.sources import stamp
from live.store import content, encode, restore, sha

from .markets import references

DIGEST = (Path(__file__).parents[1] / "live/v2.sha256").read_text().strip()


def put(root, kind, doc):
    return archive(root, "review-" + kind, encode(doc))


def git_index(root, args, names=None):
    cmd = ["git", "-c", "core.sparseCheckout=false", *args]
    env = dict(
        os.environ,
        GIT_INDEX_FILE=str((root / "archive-index").resolve()),
        GIT_WORK_TREE=str(root.resolve()),
    )
    return subprocess.check_output(cmd, env=env, input=names)


def hydrate(root, kind, digests):
    """Only materialize missing, named objects. Never check out a branch."""
    if not (root / "archive-index").exists():
        return
    missing = []
    for h in sorted(set(digests)):
        if not re.fullmatch("[a-f0-9]{64}", h):
            raise ValueError("invalid digest")
        name = f"history/{kind}/{h}.gz"
        if not (root / name).exists():
            missing.append(name)
    if len(missing) > 1:
        # Partial clones lazily fetch once per missing blob with checkout-index.
        # Batch only Git object ids from the existing public archive index.
        names = set(missing)
        ids = []
        for entry in git_index(
            root, ["ls-files", "-s", "-z", "--", "history/" + kind]
        ).split(b"\0"):
            if not entry:
                continue
            fields, path = entry.decode().split("\t", 1)
            if path in names:
                mode, oid, stage = fields.split()
                if (
                    mode != "100644"
                    or stage != "0"
                    or not re.fullmatch("[a-f0-9]{40,64}", oid)
                ):
                    raise ValueError("unexpected archive object")
                ids.append(oid)
        if ids:
            checked = subprocess.check_output(
                ["git", "--no-lazy-fetch", "cat-file", "--batch-check"],
                input=("\n".join(ids) + "\n").encode(),
            )
            missing_ids = [
                row.split()[0]
                for row in checked.splitlines()
                if row.endswith(b" missing")
            ]
            if missing_ids:
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "fetch.negotiationAlgorithm=noop",
                        "fetch",
                        "--recurse-submodules=no",
                        "--quiet",
                        "--no-write-fetch-head",
                        "--no-tags",
                        "--filter=blob:none",
                        "--stdin",
                        "origin",
                    ],
                    input=b"\n".join(missing_ids) + b"\n",
                    check=False,
                )
    if missing:
        git_index(
            root,
            ["checkout-index", "-z", "--stdin"],
            ("\0".join(missing) + "\0").encode(),
        )


def read(root, kind, h):
    hydrate(root, kind, [h])
    return content(root, kind, h)


def current(root):
    import json

    s = restore(root, DIGEST)
    early = json.loads((root / "early-state.json").read_bytes())
    tip = read(root, "early", early["head"])
    if (
        early["live"] != s["head"]
        or early["sequence"] != s["sequence"]
        or early["model"] != DIGEST
        or tip["index"] != sha(dict(early, head=None))
        or tip["live"] != s["head"]
    ):
        raise ValueError("EARLY and LIVE tips differ")
    return s, early


def index(root, state, s):
    head = s["head"]
    seq = s["sequence"]
    new = []
    if not state["sequence"] and (root / "archive-index").exists():
        events = git_index(root, ["ls-files", "history/events"]).decode().splitlines()
        hydrate(root, "events", [Path(n).stem for n in events])
    while head != state["head"]:
        if seq <= state["sequence"] or not head:
            raise ValueError("fork")
        event = read(root, "events", head)
        if event["sequence"] != seq or event["model"] != DIGEST:
            raise ValueError("broken chain")
        new.append((head, event))
        seq -= 1
        head = event["prev"]
    if seq != state["sequence"]:
        raise ValueError("missing cycle")
    # Compact PM joins once, not once per settled game. Preserve original hashes.
    hydrate(root, "observations", [e["observations"] for _, e in new])
    hydrate(
        root,
        "books.json",
        [
            e["sources"]["books"]["sha256"]
            for _, e in new
            if e["summary"]["n"] and "books" in e["sources"]
        ],
    )
    for h, e in reversed(new):
        state.setdefault("heads", []).append(h)
        rows = content(root, "observations", e["observations"])
        if any(
            not stamp(r["source"]) <= stamp(e["at"]) < stamp(r["start"]) for r in rows
        ):
            raise ValueError("non-pregame evaluation")
        gids = sorted({r["gid"] for r in rows})
        if not gids:
            continue
        book = e["sources"].get("books", {}).get("sha256")
        refs = (
            references(content(root, "books.json", book), e["starts"], e["at"])
            if book
            else []
        )
        record = dict(
            head=h,
            at=e["at"],
            sequence=e["sequence"],
            gids=gids,
            observations=e["observations"],
            context=e["context"],
            books=book,
            refs=refs,
        )
        state["cycles"].append(dict(gids=gids, tape=put(root, "tape", record)))
    state.update(head=s["head"], sequence=s["sequence"])


def intelligence(root, targets, heads):
    """Require a dated *archived* INTEL report. No inference from publication alone."""
    names = {f.stem for f in (root / "history/intel").glob("*.gz")}
    if (root / "archive-index").exists():
        names.update(
            Path(n).stem
            for n in git_index(root, ["ls-files", "history/intel"])
            .decode()
            .splitlines()
        )
    hydrate(root, "intel", names)
    notes = defaultdict(dict)
    for digest in sorted(names):
        doc = content(root, "intel", digest)
        if doc["head"] not in heads:
            continue
        captured = stamp(doc["at"])
        for g in doc["games"]:
            gid = g["gid"]
            if gid not in targets or captured >= stamp(targets[gid]):
                continue
            for item in g["items"]:
                if any(
                    stamp(item[k]) > captured
                    for k in ("published", "seen")
                    if item.get(k)
                ):
                    continue
                previous = notes[gid].get(item["id"])
                if not previous or captured < stamp(previous["available"]):
                    notes[gid][item["id"]] = dict(
                        item, available=doc["at"], report=digest
                    )
    return {
        gid: sorted(items.values(), key=lambda x: stamp(x["available"]))
        for gid, items in notes.items()
    }


def assemble(root, state, targets):
    """Read each large event once for all games in a batch."""
    keys = [x["tape"] for x in state["cycles"] if targets.keys() & set(x["gids"])]
    hydrate(root, "review-tape", keys)
    tapes = [content(root, "review-tape", k) for k in keys]
    for folder in ("context", "observations"):
        hydrate(root, folder, [e[folder] for e in tapes])
    # Include intelligence captured on cycles with no quotes for this game.
    notes = intelligence(root, targets, set(state["heads"]))
    games = {gid: dict(timeline=[], intel=notes.get(gid, [])) for gid in targets}
    for t in tapes:
        ctx = content(root, "context", t["context"])
        rows = content(root, "observations", t["observations"])
        for gid in targets.keys() & set(t["gids"]):
            relevant = [r for r in rows if r["gid"] == gid]
            games[gid]["timeline"].append(
                dict(
                    head=t["head"],
                    at=t["at"],
                    sequence=t["sequence"],
                    observations=t["observations"],
                    context=t["context"],
                    books=t["books"],
                    ctx=ctx.get(gid, {}),
                    refs=[x for x in t["refs"] if x["gid"] == gid],
                    rows=relevant,
                )
            )
    return games
