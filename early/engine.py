"""Pure early-window transitions. Reuse the frozen V2 engine on a separate book."""

from collections import defaultdict
from datetime import timedelta

from live.engine import account, decide, initial, metrics, settle
from live.inference import PRIORITY
from live.sources import stamp

DAY = timedelta(days=1)
WINDOW = timedelta(seconds=300)


def empty(model):
    return dict(
        initial(model),
        live=None,
        arrival={},
        first={},
        latest={},
        watch={},
        notices=[],
        moves=0,
        lines=0,
        paired={},
        activated=None,
    )


def risks(row, context, sources):
    pid = row["pid"]
    missing = []
    if context.get("roof") != "dome" and not context.get("weather"):
        missing.append("weather")
    if pid:
        if set(context.get("teams", ())) != set(row["gid"].split("_")[2:]):
            missing.append("roster")
        if pid not in context.get("roles", {}):
            missing.append("role")
        if "injury" not in sources:
            missing.append("unknown")
        if context.get("injuries", {}).get(pid):
            missing.append("injury")
    return missing


def snapshot(row):
    return {
        k: row[k]
        for k in (
            "source",
            "at",
            "line",
            "yes",
            "no",
            "event",
            "contract",
            "player",
            "club",
            "start",
            "market_p",
        )
    }


def representative(rows):
    # Quotes at the same time may include many alternate lines.
    latest = max(stamp(r["source"]) for r in rows)
    recent = [r for r in rows if stamp(r["source"]) == latest]
    return min(
        recent,
        key=lambda r: (
            r["market_p"] is None,
            abs(0.5 - (r["market_p"] or 0)),
            r["line"],
            r["event"],
            r["contract"],
        ),
    )


def advance(s, head, e, rows, ctx, at, outcomes):
    if (
        e["prev"] != s["live"]
        or e["sequence"] != s["sequence"] + 1
        or e["model"] != s["model"]
    ):
        raise ValueError("non-consecutive LIVE event")
    observed = stamp(e["at"])
    if (s["last"] and observed <= stamp(s["last"])) or (at and at < observed):
        raise ValueError("clock rollback")
    blocked = set(s["suspended"]) | set(e["suspended"])
    for gid, start in e["starts"].items():
        if s["starts"].setdefault(gid, start) != start:
            blocked.add(gid)
    s["suspended"] = sorted(blocked)
    if at:
        s["activated"] = s["activated"] or at.isoformat()
        settle(s, outcomes, at)
    changes = []
    arrivals = defaultdict(list)
    grouped = defaultdict(list)
    candidates = []
    closing = []
    for row in rows:
        if row["gid"] in blocked:
            continue
        if row["key"] not in s["arrival"]:
            arrivals[row["key"]].append(row)
        if row["reason"] == "STALE":
            continue
        if not timedelta(0) <= observed - stamp(
            row["source"]
        ) <= WINDOW or observed >= stamp(row["start"]):
            raise ValueError("invalid time")
        grouped[row["key"]].append(row)
        s["lines"] += 1
    # Record even a delayed first sighting, explicitly marked as ineligible.
    # No stale rows enter the fresh price history, decisions, or CLV.
    for key, quotes in arrivals.items():
        first = min(stamp(r["source"]) for r in quotes)
        raw = representative([r for r in quotes if stamp(r["source"]) == first])
        s["arrival"][key] = dict(snapshot(raw), delayed=raw["reason"] == "STALE")
    for key, quotes in sorted(grouped.items()):
        r = representative(quotes)
        prev = s["latest"].get(key)
        if prev and stamp(prev["source"]) >= stamp(r["source"]):
            continue
        quote = snapshot(r)
        s["first"].setdefault(key, quote)
        s["latest"][key] = quote
        if prev is None or any(
            prev[k] != quote[k] for k in ("line", "yes", "no", "event", "contract")
        ):
            changes.append(dict(key=key, **quote))
            if prev:
                s["moves"] += 1
        pairs = [
            x
            for x in quotes
            if x["market_p"] is not None
            and x["source"] == r["source"]
            and x["event"]
            and x["contract"]
        ]
        if not pairs or len({(x["event"], x["club"]) for x in pairs}) != 1:
            continue
        if len({x["line"] for x in pairs}) != len(pairs):
            continue
        r = representative(pairs)
        s["paired"].setdefault(key, snapshot(r))
        if not at or at - stamp(r["source"]) > WINDOW or stamp(r["start"]) <= at:
            continue
        if key in s["primary"]:
            closing.extend(
                dict(x, reason="LATE", at=at.isoformat())
                for x in pairs
                if x["reason"] in ("LATE", "ALTERNATE")
            )
            continue
        if r["reason"] != "EARLY" or stamp(r["start"]) - at <= DAY:
            continue
        c = ctx.get(r["gid"], {})
        pid = r["pid"]
        unavailable = pid and (
            pid in c.get("ina", {})
            or pid in c.get("official", {})
            or c.get("injuries", {}).get(pid, "").lower() in ("out", "doubtful")
        )
        missing = risks(r, c, e["sources"])
        risk = ["model", "price"] + missing
        if pid:
            risk.append("availability")
        if not e["sources"].get("pinnacle", {}).get("fresh"):
            risk.append("benchmark")
        item = dict(r, at=at.isoformat(), risks=risk, proof=head)
        if missing and not unavailable and r["market"] in PRIORITY:
            s["watch"].setdefault(key, dict(item, action="WATCH", reason="CONTEXT"))
        else:
            candidates.append(dict(item, reason="ALTERNATE"))
    if at:
        decide(s, closing + candidates, ctx, at)
        notified = {
            s["watch"][k]["gid"] for label, k in s["notices"] if label == "WATCH"
        }
        for r in candidates:
            if r["action"] == "PAPER":
                s["notices"].append(["PAPER", r["key"]])
        for r in sorted(s["watch"].values(), key=lambda x: (-x["ev"], x["key"])):
            if (
                r["at"] == at.isoformat()
                and r["gid"] not in notified
                and r["ev"] >= 0.05
            ):
                s["notices"].append(["WATCH", r["key"]])
                notified.add(r["gid"])
    s.update(live=head, last=e["at"], sequence=e["sequence"])
    return changes


def summarize(s, early):
    def stats(lo, hi):
        subset = {
            k: r
            for k, r in s["primary"].items()
            if lo < (stamp(r["start"]) - stamp(r["at"])).total_seconds() / 3600 <= hi
        }
        result = metrics(dict(s, primary=subset))
        result["graded"] = sum(
            r["action"] == "PAPER"
            and k in s["settled"]
            and s["settled"][k]["y"] is not None
            for k, r in subset.items()
        )
        return result

    cuts = (
        [(24, 48, "24–48 h"), (48, 72, "48–72 h"), (72, float("inf"), "> 72 h")]
        if early
        else [(0, 6, "10 min–6 h"), (6, 12, "6–12 h"), (12, 24, "12–24 h")]
    )
    return dict(
        balance=account(s),
        total=stats(0, float("inf")),
        bands=[dict(label=name, **stats(a, b)) for a, b, name in cuts],
    )
