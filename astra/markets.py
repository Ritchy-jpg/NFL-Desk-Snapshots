"""Strict matching of GP full-game NFL prices. Unknown contracts stay out."""

import re
from collections import Counter, defaultdict
from datetime import datetime
from math import isfinite
from statistics import mean

from .models import MARKETS, kickoff, probability, result

TYPES = {
    "759": "passing_yards",
    "764": "rushing_yards",
    "4337": "receiving_yards",
    "767": "receptions",
    "2012": "carries",
    "4348": "touchdowns",
}
ALIASES = {
    "LA Chargers": "LAC",
    "NY Giants": "NYG",
    "NY Jets": "NYJ",
    "ARZ Cardinals": "ARI",
}


def team(s):
    return ALIASES.get(s, s.split()[0])


def age(now, stamp):
    t = datetime.fromisoformat(stamp)
    if not t.tzinfo:
        raise ValueError("timezone")
    return (now - t).total_seconds() / 60


def fresh_gp(now, stamp):
    return 0 <= age(now, stamp) <= 5


def normalize(r):
    kind = r.get("market_type") or TYPES[r["market_type_id"]]
    if kind not in MARKETS + tuple(TYPES.values()):
        raise ValueError("type")
    selection = r["selection"]
    if kind == "moneyline":
        if selection not in ("1", "2"):
            raise ValueError("side")
        return kind, 0, selection == "1"
    line = float(r.get("raw_sv", r["line"]))
    if line % 1 != 0.5:
        raise ValueError("push risk")
    if kind == "spread":
        m = re.fullmatch(r"([12]) \(([+-]?\d+\.5)\)", selection)
        if not m or float(m[2]) != (line if m[1] == "1" else -line):
            raise ValueError("spread sign")
        return kind, line, m[1] == "1"
    m = re.search(r"(plus|moins) de (-?\d+\.5)$", selection, re.IGNORECASE)
    if not m or float(m[2]) != line:
        raise ValueError("line")
    return kind, line, m[1].lower() == "plus"


def compare(main, props, games, preds, stats, now):
    history, names, _ = stats
    fixtures = {
        (g["home_team"], g["away_team"], kickoff(g)): g
        for g in games
        if kickoff(g) > now and not g["home_score"]
    }
    events = {}
    for r in main:
        h, a = map(team, r["match"].split(" vs. "))
        g = fixtures.get((h, a, datetime.fromisoformat(r["start_date"])))
        if g:
            events[r["event_id"], r["match"], r["source_observed_at"]] = g
    groups = defaultdict(list)
    counts = Counter()
    identifiers = Counter(r["odd_id"] for r in main + props)
    for r in main + props:
        counts["raw"] += 1
        try:
            if (
                r["odd_status"] != "0"
                or not r["odd_id"]
                or identifiers[r["odd_id"]] != 1
            ):
                raise ValueError()
            g = events[r["event_id"], r["match"], r["source_observed_at"]]
            gid = g["game_id"]
            kind, line, side = normalize(r)
            price = float(r["price"])
            if not isfinite(price) or price <= 1:
                raise ValueError()
            player = r.get("player", "")
            projection = None
            if player:
                club = r["short_name"].split("(")[-1].rstrip(")")
                if club not in (g["home_team"], g["away_team"]):
                    raise ValueError()
                ids = names[club, player.casefold()]
                if len(ids) != 1:
                    raise ValueError()
                past = [x[kind] for x in history[next(iter(ids))][-8:]]
                if len(past) < 5:
                    raise ValueError()
                projection = mean(past)
                p = (1 + sum(v > line for v in past)) / (2 + len(past))
            else:
                p = probability(preds[gid], kind, line)
            groups[gid, kind, player, line, r["source_observed_at"]].append(
                (side, price, p, projection)
            )
        except (ValueError, KeyError):
            counts["excluded"] += 1
    offers = []
    for (gid, kind, player, line, stamp), pair in groups.items():
        if len(pair) == 1 and player:
            counts["single"] += 1
        elif len(pair) != 2 or pair[0][0] == pair[1][0]:
            counts["unpaired"] += len(pair)
            continue
        overround = sum(1 / x[1] for x in pair)
        for side, price, p, projection in pair:
            model = p if side else 1 - p
            label = ("1", "2") if kind in ("moneyline", "spread") else ("+", "−")
            offers.append(
                dict(
                    game=gid,
                    market=kind,
                    player=player,
                    line=line,
                    side=label[not side],
                    projection=projection,
                    price=price,
                    model=model,
                    market_p=1 / price / overround if len(pair) == 2 else None,
                    fair=1 / model,
                    ev=model * price - 1,
                    stamp=stamp,
                    fresh=fresh_gp(now, stamp),
                )
            )
    counts["paired"] = len(offers) - counts["single"]
    return offers, counts


def paper(ledger, offers, games, now, allowed):
    """Only one virtual home moneyline per game. CLV needs a later pregame quote."""
    by_id = {g["game_id"]: g for g in games}
    quotes = {
        r["game"]: r
        for r in offers
        if r["market"] == "moneyline" and r["side"] == "1" and r["fresh"]
    }
    for gid, bet in ledger.items():
        if "profit" in bet or gid not in by_id:
            continue
        g = by_id[gid]
        start = kickoff(g)
        if (
            start > now
            and gid in quotes
            and 0 < (start - now).total_seconds() <= 1800
            and datetime.fromisoformat(quotes[gid]["stamp"])
            > datetime.fromisoformat(bet["opened"])
        ):
            bet.update(
                close=quotes[gid]["price"],
                close_at=quotes[gid]["stamp"],
                clv=bet["price"] / quotes[gid]["price"] - 1,
            )
        if (
            (now - start).total_seconds() >= 86400
            and g["home_score"]
            and g["away_score"]
        ):
            d = result(g, "moneyline", 0)
            bet.update(
                profit=10 * (bet["price"] - 1) if d > 0 else -10 if d < 0 else 0,
                settled=now.isoformat(),
            )
    bank = 500 + sum(b.get("profit", 0) for b in ledger.values())
    exposure = 10 * sum("profit" not in b for b in ledger.values())
    if allowed:
        for gid, q in sorted(quotes.items()):
            if (
                gid in allowed
                and gid not in ledger
                and q["ev"] >= 0.05
                and exposure + 10 <= min(bank, 50)
                and kickoff(by_id[gid]) > now
            ):
                ledger[gid] = dict(**q, opened=now.isoformat(), stake=10)
                exposure += 10
    return dict(bank=bank, exposure=exposure, ledger=ledger)
