"""Reconcile timestamped, paired prop snapshots with later NFL weekly outcomes."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path

from .markets import normalize, team
from .models import STATS, audit, kickoff
from .pipeline import dump, read


def replay(root):
    games = {
        g["game_id"]: g
        for g in read((root / "source/games.csv").read_bytes())
        if g["game_type"] == "REG"
        and g["gametime"]
        and g["home_score"]
        and g["away_score"]
    }
    times = {k: kickoff(g) for k, g in games.items()}
    fixtures = defaultdict(list)
    for k, g in games.items():
        fixtures[g["home_team"], g["away_team"]].append(k)
    history = defaultdict(list)
    actual = {}
    identity = defaultdict(list)
    for f in sorted((root / "source").glob("player*.csv")):
        for r in read(f.read_bytes()):
            gid = r["game_id"]
            pid = r["player_id"]
            if (
                gid not in times
                or not pid
                or r["position"] not in ("QB", "RB", "WR", "TE", "FB")
            ):
                continue
            if (gid, pid) in actual:
                raise ValueError("duplicate stats")
            actual[gid, pid] = r
            identity[r["team"], r["player_display_name"].casefold()].append(
                (times[gid], pid)
            )
            history[pid].append((times[gid], r))
    groups = defaultdict(list)
    counts = Counter()
    for path in sorted(Path("output").glob("*_gp_native_nfl.csv")):
        with path.open() as f:
            if "source_observed_at" not in f.readline():
                counts["no_time"] += 1
                continue
        counts["files"] += 1
        for r in read(path.read_bytes()):
            try:
                if r["odd_status"] != "0":
                    continue
                kind, line, side = normalize(r)
                if kind not in STATS or kind == "touchdowns":
                    continue
                stamp = datetime.fromisoformat(r["source_observed_at"])
                if stamp.tzinfo is None:
                    continue
                teams = tuple(map(team, r["match"].split(" vs. ")))
                matches = [
                    gid
                    for gid in fixtures[teams]
                    if timedelta(0) < times[gid] - stamp <= timedelta(days=7)
                ]
                club = r["short_name"].split("(")[-1].rstrip(")")
                if club not in teams or len(matches) != 1:
                    continue
                ids = {
                    pid
                    for t, pid in identity[club, r["player"].casefold()]
                    if t + timedelta(hours=48) < stamp
                }
                price = float(r["price"])
                if len(ids) != 1 or not isfinite(price) or price <= 1:
                    continue
                groups[stamp, matches[0], next(iter(ids)), kind, line].append(
                    (side, price)
                )
            except (ValueError, KeyError):
                continue
    rows = []
    seen = set()
    for (stamp, gid, pid, kind, line), pair in sorted(groups.items()):
        key = gid, pid, kind, line
        if key in seen or len(pair) != 2 or pair[0][0] == pair[1][0]:
            continue
        seen.add(key)
        past = [
            float(r[kind])
            for t, r in sorted(history[pid], key=lambda x: x[0])
            if t + timedelta(hours=48) < stamp and r[kind] != ""
        ][-8:]
        if len(past) < 5:
            continue
        if (gid, pid) not in actual or not actual[gid, pid][kind]:
            counts["no_result"] += 1
            continue
        p = (1 + sum(v > line for v in past)) / (2 + len(past))
        a, b = dict(pair)[True], dict(pair)[False]
        rows.append(
            dict(
                game=gid,
                player=pid,
                market=kind,
                line=line,
                stamp=stamp.isoformat(),
                model=p,
                market_p=b / (a + b),
                win=int(float(actual[gid, pid][kind]) > line),
            )
        )
    scores = {
        k: {
            m: audit([r for r in rows if r["market"] == k], m)
            for m in ["model", "market_p"]
        }
        for k in STATS
    }
    dump(root / "prop_results.json", rows)
    dump(root / "prop_scores.json", dict(coverage=counts, scores=scores))
    print(counts, {k: v["model"]["n"] for k, v in scores.items()})


if __name__ == "__main__":
    replay(Path(".astra"))
