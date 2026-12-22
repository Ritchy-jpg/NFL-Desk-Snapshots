"""Content-addressed, independently replayable observer of the LIVE event chain."""

import csv
import gzip
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from http.client import HTTPException
from math import isclose
from zoneinfo import ZoneInfo

from astra.models import kickoff
from astra.pipeline import GP, archive
from live.engine import offers
from live.inference import frozen
from live.sources import URLS, csv_rows, fetch, now, stamp
from live.store import content, encode, restore, sha

from .engine import DAY, advance, empty


def materialize(root, name):
    """Sparse CI restores only the parent. Read missed objects from its immutable index."""
    path = root / name
    index = root / "archive-index"
    if not path.exists() and index.is_file() and (root / "parent").exists():
        if not re.fullmatch(
            r"history/(?:events|early|observations|context|gp_[a-z_.]+)/[0-9a-f]{64}\.gz",
            name,
        ):
            raise ValueError("unexpected path")
        raw = subprocess.check_output(
            ["git", "-c", "core.sparseCheckout=false", "show", ":" + name],
            env=dict(os.environ, GIT_INDEX_FILE=str(index.resolve())),
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return path


def read(root, kind, digest):
    materialize(root, f"history/{kind}/{digest}.gz")
    return content(root, kind, digest)


def inputs(root, model, e):
    """Reproduce V2 inference from the exact published bytes before admitting prices."""
    observations = read(root, "observations", e["observations"])
    if not observations:
        return [], {}

    def raw(name):
        digest = e["sources"][name]["sha256"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("source digest")
        blob = gzip.decompress(
            materialize(root, f"history/{name}/{digest}.gz").read_bytes()
        )
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("GP integrity")
        return blob

    manifest = json.loads(raw("gp_nfl_manifest.json"))["files"]
    gp = {}
    for name in GP:
        if manifest[name] != e["sources"][name]["sha256"]:
            raise ValueError("manifest mismatch")
        gp[name] = csv_rows(raw(name))
    games = {}
    for gid in {x["gid"] for x in observations}:
        if gid not in model["teams"]:
            raise ValueError("game outside V2")
        _, week, away, home = gid.split("_")
        t = stamp(e["starts"][gid]).astimezone(ZoneInfo("America/New_York"))
        games[gid] = dict(
            week=week,
            home_team=home,
            away_team=away,
            gameday=str(t.date()),
            gametime=str(t.time()),
            home_score="",
            away_score="",
        )
    replay, _ = offers(dict(games=games, gp=gp), model, stamp(e["at"]), e)

    # LIVE may already have decided and annotated its own copy.
    # Python 3.12 changed float summation. Keep the actual archived outputs,
    # including EV at thresholds. No tolerance for a quote or contract field.
    def same(a, b):
        if isinstance(a, dict):
            return (
                isinstance(b, dict)
                and a.keys() == b.keys()
                and all(same(v, b[k]) for k, v in a.items())
            )
        return isclose(a, b, abs_tol=1e-12, rel_tol=0)

    derived = {"probabilities", "projections", "market_p", "p", "ev", "our_fair"}
    for original, r in zip(observations, replay, strict=True):
        for k, v in r.items():
            if k in ("at", "reason", "action"):
                continue
            if k in derived and v is not None:
                if not same(v, original[k]):
                    raise ValueError("V2 projections differ from LIVE")
                r[k] = original[k]
            elif encode(v) != encode(original[k]):
                raise ValueError("contract or price mismatch")
    return replay, read(root, "context", e["context"])


def results(s, at, load=fetch):
    """Use only dated regular season results with unambiguous ids and kickoff."""
    due = {
        r["gid"]
        for k, r in s["primary"].items()
        if k not in s["settled"]
        and at - stamp(r["start"]) >= DAY
        and r["gid"] not in s["suspended"]
    }
    out = dict(games={}, stats=[], evidence={})
    if not due:
        return out

    def rows(kind):
        try:
            raw = load(URLS[kind])
            out["evidence"][kind] = hashlib.sha256(raw).hexdigest()
            return csv_rows(raw)
        except (ValueError, HTTPException, OSError, csv.Error):
            return []

    calendar = rows("calendar")
    counts = Counter(r.get("game_id") for r in calendar)
    for row in calendar:
        gid = row.get("game_id")
        if gid not in due or counts[gid] != 1:
            continue
        try:
            if (
                row["game_type"] != "REG"
                or gid
                != "_".join(
                    row[k] for k in ("season", "week", "away_team", "home_team")
                )
                or kickoff(row) != stamp(s["starts"][gid])
            ):
                continue
            if all(row[k].isdigit() for k in ("away_score", "home_score")):
                out["games"][gid] = row
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    wanted = {
        (r["gid"], r["pid"], r["club"])
        for k, r in s["primary"].items()
        if r["gid"] in out["games"] and r["pid"] and k not in s["settled"]
    }
    if wanted:
        out["stats"] = [
            r
            for r in rows("stats")
            if (r.get("game_id"), r.get("player_id"), r.get("team")) in wanted
            and r.get("season_type") == "REG"
            and r.get("season") == "2026"
        ]
    return out


def restore_early(root, digest):
    path = root / "early-state.json"
    if not path.exists():
        if (root / "history/early").exists() or (root / "early-missing").exists():
            raise ValueError("lost early checkpoint")
        return empty(digest)
    s = json.loads(path.read_bytes())
    tip = read(root, "early", s["head"])
    if (
        s["model"] != digest
        or tip["index"] != sha(dict(s, head=None))
        or tip["live"] != s["live"]
    ):
        raise ValueError("early checkpoint mismatch")
    return s


def transition(s, head, e, rows, ctx, at, outcomes):
    prev = s["head"]
    s["head"] = None
    changes = advance(s, head, e, rows, ctx, at, outcomes)
    return dict(
        prev=prev,
        live=head,
        processed=at.isoformat() if at else None,
        observations=e["observations"],
        changes=changes,
        results=outcomes,
        index=sha(s),
    )


def update(root, history_only=False, clock=now, load=fetch):
    model, digest = frozen()
    live = restore(root, digest)
    s = restore_early(root, digest)
    head = live["head"]
    pending = []
    while head != s["live"]:
        if not head or len(pending) >= live["sequence"] - s["sequence"]:
            raise ValueError("LIVE rollback or divergent fork")
        e = read(root, "events", head)
        pending.append((head, e))
        head = e["prev"]
    for head, e in reversed(pending):
        rows, ctx = inputs(root, model, e)
        active = not history_only and head == live["head"]
        outcomes = results(s, clock(), load) if active else {}
        at = clock() if active else None
        entry = transition(s, head, e, rows, ctx, at, outcomes)
        s["head"] = archive(root, "early", encode(entry))
        if read(root, "early", s["head"]) != entry:
            raise ValueError("early readback")
        temp = root / "early-state.tmp"
        temp.write_bytes(encode(s))
        temp.replace(root / "early-state.json")
    return s, live


def verify(root):
    model, digest = frozen()
    tip = restore_early(root, digest)
    if not tip["head"] or tip["live"] != restore(root, digest)["head"]:
        raise ValueError("missing latest early event")
    trail = []
    head = tip["head"]
    while head:
        item = read(root, "early", head)
        trail.append((head, item))
        head = item["prev"]
    s = empty(digest)
    for head, item in reversed(trail):
        e = read(root, "events", item["live"])
        rows, ctx = inputs(root, model, e)
        at = stamp(item["processed"]) if item["processed"] else None
        if transition(s, item["live"], e, rows, ctx, at, item["results"]) != item:
            raise ValueError("early replay mismatch")
        s["head"] = head
    if s != tip:
        raise ValueError("early index mismatch")
    return len(trail)
