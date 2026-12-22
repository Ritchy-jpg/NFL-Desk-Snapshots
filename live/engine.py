"""Chronological, paper-only V2 observations. No network or training here."""

from collections import Counter, defaultdict
from datetime import timedelta
from math import isfinite, log
from statistics import mean

from astra.markets import TYPES, normalize, team
from astra.models import kickoff, result
from astra.pipeline import GP

from .inference import PRIORITY, TEAMS, predict
from .sources import stamp

BANK = 500
UNIT = 10
COST = 0.1
KINDS = tuple(dict.fromkeys((*PRIORITY, *TEAMS, *TYPES.values())))
MAIN = {"219": "moneyline", "223": "spread", "225": "total"}


def initial(digest):
    return dict(
        model=digest,
        primary={},
        closes={},
        settled={},
        suspended=[],
        last=None,
        head=None,
        sequence=0,
        starts={},
    )


def offers(d, m, at, state):
    games = d["games"]
    fixtures = {
        (g["home_team"], g["away_team"], kickoff(g)): gid
        for gid, g in games.items()
        if not g["home_score"] and not g["away_score"] and kickoff(g) > at
    }
    main, props = (d["gp"].get(k, []) for k in GP)
    ids = Counter(r.get("odd_id") for r in main + props)
    groups = defaultdict(list)
    events = defaultdict(set)
    rejected = Counter()
    for r in main:
        try:
            h, a = map(team, r["match"].split(" vs. "))
            gid = fixtures[h, a, stamp(r["start_date"])]
            events[r["event_id"], r["match"], r["source_observed_at"]].add(gid)
        except (KeyError, ValueError, TypeError, IndexError):
            continue
    for r in main + props:
        try:
            if not r["odd_id"] or ids[r["odd_id"]] != 1 or r["odd_status"] != "0":
                raise ValueError()
            ts = r["source_observed_at"]
            (gid,) = events[r["event_id"], r["match"], ts]
            start = kickoff(games[gid])
            if (
                not ts
                or stamp(ts) > at
                or start <= at + timedelta(seconds=30)
                or gid in state["suspended"]
            ):
                raise ValueError()
            kind, line, side = normalize(r)
            player = r.get("player", "")
            price = float(r["price"])
            if not isfinite(price) or price <= 1:
                raise ValueError()
            if "prolong" not in (r.get("market_name") or r.get("market", "")).lower():
                raise ValueError()
            if kind != (TYPES if player else MAIN)[r["market_type_id"]]:
                raise ValueError()
            club = pid = ""
            if player:
                club = r["short_name"].split("(")[-1].rstrip(")")
                if r["short_name"] != f"{player} ({club})" or not r[
                    "selection"
                ].startswith(r["short_name"] + " "):
                    raise ValueError()
                if club not in (games[gid]["home_team"], games[gid]["away_team"]):
                    raise ValueError()
                pid = m["names"][club + "|" + player.casefold()]
                saved = m["players"][pid]
                x = dict(
                    saved["values"],
                    gap_days=(start - stamp(saved["last"])).total_seconds() / 86400,
                    changed_team=float(saved["team"] != club),
                )
                if (x.get(m["usage"][kind] + "_8") or 0) <= 0 or x.get(
                    kind + "_opp"
                ) is None:
                    raise ValueError()
            else:
                x = m["teams"][gid][kind]
            groups[gid, kind, pid, line, ts, player, club].append(
                (
                    side,
                    price,
                    r["odd_id"],
                    x,
                    r.get("child_market_id") or r["market_id"],
                    r["event_id"],
                )
            )
        except (IndexError, TypeError, ValueError, KeyError):
            rejected["unmatched_or_invalid"] += 1
    rows = []
    for (gid, k, pid, line, ts, player, club), pair in sorted(groups.items()):
        if len(set(p[0] for p in pair)) != len(pair) or len({p[4:] for p in pair}) != 1:
            rejected["ambiguous"] += len(pair)
            continue
        prices = {p[0]: p[1] for p in pair}
        a, b = prices.get(True), prices.get(False)
        fair = b / (a + b) if a and b and 1 / a + 1 / b >= 1 else None
        probs, values = predict(m["models"], k, pair[0][3], line, fair)
        start = kickoff(games[gid])
        lead = (start - at).total_seconds()
        age = (at - stamp(ts)).total_seconds()
        reason = (
            "STALE"
            if age > 300
            else "NO_PAIR"
            if fair is None
            else "EARLY"
            if lead > 86400 or (start - stamp(ts)).total_seconds() > 86400
            else "LATE"
            if lead < 600
            else "ALTERNATE"
        )
        p = probs.get("hybrid", probs["ridge"])
        side = max(prices, key=lambda s: prices[s] * (p if s else 1 - p))
        prob = p if side else 1 - p
        price = prices[side]
        rows.append(
            dict(
                key="|".join((gid, k, pid)),
                gid=gid,
                week=games[gid]["week"],
                start=start.isoformat(),
                market=k,
                player=player,
                club=club,
                pid=pid,
                line=line,
                source=ts,
                at=at.isoformat(),
                event=pair[0][5],
                contract=pair[0][4],
                ids={str(x[0]): x[2] for x in pair},
                yes=a,
                no=b,
                probabilities=probs,
                projections=values,
                market_p=fair,
                positive=side,
                price=price,
                p=prob,
                our_fair=1 / prob,
                ev=prob * price - 1 - COST / UNIT,
                action="PASS",
                reason=reason,
            )
        )
    return rows, dict(rejected)


def account(s):
    balance = BANK + sum(v["profit"] for v in s["settled"].values())
    exposure = sum(
        UNIT + COST
        for key, r in s["primary"].items()
        if r["action"] == "PAPER" and key not in s["settled"]
    )
    return round(balance, 2), round(exposure, 2)


def decide(s, rows, ctx, at):
    primary = s["primary"]
    positions = [r for r in primary.values() if r["action"] == "PAPER"]
    balance, reserved = account(s)
    candidates = {}
    for r in rows:
        key = r["key"]
        if key in primary:
            old = primary[key]
            if (
                r["reason"] in ("LATE", "ALTERNATE")
                and old["line"] == r["line"]
                and old["club"] == r["club"]
                and old["event"] == r["event"]
                and old["start"] == r["start"]
                and stamp(r["source"]) >= stamp(old["start"]) - timedelta(minutes=30)
                and stamp(r["source"])
                > max(stamp(old["at"]), stamp(s["closes"].get(key, old)["source"]))
            ):
                price = r["yes" if old["positive"] else "no"]
                s["closes"][key] = dict(
                    source=r["source"],
                    at=at.isoformat(),
                    price=price,
                    clv=old["price"] / price - 1,
                )
            if r["reason"] == "ALTERNATE":
                r["reason"] = "LOCKED"
        elif r["reason"] == "ALTERNATE":
            rank = (abs(0.5 - r["market_p"]), r["line"], r["source"], r["event"])
            if key not in candidates or rank < candidates[key][0]:
                candidates[key] = rank, r
    for _, r in sorted(candidates.values(), key=lambda x: (-x[1]["ev"], x[1]["key"])):
        gid = r["gid"]
        pid = r["pid"]
        c = ctx.get(gid, {})
        if r["market"] not in PRIORITY:
            reason = "CONTROL"
        elif pid and (
            pid in c.get("ina", {})
            or pid in c.get("official", {})
            or c.get("injuries", {}).get(pid, "").lower() in ("out", "doubtful")
        ):
            reason = "UNAVAILABLE"
        elif r["ev"] < 0.05:
            reason = "EDGE"
        elif any(b["gid"] == gid for b in positions):
            reason = "GAME_LIMIT"
        elif sum(b["week"] == r["week"] for b in positions) >= 5:
            reason = "WEEK_LIMIT"
        elif balance - reserved < UNIT + COST:
            reason = "CAPITAL"
        else:
            reason = "SIGNAL"
            r["action"] = "PAPER"
            positions.append(r)
            reserved += UNIT + COST
        r.update(reason=reason, primary=True)
        primary[r["key"]] = r.copy()


def settle(s, d, at):
    stats = defaultdict(list)
    for r in d["stats"]:
        stats[r.get("game_id"), r.get("player_id"), r.get("team")].append(r)
    for key, r in s["primary"].items():
        gid = r["gid"]
        g = d["games"].get(gid)
        if (
            not g
            or key in s["settled"]
            or gid in s["suspended"]
            or at - kickoff(g) < timedelta(hours=24)
            or not g["home_score"]
            or not g["away_score"]
        ):
            continue
        evidence = dict(home=g["home_score"], away=g["away_score"])
        try:
            if r["pid"]:
                (row,) = stats[gid, r["pid"], r["club"]]
                fields = (
                    ["rushing_tds", "receiving_tds", "special_teams_tds"]
                    if r["market"] == "touchdowns"
                    else [r["market"]]
                )
                if not all(float(row[k]).is_integer() for k in fields):
                    continue
                evidence.update({k: int(float(row[k])) for k in fields})
                delta = sum(evidence[k] for k in fields) - r["line"]
            else:
                delta = result(g, r["market"], r["line"])
        except (ValueError, TypeError, KeyError, OverflowError):
            continue
        profit = 0
        if r["action"] == "PAPER" and delta:
            profit = round(
                UNIT * ((r["price"] - 1) if (delta > 0) == r["positive"] else -1)
                - COST,
                2,
            )
        s["settled"][key] = dict(
            at=at.isoformat(),
            y=int(delta > 0) if delta else None,
            evidence=evidence,
            profit=profit,
        )


def cycle(s, d, m, at):
    if s["last"] and stamp(s["last"]) >= at:
        raise ValueError("clock rollback")
    for gid, g in d["games"].items():
        start = kickoff(g).isoformat()
        if s["starts"].setdefault(gid, start) != start and gid not in s["suspended"]:
            # Flex scheduling can change an untraded fixture before the first
            # primary observation. Never reopen an elapsed or committed game.
            if stamp(s["starts"][gid]) <= at or any(
                r["gid"] == gid for r in s["primary"].values()
            ):
                s["suspended"].append(gid)
            else:
                s["starts"][gid] = start
    if s["suspended"]:
        d["alerts"].append("Horaire modifié · suspension " + ", ".join(s["suspended"]))
    settle(s, d, at)
    overdue = sum(
        key not in s["settled"] and at - stamp(r["start"]) >= timedelta(days=1)
        for key, r in s["primary"].items()
    )
    if overdue:
        d["alerts"].append(f"Règlements en attente de preuve · {overdue}")
    rows, rejected = offers(d, m, at, s)
    decide(s, rows, d["context"], at)
    if s["last"] and at - stamp(s["last"]) > timedelta(minutes=45):
        d["alerts"].append("Intervalle entre exécutions supérieur à 45 min")
    if not any(r["reason"] != "STALE" for r in rows):
        d["alerts"].append("GP · aucune ligne exploitable de moins de 5 min")
    s["last"] = at.isoformat()
    s["sequence"] += 1
    return rows, rejected


def scores(pairs):
    bins = defaultdict(list)
    for p, y in pairs:
        bins[int(10 * p)].append((p, y))
    calibration = [
        dict(n=len(v), p=mean(p for p, y in v), y=mean(y for p, y in v))
        for _, v in sorted(bins.items())
    ]
    n = len(pairs)
    return dict(
        n=n,
        calibration=calibration,
        brier=mean((p - y) ** 2 for p, y in pairs) if n else None,
        loss=mean(-log(p if y else 1 - p) for p, y in pairs) if n else None,
        ece=sum(c["n"] * abs(c["p"] - c["y"]) for c in calibration) / n if n else None,
    )


def metrics(s, kind=None):
    rows = {
        k: r for k, r in s["primary"].items() if kind is None or r["market"] == kind
    }
    outcomes = {k: o for k, o in s["settled"].items() if k in rows}
    pairs = [(rows[k], o["y"]) for k, o in outcomes.items() if o["y"] is not None]
    paper = [k for k in rows if rows[k]["action"] == "PAPER"]
    closes = [s["closes"][k]["clv"] for k in paper if k in s["closes"]]
    pnl = defaultdict(float)
    stakes = 0
    for k in paper:
        if k in outcomes:
            o = outcomes[k]
            if o["y"] is not None:
                stakes += UNIT
            pnl[o["at"]] += o["profit"]
    curve = [BANK]
    peak = BANK
    dd = 0
    for t, v in sorted(pnl.items()):
        curve.append(round(curve[-1] + v, 2))
        peak = max(peak, curve[-1])
        dd = max(dd, 1 - curve[-1] / peak)
    return dict(
        market=kind,
        decisions=len(rows),
        games=len({r["gid"] for r in rows.values()}),
        positions=len(paper),
        resolved=len(outcomes),
        curve=curve,
        roi=(curve[-1] - BANK) / stakes if stakes else None,
        dd=dd if stakes else None,
        clv=mean(closes) if closes else None,
        clv_n=len(closes),
        reference=scores([(r["market_p"], y) for r, y in pairs]),
        **scores([(r["probabilities"]["hybrid"], y) for r, y in pairs]),
    )
