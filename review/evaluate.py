"""Join immutable pre-kickoff evidence to a dated post-game result."""

from collections import defaultdict
from datetime import timedelta
from math import isclose

from astra.models import kickoff
from live.sources import stamp

from .markets import identity, moves, tracks
from .metrics import horizon
from .outcomes import Outcome

FIELDS = (
    "key",
    "start",
    "event",
    "contract",
    "club",
    "pid",
    "ids",
    "player",
    "market",
    "line",
    "source",
    "probabilities",
    "projections",
    "ev",
    "price",
    "positive",
    "p",
    "market_p",
    "yes",
    "no",
)
VOLUME = {"rushing_yards": "carries", "receiving_yards": "receptions"}


def decisions(gid, live, early):
    for cohort, book, group in (
        ("CONFIRMED", live, "primary"),
        ("EARLY", early, "primary"),
        ("WATCH", early, "watch"),
    ):
        for k, r in book[group].items():
            if r["gid"] != gid:
                continue
            yield dict(
                cohort=cohort,
                r=r,
                booked=book["settled"].get(k) if group == "primary" else None,
                close=book["closes"].get(k) if group == "primary" else None,
            )


def decompose(row, volume, stats):
    market = row["market"]
    yards = row["projections"].get("ridge")
    metric = VOLUME.get(market)
    if metric is None or yards is None:
        return
    actual = stats.get(metric)
    v = volume.get((row["pid"], metric), set())
    if len(v) != 1 or actual is None or actual <= 0 or stats.get(market) is None:
        return
    estimate = next(iter(v))
    if estimate <= 0:
        return
    predicted_rate = yards / estimate
    realized_rate = stats[market] / actual
    # Signed forecast minus actual, exact additive decomposition.
    return dict(
        unit=metric,
        forecast_volume=estimate,
        volume=actual,
        forecast_rate=predicted_rate,
        rate=realized_rate,
        volume_error=estimate - actual,
        rate_error=predicted_rate - realized_rate,
        volume_component=(estimate - actual) * predicted_rate,
        rate_component=actual * (predicted_rate - realized_rate),
    )


def evaluate(case, outcome, entries):
    outcome = Outcome(outcome)
    tape = case["timeline"]
    all_rows = [dict(r, at=e["at"]) for e in tape for r in e["rows"]]
    history = tracks(all_rows)
    lookup = {}
    graded = []
    players = {}

    cutoff = kickoff(outcome.game)

    def assess(e, r, cohort, volume, booked=None, close=None):
        at = stamp(r["at"])
        start = stamp(r["start"])
        if not stamp(r["source"]) <= stamp(e["at"]) <= at < start:
            raise ValueError("foreign clock")
        if r["gid"] != outcome.game["game_id"]:
            raise ValueError("wrong fixture")
        if booked and (
            cohort == "WATCH" or stamp(booked["at"]) < start + timedelta(days=1)
        ):
            raise ValueError("unverified settlement time")
        models = r["probabilities"].copy()
        p = models.get("hybrid", models["ridge"])
        if not isclose(r["p"], p if r["positive"] else 1 - p, abs_tol=1e-10):
            raise ValueError("altered side")
        if r["market_p"] is not None:
            models["GP"] = r["market_p"]
        pm = [
            q
            for q in e["refs"]
            if q["market"] == r["market"]
            and q["line"] == r["line"]
            and all(
                0 <= (at - stamp(t)).total_seconds() <= 120
                for quote in q["quotes"]
                for t in quote[4:]
            )
        ]
        if len(pm) == 1:
            models["Polymarket"] = pm[0]["p"]
        value, y, why = outcome.grade(r)
        if start != cutoff:
            value, y, why = None, None, "schedule_changed"
        pid = r["pid"]
        if pid and pid not in players:
            players[pid] = dict(
                name=r["player"], club=r["club"], **outcome.player(pid, r["club"])
            )
        stats = players[pid]["stats"] if pid else {}
        quality = (
            "stale"
            if r["reason"] == "STALE"
            else "one_sided"
            if r["market_p"] is None
            else "paired"
        )
        if cohort != "OBS" and (
            quality != "paired" or (at - stamp(r["source"])).total_seconds() > 300
        ):
            raise ValueError("invalid decision")
        kind = (
            r["reason"]
            if cohort == "OBS"
            else r["action"]
            if r["action"] != "PASS"
            else "PASS_" + r["reason"]
        )
        # A reference to the original event, row, context and PM book is retained.
        hours = (start - at).total_seconds() / 3600
        record = dict(
            r,
            cohort=cohort,
            cycle=e["sequence"],
            head=e["head"],
            decision=kind,
            models=models,
            quality=quality,
            actual=value,
            y=y,
            proof=why,
            correct=None if y is None else int(bool(y) == r["positive"]),
            timestamp=at.timestamp(),
            hours=hours,
            horizon=horizon(hours),
            movement=moves(r, history.get(identity(r), []), close),
            booked=booked,
            conflict=bool(
                booked
                and (why not in {"verified", "push", "td_proxy"} or booked["y"] != y)
            ),
            gp_settlement="unverified_terms",
            variance=p * (1 - p),
            residual=None if y is None else y - p,
            point_error=None
            if value is None or "ridge" not in r["projections"]
            else r["projections"]["ridge"] - value,
            decomposition=decompose(r, volume, stats),
            pm_gap=None
            if "Polymarket" in models
            else "unverified_terms"
            if pid
            else "no_compatible_fresh_pair",
            intel_before=sum(stamp(i["available"]) <= at for i in case["intel"]),
        )
        record["price_gap_gp"] = None if r["market_p"] is None else p - r["market_p"]
        record["price_gap_poly"] = (
            None if "Polymarket" not in models else p - models["Polymarket"]
        )
        if cohort != "OBS":
            record["intel_ids"] = [
                i["id"] for i in case["intel"] if stamp(i["available"]) <= at
            ]
        return record

    for e in tape:
        volume = defaultdict(set)
        for r in e["rows"]:
            if r["market"] in VOLUME.values() and "ridge" in r["projections"]:
                volume[r["pid"], r["market"]].add(r["projections"]["ridge"])
        for r in e["rows"]:
            key = (e["head"], r["key"], r["contract"], r["line"], r["source"])
            if key in lookup:
                raise ValueError("ambiguous original")
            lookup[key] = (e, r, volume)
            graded.append(assess(e, dict(r, at=e["at"]), "OBS", volume))
    heads = {e["at"]: e["head"] for e in tape}
    for item in entries:
        r = item["r"]
        h = r.get("proof") or heads[r["at"]]
        e, original, volume = lookup[h, r["key"], r["contract"], r["line"], r["source"]]
        if any(original[k] != r[k] for k in FIELDS):
            raise ValueError("decision differs from archive")
        graded.append(
            assess(e, r, item["cohort"], volume, item["booked"], item["close"])
        )
    for pid, player in players.items():
        player["context_changes"] = []
        previous = None
        for e in tape:
            ctx = e.get("ctx", {})
            status = {
                k: ctx.get(k, {}).get(pid)
                for k in ("injuries", "ina", "official", "roles")
            }
            if previous != status:
                player["context_changes"].append(
                    dict(at=e["at"], head=e["head"], fields=status)
                )
                previous = status
        player["intel"] = [n["id"] for n in case["intel"] if n.get("pid") == pid]
    tracks_out = [
        dict(
            identity=list(k),
            points=[
                dict(
                    source=q["source"],
                    line=q["line"],
                    prices=[[l, *v] for l, v in q["prices"].items()],
                )
                for q in seq
            ],
        )
        for k, seq in history.items()
    ]
    return graded, players, tracks_out
