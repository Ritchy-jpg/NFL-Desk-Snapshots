"""Chronological NFL baselines. All prices are decimal unless noted."""

from collections import defaultdict
from datetime import UTC, datetime
from itertools import groupby
from math import erf, log, sqrt
from statistics import mean
from zoneinfo import ZoneInfo

STATS = (
    "passing_yards",
    "rushing_yards",
    "receiving_yards",
    "receptions",
    "carries",
    "touchdowns",
)
MARKETS = ("moneyline", "spread", "total")


def kickoff(g):
    return (
        datetime.fromisoformat(g["gameday"] + "T" + g["gametime"])
        .replace(tzinfo=ZoneInfo("America/New_York"))
        .astimezone(UTC)
    )


def period(g):
    return int(g["season"]), int(g["week"])


def score(g):
    return int(g["home_score"]), int(g["away_score"])


def forecast(history, g):
    sides = [history[g[k + "_team"]][-12:] for k in ("home", "away")]
    if min(map(len, sides)) < 6:
        return None
    h, a = [(mean(x for x, y in team), mean(y for x, y in team)) for team in sides]
    home = (h[0] + a[1]) / 2
    away = (a[0] + h[1]) / 2
    return home - away + (1.5 if g["location"] == "Home" else 0), home + away


def probability(pred, kind, line):
    margin, total = pred
    z = (total - line) / 14 if kind == "total" else (margin + line) / 14
    return max(0.001, min(0.999, (1 + erf(z / sqrt(2))) / 2))


def decimal(american):
    n = float(american)
    if not 100 <= abs(n) < 1e6:
        raise ValueError("American odds")
    return 1 + (n / 100 if n > 0 else -100 / n)


def market(g, kind):
    line, a, b = {
        "moneyline": (0, "home_moneyline", "away_moneyline"),
        "spread": (g["spread_line"], "home_spread_odds", "away_spread_odds"),
        "total": (g["total_line"], "over_odds", "under_odds"),
    }[kind]
    if line == "" or not g[a] or not g[b]:
        return
    return (
        (-float(line) if kind == "spread" else float(line)),
        decimal(g[a]),
        decimal(g[b]),
    )


def result(g, kind, line):
    h, a = score(g)
    return h + a - line if kind == "total" else h - a + line


def audit(rows, key):
    pairs = [(r[key], r["win"]) for r in rows]
    if not pairs:
        return {"n": 0}
    bins = defaultdict(list)
    for p, y in pairs:
        bins[int(p * 10)].append((p, y))
    return dict(
        n=len(pairs),
        brier=mean((p - y) ** 2 for p, y in pairs),
        log_loss=mean(-log(p if y else 1 - p) for p, y in pairs),
        calibration=[
            dict(n=len(b), forecast=mean(p for p, y in b), actual=mean(y for p, y in b))
            for k, b in sorted(bins.items())
        ],
    )


def backtest(games, now):
    history = defaultdict(list)
    rows = []
    projections = {}
    balance = peak = 500
    drawdown = 0
    ledger = []
    for week, group in groupby(sorted(games, key=period), period):
        batch = list(group)
        pending = []
        finished = []
        for g in batch:
            pred = forecast(history, g)
            if pred:
                projections[g["game_id"]] = pred
            if not g["home_score"] or not g["away_score"] or kickoff(g) >= now:
                continue
            finished.append(g)
            if not pred or week[0] < 2023:
                continue
            for kind in MARKETS:
                prices = market(g, kind)
                if not prices:
                    continue
                line, a, b = prices
                p = probability(pred, kind, line)
                diff = result(g, kind, line)
                row = dict(
                    game=g["game_id"],
                    season=week[0],
                    market=kind,
                    line=line,
                    model=p,
                    market_p=b / (a + b),
                    fair=1 / p,
                    price=a,
                    ev=p * a - 1,
                    win=int(diff > 0) if diff else None,
                )
                rows.append(row)
                # Reserve stakes before settlement, even for games later refunded.
                if (
                    kind == "moneyline"
                    and p * a >= 1.05
                    and 10 * (len(pending) + 1) <= min(balance, 50)
                ):
                    pending.append(row)
        for g in finished:
            h, a = score(g)
            history[g["home_team"]].append((h, a))
            history[g["away_team"]].append((a, h))
        for r in pending:
            profit = 0 if r["win"] is None else 10 * (r["price"] * r["win"] - 1)
            balance += profit
            peak = max(peak, balance)
            drawdown = max(drawdown, peak - balance)
            ledger.append(dict(game=r["game"], profit=profit, balance=balance))
    scores = {}
    for season in sorted({r["season"] for r in rows} | {0}):
        for kind in MARKETS:
            sample = [
                r
                for r in rows
                if r["market"] == kind
                and r["win"] is not None
                and (not season or r["season"] == season)
            ]
            scores[f"{season or 'all'} {kind}"] = {
                k: audit(sample, k) for k in ("model", "market_p")
            }
    return (
        projections,
        rows,
        scores,
        dict(
            n=len(ledger),
            balance=balance,
            roi=(balance - 500) / (10 * len(ledger)) if ledger else None,
            drawdown=drawdown,
            ledger=ledger,
        ),
    )


def players(records, completed):
    history = defaultdict(list)
    names = defaultdict(set)
    errors = defaultdict(list)
    seen = set()
    for r in sorted(records, key=period):
        if (
            r["season_type"] != "REG"
            or r["game_id"] not in completed
            or r["position"] not in ("QB", "RB", "WR", "TE", "FB")
        ):
            continue
        pid = r["player_id"]
        if not pid or (pid, r["game_id"]) in seen:
            raise ValueError("player identity")
        seen.add((pid, r["game_id"]))
        names[r["team"], r["player_display_name"].casefold()].add(pid)
        values = {k: float(r[k] or 0) for k in STATS[:-1]}
        values["touchdowns"] = sum(
            int(r[k] or 0)
            for k in ("rushing_tds", "receiving_tds", "special_teams_tds")
        )
        past = history[pid][-8:]
        if len(past) >= 5 and period(r)[0] >= 2025:
            for k, v in values.items():
                if any(x[k] for x in past):
                    errors[k].append(abs(mean(x[k] for x in past) - v))
        history[pid].append(values)
    return history, names, {k: dict(n=len(v), mae=mean(v)) for k, v in errors.items()}


def uncertainty(rows):
    """Paired Brier difference, resampling games rather than correlated lines."""
    from random import Random

    groups = defaultdict(list)
    for r in rows:
        if r["win"] is not None:
            groups[r["game"]].append(
                (r["model"] - r["win"]) ** 2 - (r["market_p"] - r["win"]) ** 2
            )
    if len(groups) < 2:
        return None
    samples = [(sum(v), len(v)) for v in groups.values()]
    rng = Random(20261221)
    deltas = []
    for _ in range(1000):
        batch = rng.choices(samples, k=len(samples))
        deltas.append(sum(x for x, n in batch) / sum(n for x, n in batch))
    deltas.sort()
    return dict(games=len(groups), low=deltas[24], high=deltas[974])
