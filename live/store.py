"""A content addressed journal. The checkpoint is only a disposable index."""

import gzip
import hashlib
import json
import re

from astra.pipeline import archive

from .engine import initial


def encode(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()


def sha(value):
    return hashlib.sha256(encode(value)).hexdigest()


def content(root, kind, digest):
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("bad object name")
    raw = gzip.decompress((root / "history" / kind / (digest + ".gz")).read_bytes())
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("journal corruption")
    return json.loads(raw)


def restore(root, digest):
    file = root / "checkpoint.json"
    if not file.exists():
        if (root / "parent").exists() or (root / "history/events").exists():
            raise ValueError("lost checkpoint")
        return initial(digest)
    s = json.loads(file.read_bytes())
    event = content(root, "events", s["head"])
    if event["index"] != sha(dict(s, head=None)) or s["model"] != digest:
        raise ValueError("index or model changed")
    return s


def append(root, before, s, d, rows, rejected):
    changes = {}
    for group in ("primary", "settled", "closes"):
        older = before[group]
        if group != "closes" and any(s[group].get(k) != v for k, v in older.items()):
            raise ValueError("immutable entry changed")
        changes[group] = {k: v for k, v in s[group].items() if older.get(k) != v}
    if s["sequence"] != before["sequence"] + 1 or s["head"] != before["head"]:
        raise ValueError("journal sequence")
    # Preserve every evaluation time in its event. Identical sets share the same blob.
    observations = [{k: v for k, v in r.items() if k != "at"} for r in rows]
    event = dict(
        model=s["model"],
        sequence=s["sequence"],
        prev=before["head"],
        at=s["last"],
        sources=d["sources"],
        alerts=d["alerts"],
        rejected=rejected,
        changes=changes,
        starts=s["starts"],
        suspended=s["suspended"],
        observations=archive(root, "observations", encode(observations)),
        context=archive(root, "context", encode(d["context"])),
        index=sha(dict(s, head=None)),
    )
    s["head"] = archive(root, "events", encode(event))
    temp = root / "checkpoint.tmp"
    temp.write_bytes(encode(s))
    temp.replace(root / "checkpoint.json")
    if restore(root, s["model"]) != s:
        raise ValueError("readback")


def verify(root, digest):
    """Full audit on a complete data checkout, including all earlier raw quotes."""
    s = restore(root, digest)
    head = s["head"]
    remaining = s["sequence"]
    replay = initial(digest)
    trail = []
    while remaining:
        e = content(root, "events", head)
        if e["sequence"] != remaining or e["model"] != digest:
            raise ValueError("chain break")
        content(root, "observations", e["observations"])
        content(root, "context", e["context"])
        for name, source in e["sources"].items():
            if name in ("books", "pinnacle") or name.startswith("gp_"):
                folder = {
                    "books": "books.json",
                    "pinnacle": "pinnacle_nfl_board.csv",
                }.get(name, name)
                if "/" in folder:
                    raise ValueError("bad source")
                blob = gzip.decompress(
                    (
                        root / "history" / folder / (source["sha256"] + ".gz")
                    ).read_bytes()
                )
                if hashlib.sha256(blob).hexdigest() != source["sha256"]:
                    raise ValueError("source corruption")
        remaining -= 1
        trail.append(e)
        head = e["prev"]
    if head is not None:
        raise ValueError("bad origin")
    for e in reversed(trail):
        for group, changes in e["changes"].items():
            for key, entry in changes.items():
                if group != "closes" and key in replay[group]:
                    raise ValueError("duplicate entry")
                replay[group][key] = entry
        replay.update(
            last=e["at"],
            sequence=e["sequence"],
            starts=e["starts"],
            suspended=e["suspended"],
        )
        if sha(replay) != e["index"]:
            raise ValueError("bad replay")
    return len(trail)
