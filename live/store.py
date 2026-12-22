"""A content addressed journal. The checkpoint is only a disposable index."""

import gzip
import hashlib
import json
import re
from collections import Counter

from astra.pipeline import archive

from .engine import initial
from .sources import stamp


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
    for row in rows:
        if row["at"] != s["last"] or not stamp(row["source"]) <= stamp(
            s["last"]
        ) < stamp(row["start"]):
            raise ValueError("projection time")
    if changes["primary"] != {r["key"]: r for r in rows if r.get("primary")}:
        raise ValueError("missing primary evidence")
    obs = archive(root, "observations", encode(observations))
    summary = dict(
        at=s["last"],
        n=len(rows),
        reasons=dict(Counter(r["reason"] for r in rows)),
        digest=obs,
    )
    s["timeline"] = [summary] + before.get("timeline", [])[:23]
    event = dict(
        summary=summary,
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
        observations=obs,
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
    if remaining < 1:
        raise ValueError("empty journal")
    verified = set()
    replay = initial(digest)
    trail = []
    while remaining:
        e = content(root, "events", head)
        if e["sequence"] != remaining or e["model"] != digest:
            raise ValueError("chain break")
        rows = content(root, "observations", e["observations"])
        if any(
            not stamp(r["source"]) <= stamp(e["at"]) < stamp(r["start"]) for r in rows
        ):
            raise ValueError("timestamp violation")
        if e["changes"]["primary"] != {
            r["key"]: dict(r, at=e["at"]) for r in rows if r.get("primary")
        }:
            raise ValueError("missing primary evidence")
        content(root, "context", e["context"])
        for name, source in e["sources"].items():
            if name in (
                "books",
                "pinnacle",
                "pinnacle_nfl_metadata.json",
            ) or name.startswith("gp_"):
                folder = {
                    "books": "books.json",
                    "pinnacle": "pinnacle_nfl_board.csv",
                }.get(name, name)
                if (folder, source["sha256"]) in verified:
                    continue
                if "/" in folder or not re.fullmatch("[a-f0-9]{64}", source["sha256"]):
                    raise ValueError("bad source")
                blob = gzip.decompress(
                    (
                        root / "history" / folder / (source["sha256"] + ".gz")
                    ).read_bytes()
                )
                if hashlib.sha256(blob).hexdigest() != source["sha256"]:
                    raise ValueError("source corruption")
                verified.add((folder, source["sha256"]))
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
        if "summary" in e:
            replay["timeline"] = [e["summary"]] + replay.get("timeline", [])[:23]
        replay.update(
            last=e["at"],
            sequence=e["sequence"],
            starts=e["starts"],
            suspended=e["suspended"],
        )
        if sha(replay) != e["index"]:
            raise ValueError("bad replay")
    return len(trail)
