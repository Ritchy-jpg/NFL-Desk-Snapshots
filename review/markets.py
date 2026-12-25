"""Contract identity, bilateral NFL books and subsequent movements. No repricing."""

import re
from collections import defaultdict
from datetime import timedelta
from math import isclose

from astra.pipeline import fresh_book
from intel.catalog import CLUBS
from live.sources import stamp

WINDOW = timedelta(minutes=30)


def identity(r):
    # Positive outcome = home (including home handicap) or over. Both sides
    # describe a single binary trial, even if the preferred side changes.
    return (r["key"], r["club"], r["event"], r["start"])


def contract(r):
    return (*identity(r), r["line"])


def key_for(q, at, fixtures):
    """Refuse ambiguous PM outcomes, partial games and non-equivalent props."""
    gid = fixtures.get((q["event"], stamp(q["kickoff_utc"])))
    if not gid or not fresh_book(q, at):
        return
    _, _, a, h = gid.split("_")
    away, home = CLUBS[a][0], CLUBS[h][0]
    kind = q["market_type"]
    rules = q["rules"]
    if (
        q["match"] != f"{away} vs. {home}"
        or not rules
        or "Overtime is included if played." not in rules
    ):
        return
    if (
        kind == "moneyline"
        and q["question"] == q["match"]
        and "tie" in rules
        and "50-50" in rules
    ):
        return (gid, "moneyline", 0), [home, away]
    if kind == "totals":
        threshold = float(q["provider_line"])
        if (
            threshold % 1 == 0.5
            and q["question"] == f"{away} vs. {home}: O/U {threshold}"
            and f"combine to score {int(threshold + 0.5)} or more" in rules
        ):
            return (gid, "total", threshold), ["Over", "Under"]
    if kind == "spreads":
        match = re.fullmatch(r"Spread: (.+) \(([-+]?[0-9]+\.5)\)", q["question"])
        if not match or match[1] not in (away, home):
            return
        line = float(match[2])
        if line != float(q["provider_line"]):
            return
        handicap = line if match[1] == home else -line
        fav = home if handicap < 0 else away
        dog = away if handicap < 0 else home
        if (
            f'"{fav}" if the {fav} win the game by {int(abs(line) + 0.5)} or more points'
            in rules
            and f'Otherwise, this market will resolve to "{dog}"' in rules
        ):
            return (gid, "spread", handicap), [home, away]


def references(books, starts, when):
    """Descriptive midpoint, not an execution price. Both sides must be fresh."""
    at = stamp(when)
    fixtures = {}
    for gid, start in starts.items():
        _, _, a, h = gid.lower().split("_")
        t = stamp(start)
        fixtures[f"nfl-{a}-{h}-{t.date()}", t] = gid
    pairs = defaultdict(list)
    for q in books:
        if q.get("market_type") not in {"moneyline", "totals", "spreads"}:
            continue
        try:
            matched = key_for(q, at, fixtures)
            if not matched:
                continue
            k, sides = matched
            bid, ask = float(q["bid"]), float(q["ask"])
            if not 0 < bid <= ask < 1 or not q["market_id"]:
                continue
            pairs[k].append(
                (
                    sides.index(q["outcome"]),
                    q["market_id"],
                    bid,
                    ask,
                    q["observed_at_utc"],
                    q["book_at_utc"],
                )
            )
        except (ValueError, TypeError, KeyError):
            continue
    refs = []
    for (gid, market, line), pair in pairs.items():
        if len(pair) != 2:
            continue
        p, n = sorted(pair)
        if p[0] != 0 or n[0] != 1 or p[1] != n[1]:
            continue
        lo = max(p[2], 1 - n[3])
        hi = min(p[3], 1 - n[2])
        if lo <= hi + 1e-10:
            refs.append(
                dict(gid=gid, market=market, line=line, p=(lo + hi) / 2, quotes=pair)
            )
    return refs


def tracks(rows):
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if (
            r["reason"] != "STALE"
            and r["market_p"] is not None
            and 0 <= (stamp(r["at"]) - stamp(r["source"])).total_seconds() <= 300
        ):
            by[identity(r)][r["source"]].append(r)
    out = {}
    for k, times in by.items():
        track = []
        for t, quotes in sorted(times.items(), key=lambda x: stamp(x[0])):
            levels = defaultdict(set)
            for x in quotes:
                levels[x["line"]].add((x["market_p"], x["yes"], x["no"]))
            if any(len(values) != 1 for values in levels.values()):
                continue
            book = {line: next(iter(values)) for line, values in levels.items()}
            line = min(book, key=lambda l: (abs(book[l][0] - 0.5), l))
            track.append(dict(source=t, line=line, prices=book))
        out[k] = track
    return out


def moves(r, track, close=None):
    """Measure from the *decision*, never from a repeated source clock."""
    at = stamp(r["at"])
    start = stamp(r["start"])
    direction = (1 if r["positive"] else -1) * (-1 if r["market"] == "spread" else 1)
    result = dict(
        official=None,
        outside_line=None,
        outside_price=None,
        window_line=None,
        window_price=None,
        last_line=None,
        last_price=None,
        line_source=None,
        price_source=None,
        missing="no_later_quote",
    )
    if r["reason"] == "STALE" or r["market_p"] is None:
        return dict(result, missing="invalid_entry")
    cutoff = start - WINDOW
    verified = False
    for quote in track:
        ts = stamp(quote["source"])
        if not at < ts < start:
            continue
        inside = ts >= cutoff
        if inside and result["window_price"] is None:
            result["missing"] = "other_line"
        elif not inside:
            result["missing"] = "outside_window"
        if r["market"] != "moneyline":
            move = (quote["line"] - r["line"]) * direction
            result.update(last_line=move, line_source=quote["source"])
            if inside:
                result["window_line"] = move
            else:
                result["outside_line"] = move
        if r["line"] not in quote["prices"]:
            continue
        price = quote["prices"][r["line"]][1 if r["positive"] else 2]
        move = r["price"] / price - 1
        result.update(last_price=move, price_source=quote["source"])
        if not inside:
            result["outside_price"] = move
        if inside:
            result.update(window_price=move, missing="not_recorded")
            if (
                close
                and close["source"] == quote["source"]
                and close["price"] == price
                and ts <= stamp(close["at"]) < start
                and isclose(move, close["clv"], abs_tol=1e-10)
            ):
                verified = True
    if close and verified and r["action"] == "PAPER":
        result.update(official=close["clv"], official_at=close["source"], missing=None)
    elif close and not verified:
        result["missing"] = "unverified_close"
    elif result["window_price"] is not None and r["action"] != "PAPER":
        result["missing"] = "not_paper"
    return result
