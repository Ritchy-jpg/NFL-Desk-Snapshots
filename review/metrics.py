"""Descriptive scores. No probability estimation, strategy search or fitted model."""

from collections import Counter, defaultdict
from math import log, sqrt
from statistics import fmean

from .markets import contract


def avg(values):
    v = [n for n in values if n is not None]
    return fmean(v) if v else None


def bucket(ev):
    return (
        "negative" if ev < 0 else "0–3" if ev < 0.03 else "3–5" if ev < 0.05 else "≥5"
    )


def horizon(hours):
    for bound, name in [
        (6, "0–6"),
        (12, "6–12"),
        (24, "12–24"),
        (48, "24–48"),
        (72, "48–72"),
    ]:
        if hours <= bound:
            return name
    return ">72"


def scores(rows, model):
    buckets = defaultdict(list)
    games = defaultdict(list)
    errors = []
    units = set()
    hits = []
    loss = []
    for r in rows:
        y = r["y"]
        p = r["models"].get(model)
        if p is None or y is None:
            continue
        if not 0 <= p <= 1:
            raise ValueError("invalid archived probability")
        buckets[min(9, int(p * 10))].append((p, y))
        games[r["gid"]].append((p - y) ** 2)
        loss.append(-log(max(1e-15, p if y else 1 - p)))
        hits.append((p > 0.5) == bool(y) if p != 0.5 else None)
        v = r["projections"].get(model)
        if v is not None:
            units.add(r["market"])
            errors.append(v - r["actual"])
    if len(units) > 1:
        errors = []
    n = len(loss)
    cal = [
        dict(bin=b, n=len(v), p=fmean(t[0] for t in v), y=fmean(t[1] for t in v))
        for b, v in sorted(buckets.items())
    ]
    return dict(
        n=n,
        scored_games=len(games),
        brier=avg(x for v in games.values() for x in v),
        brier_game=avg(fmean(v) for v in games.values()),
        log_loss=avg(loss),
        ece=sum(c["n"] * abs(c["p"] - c["y"]) for c in cal) / n if n else None,
        calibration=cal,
        classification_hit=avg(hits),
        point_n=len(errors),
        bias=avg(errors),
        mae=avg(abs(z) for z in errors),
        rmse=sqrt(fmean(z * z for z in errors)) if errors else None,
    )


def first(rows):
    by = {}
    for r in sorted(rows, key=lambda r: r["timestamp"]):
        by.setdefault(contract(r), r)
    return list(by.values())


def market_scores(rows):
    """Report each reference on the very same paired cases as V2."""
    result = {}
    for ref in ("Polymarket", "GP"):
        subset = [
            r
            for r in rows
            if r["models"].get(ref) is not None
            and r["models"].get("hybrid") is not None
        ]
        result[ref] = {k: scores(subset, k) for k in ("hybrid", ref)}
    return result


def summarize(rows, full=False):
    unique = first(rows)
    positions = [r for r in rows if r["cohort"] != "OBS" and r["action"] == "PAPER"]
    settled = [
        r for r in positions if r["booked"] is not None and r["booked"]["y"] is not None
    ]
    moves = {}
    for k in (
        "official",
        "window_price",
        "window_line",
        "last_price",
        "last_line",
        "outside_line",
        "outside_price",
    ):
        a = [r["movement"][k] for r in rows if r["movement"][k] is not None]
        moves[k] = dict(
            n=len(a),
            up=sum(x > 0 for x in a),
            down=sum(x < 0 for x in a),
            flat=sum(x == 0 for x in a),
            mean=avg(a)
            if not k.endswith("_line") or len({r["market"] for r in rows}) == 1
            else None,
        )
    model_names = (
        sorted(set().union(*(r["models"].keys() for r in rows))) if full else ["hybrid"]
    )
    scored = sum(r["y"] is not None for r in rows)
    d = dict(
        n=len(rows),
        games=len({r["gid"] for r in rows}),
        contracts=len(unique),
        scored=scored,
        coverage=scored / len(rows) if rows else None,
        side_hit=avg(r["correct"] for r in rows),
        models={k: scores(rows, k) for k in model_names},
        paired=market_scores(rows),
        paper=len(positions),
        settled=len(settled),
        refunds=sum(
            r["booked"] is not None and r["booked"]["y"] is None for r in positions
        ),
        roi=avg(r["booked"]["profit"] / 10 for r in settled),
        disputed=sum(r["conflict"] for r in positions),
        ev=avg(r["ev"] for r in rows),
        moves=moves,
        closing_coverage=moves["official"]["n"] / len(positions) if positions else None,
        closing_gaps=Counter(
            r["movement"]["missing"] for r in positions if r["movement"]["missing"]
        ),
        gaps=Counter(
            r["movement"]["missing"] for r in rows if r["movement"]["missing"]
        ),
        unresolved=Counter(r["proof"] for r in rows if r["y"] is None),
    )
    if full:
        d["first_contract"] = {k: scores(unique, k) for k in model_names}
        d["first_paired"] = market_scores(unique)
    return d


def partitions(rows):
    """Disjoint within a dimension. Never pool snapshots, WATCH and primaries."""
    groups = defaultdict(list)
    for r in rows:
        c = r["cohort"]
        for dim in ("market", "horizon", "decision", "quality"):
            groups[(c, dim, r[dim])].append(r)
        groups[(c, "all", "all")].append(r)
        groups[
            (c, "cross", f"{r['market']}/{r['horizon']}/{r['decision']}/{r['quality']}")
        ].append(r)
        if c != "OBS" and r["action"] in ("PASS", "WATCH"):
            groups[(c, "ev", bucket(r["ev"]))].append(r)
    return [
        dict(cohort=c, by=dim, value=k, **summarize(group, True))
        for (c, dim, k), group in sorted(groups.items())
    ]
