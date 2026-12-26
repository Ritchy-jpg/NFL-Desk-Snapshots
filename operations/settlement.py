"""Restrict *new* results admitted by the CLI. Never edit either frozen engine."""

import csv
import hashlib
import io
import json
import zlib
from collections import Counter
from datetime import timedelta
from http.client import HTTPException

from astra.pipeline import archive
from live.sources import URLS, csv_rows, fetch, now, stamp
from live.store import encode

from .finals import GAME, PBP, final, player_ok, plays

FAILURES = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    HTTPException,
    EOFError,
    csv.Error,
    zlib.error,
)


def proof(root, load):
    """Reuse a single fetch in this workflow's two processes. Cache is never committed."""
    cache = root / "settlement-cache.json"
    try:
        if cache.exists():
            previous = json.loads(cache.read_bytes())
            if 0 <= (now() - stamp(previous["observed"])).total_seconds() <= 180:
                return previous
        raw = load(PBP)

        class Scope:
            def __contains__(self, gid):
                return bool(GAME.fullmatch(gid))

        body = dict(
            sha256=hashlib.sha256(raw).hexdigest(),
            observed=now().isoformat(),
            games=plays(raw, Scope()),
        )
        cache.write_bytes(encode(body))
        return body
    except FAILURES:
        return dict(games={}, observed=now().isoformat(), sha256=None)


def restrict(root, state, data, at, load=fetch):
    """Keep schedule changes visible to suspension logic. Only mask disputed scores."""
    pending = {
        k: r
        for k, r in state["primary"].items()
        if k not in state["settled"]
        and r["gid"] not in state["suspended"]
        and at >= stamp(r["start"])
    }
    due = {r["gid"] for r in pending.values()}
    if not due:
        return
    stats = data["stats"]
    candidates = {
        (r["game_id"], r.get("team"), r.get("player_id"))
        for r in stats
        if r.get("game_id") in due
    }
    need = any(
        at - stamp(r["start"]) >= timedelta(days=1)
        and (not r["pid"] or (r["gid"], r["club"], r["pid"]) in candidates)
        for r in pending.values()
    )
    record = (
        proof(root, load)
        if need
        else dict(sha256=None, observed=at.isoformat(), games={})
    )
    evidence = {gid: p for gid, p in record["games"].items() if gid in due}
    admitted = set()
    for gid in due:
        g = data["games"].get(gid)
        if not g:
            continue
        if final(g, state["starts"][gid], evidence.get(gid)):
            admitted.add(gid)
        else:
            data["games"][gid] = dict(g, home_score="", away_score="")
    counts = Counter((r.get("game_id"), r.get("player_id")) for r in stats)
    data["stats"] = [
        r
        for r in stats
        if r.get("game_id") not in due
        or (
            r["game_id"] in admitted
            and counts[r["game_id"], r.get("player_id")] == 1
            and player_ok(r, r["game_id"], evidence[r["game_id"]])
        )
    ]
    if need:
        digest = archive(
            root,
            "settlement",
            encode(
                dict(
                    pbp=record["sha256"],
                    observed=record["observed"],
                    games=evidence,
                    admitted=sorted(admitted),
                )
            ),
        )
        data["sources"]["settlement"] = dict(sha256=digest, observed=record["observed"])
    if need and due - admitted:
        data["alerts"].append(
            "Résultats ou participation à confirmer · "
            + ", ".join(sorted(due - admitted))
        )
    data["alerts"].append(
        "Règlement PAPER théorique · conditions GP et remboursements non certifiés"
    )


def serialize(rows):
    if not rows:
        return b""
    dst = io.StringIO()
    writer = csv.DictWriter(dst, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return dst.getvalue().encode()


def early_loader(root, state, load=fetch):
    """Return only due, verified input rows. Link both original and filtered hashes."""
    output = {}

    def read(url):
        if not output:
            try:
                raw = {k: load(URLS[k]) for k in ("calendar", "stats")}
                games = csv_rows(raw["calendar"])
                counts = Counter(g.get("game_id") for g in games)
                d = dict(
                    games={
                        g["game_id"]: g
                        for g in games
                        if g.get("game_id") in state["starts"]
                        and counts[g["game_id"]] == 1
                    },
                    stats=csv_rows(raw["stats"]),
                    sources={},
                    alerts=[],
                )
                at = now()
                restrict(root, state, d, at, load)
                allowed = {
                    r["gid"]
                    for r in state["primary"].values()
                    if at - stamp(r["start"]) >= timedelta(days=1)
                    and r["gid"] not in state["suspended"]
                }
                valid = [
                    g
                    for gid, g in d["games"].items()
                    if gid in allowed and g.get("home_score") and g.get("away_score")
                ]
                filtered = dict(
                    calendar=serialize(valid),
                    stats=serialize(
                        [r for r in d["stats"] if r.get("game_id") in allowed]
                    ),
                )

                def hashes(files):
                    return {k: hashlib.sha256(b).hexdigest() for k, b in files.items()}

                archive(
                    root,
                    "settlement",
                    encode(
                        dict(
                            original=hashes(raw),
                            filtered=hashes(filtered),
                            sources=d["sources"],
                        )
                    ),
                )
                output.update({URLS[k]: v for k, v in filtered.items()})
            except FAILURES:
                print("::warning::EARLY · preuves indisponibles, règlement différé")
                return b""
        return output[url]

    return read
