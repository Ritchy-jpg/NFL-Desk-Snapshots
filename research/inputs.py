"""Public inputs, pinned Git history and reproducible, content-checked downloads."""

import csv
import hashlib
import io
import json
import subprocess
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from urllib.request import urlopen

from astra.markets import normalize, team
from astra.models import MARKETS, kickoff

ROOT = Path(".astra/v2")
RAW = ROOT / "raw"
REV = "69527da65b90aae2ad9ab8cc52180fc4ce31045c"
LOCK = Path(__file__).with_name("sources.json")
END = (2026, 14)


def sources():
    base = "https://github.com/nflverse/nflverse-data/releases/download/"
    files = ["players/players.parquet"]
    for y in range(2015, 2027):
        files.append(f"pbp/play_by_play_{y}.parquet")
        if y >= 2018:
            files.extend(
                [
                    f"stats_player/stats_player_week_{y}.csv",
                    f"snap_counts/snap_counts_{y}.csv",
                    f"injuries/injuries_{y}.csv",
                ]
            )
    return {
        "games.csv": "https://raw.githubusercontent.com/nflverse/nfldata/8aeb12d8e6940f56501c8bb802166791d80c5395/data/games.csv",
        **{Path(k).name: base + k for k in files},
    }


def verify():
    hashes = json.loads(LOCK.read_text())
    for name, url in sources().items():
        target = RAW / name
        if not target.exists():
            RAW.mkdir(parents=True, exist_ok=True)
            with urlopen(url, timeout=120) as response:
                raw = response.read()
            if hashlib.sha256(raw).hexdigest() != hashes[name]:
                raise ValueError(
                    f"Upstream revision changed. Restore locked input: {name}"
                )
            target.write_bytes(raw)
        if hashlib.sha256(target.read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f"Input mismatch: {target}")


def games():
    with (RAW / "games.csv").open() as f:
        rows = [
            g
            for g in csv.DictReader(f)
            if g["game_type"] == "REG"
            and int(g["season"]) >= 2015
            and (int(g["season"]), int(g["week"])) <= END
            and g["gametime"]
            and g["home_score"]
            and g["away_score"]
        ]
    for g in rows:
        for k in ("home_team", "away_team"):
            g[k] = {"OAK": "LV", "STL": "LA", "SD": "LAC"}.get(g[k], g[k])
    if len({g["game_id"] for g in rows}) != len(rows):
        raise ValueError("duplicate game")
    return sorted(rows, key=kickoff)


def git(*args):
    return subprocess.check_output(["git", *args])


def usable(observed, published, start):
    return (
        observed.tzinfo is not None
        and timedelta(0) <= published - observed <= timedelta(minutes=5)
        and start - timedelta(hours=24)
        <= observed
        <= published
        <= start - timedelta(minutes=10)
    )


def choose(rows):
    """Choose one contract per player/statistic without ever looking up outcomes."""
    by_line = defaultdict(list)
    for row in rows:
        by_line[row["line"]].append(row)
    candidates = []
    for line, offers in by_line.items():
        sides = {o["side"]: o for o in offers}
        if len(offers) != len(sides) or True not in sides:
            continue
        pos = sides[True]
        neg = sides.get(False)
        if neg:
            a, b = pos["price"], neg["price"]
            if 1 / a + 1 / b < 1 - 1e-8:
                continue
            candidates.append(
                (
                    (0, abs(b / (a + b) - 0.5), line),
                    dict(pos, other=b, other_id=neg["odd_id"]),
                )
            )
        elif pos["kind"] not in MARKETS:
            candidates.append(
                (
                    (1, abs(1 / pos["price"] - 0.5), line),
                    dict(pos, other=None, other_id=None),
                )
            )
    return min(candidates, key=lambda x: x[0])[1] if candidates else None


def snapshots(fixtures):
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Full history required")
    idx = {(g["home_team"], g["away_team"], kickoff(g)): g["game_id"] for g in fixtures}
    main, props = ["output/gp_" + s + "_nfl_latest.csv" for s in ("main", "native")]
    log = git(
        "log",
        "--format=%H %ct",
        "--since=2026-09-01T00:00:00Z",
        "--diff-filter=AM",
        REV,
        "--",
        main,
    ).decode()
    latest = {}
    counts = Counter()
    for entry in log.splitlines():
        rev, stamp = entry.split()
        published = datetime.fromtimestamp(int(stamp), UTC)
        counts["commits"] += 1
        data = git("show", rev + ":" + main)
        if b"source_observed_at" not in data[:200]:
            counts["unclocked"] += 1
            continue

        def read(raw):
            return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))

        primary = read(data)
        events = {}
        for r in primary:
            if r["market_type"] != "moneyline":
                continue
            start = datetime.fromisoformat(r["start_date"])
            obs = datetime.fromisoformat(r["source_observed_at"])
            if not usable(obs, published, start):
                continue
            gid = idx.get((*map(team, r["match"].split(" vs. ")), start))
            if gid:
                events[r["event_id"], r["match"], r["source_observed_at"]] = gid
        if not events:
            continue
        raw_props = git("show", rev + ":" + props)
        rows = primary + read(raw_props)
        ids = Counter(r["odd_id"] for r in rows)
        groups = defaultdict(list)
        for r in rows:
            key = r["event_id"], r["match"], r.get("source_observed_at")
            if (
                key not in events
                or r["odd_status"] != "0"
                or not r["odd_id"]
                or ids[r["odd_id"]] != 1
            ):
                continue
            try:
                kind, line, side = normalize(r)
                price = float(r["price"])
                if not isfinite(price) or price <= 1:
                    continue
                if kind in MARKETS and "prolong" not in r["market_name"].lower():
                    continue
            except (KeyError, ValueError):
                continue
            player = r.get("player", "").casefold()
            club = r.get("short_name", "").split("(")[-1].rstrip(")")
            club = {"ARZ": "ARI", "LAR": "LA"}.get(club, club)
            if kind not in MARKETS and (
                not player or club not in list(map(team, r["match"].split(" vs. ")))
            ):
                continue
            gid = events[key]
            groups[gid, kind, player, club, key[-1]].append(
                dict(
                    gid=gid,
                    kind=kind,
                    line=line,
                    side=side,
                    price=price,
                    player=player,
                    club=club,
                    stamp=key[-1],
                    published=published.isoformat(),
                    commit=rev,
                    odd_id=r["odd_id"],
                )
            )
        for key, group in groups.items():
            q = choose(group)
            if q and (key[:-1] not in latest or q["stamp"] > latest[key[:-1]]["stamp"]):
                latest[key[:-1]] = q
    counts["contracts"] = len(latest)
    return list(latest.values()), dict(counts)


if __name__ == "__main__":
    verify()
    quotes, coverage = snapshots(games())
    print(coverage, Counter((q["kind"], bool(q["other"])) for q in quotes))
    (ROOT / "offers.json").write_text(
        json.dumps(dict(quotes=quotes, coverage=coverage))
    )
