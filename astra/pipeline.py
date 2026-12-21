"""Offline replay or public NFL refresh. No credentials, account or order endpoint."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen

from .markets import age, compare, paper
from .models import backtest, kickoff, players
from .view import render

GP = ["gp_main_nfl_latest.csv", "gp_native_nfl_latest.csv"]
BASE = "https://github.com/nflverse/nflverse-data/releases/download/"


def read(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def dump(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=1))
    tmp.replace(path)


def archive(root, name, data):
    digest = hashlib.sha256(data).hexdigest()
    target = root / "history" / name / (digest + ".gz")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if gzip.decompress(target.read_bytes()) != data:
            raise ValueError("archive integrity")
    else:
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(data, compresslevel=3, mtime=0))
        tmp.replace(target)
    return digest


def sources(year):
    urls = {
        "games.csv": "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
    }
    for season in range(2024, year + 1):
        urls[f"player{season}.csv"] = (
            BASE + f"stats_player/stats_player_week_{season}.csv"
        )
    urls[f"injuries{year}.csv"] = BASE + f"injuries/injuries_{year}.csv"
    return urls


def context(games, injuries, now):
    reports = {
        (r["team"], r["season"], r["week"]): []
        for r in injuries
        if r["game_type"] == "REG"
    }
    for r in injuries:
        if r["game_type"] == "REG" and r["report_status"]:
            reports[r["team"], r["season"], r["week"]].append(
                r["full_name"] + " · " + r["report_status"]
            )
    return [
        dict(
            game=g["game_id"],
            start=kickoff(g).isoformat(),
            roof=g["roof"],
            rest=[g["home_rest"], g["away_rest"]],
            injuries={
                g[k]: reports.get((g[k], g["season"], g["week"]))
                for k in ("home_team", "away_team")
            },
        )
        for g in games
        if now < kickoff(g) < now + timedelta(days=7)
    ]


def collect(root, poly, now, offline):
    src = root / "source"
    src.mkdir(parents=True, exist_ok=True)
    year = now.year - int(now.month < 3)
    data = {}
    hashes = {}
    alerts = []
    for name, url in sources(year).items():
        path = src / name
        try:
            if offline:
                raw = path.read_bytes()
            else:
                with urlopen(url, timeout=60) as f:
                    raw = f.read()
            rows = read(raw)
            if not rows or "season" not in rows[0]:
                raise ValueError(name)
            if not offline:
                path.write_bytes(raw)
            data[name] = rows
            hashes[name] = archive(root, name, raw)
        except (OSError, ValueError):
            if name == "games.csv":
                raise
            alerts.append(name + " indisponible")
    manifest = json.loads(Path("output/gp_nfl_manifest.json").read_text())["files"]
    for name in GP + [
        "pinnacle_nfl_board.csv",
        "pinnacle_nfl_metadata.json",
        "gp_nfl_manifest.json",
    ]:
        raw = (Path("output") / name).read_bytes()
        hashes[name] = archive(root, name, raw)
        if name in GP and hashes[name] != manifest.get(name):
            raise ValueError("GP manifest " + name)
        if name.endswith(".csv"):
            data[name] = read(raw)
    quotes = []
    if poly and poly.exists() and poly.stat().st_size:
        quotes = [r for r in read(poly.read_bytes()) if r["league"] == "nfl"]
        if quotes:
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=quotes[0])
            writer.writeheader()
            writer.writerows(quotes)
            hashes["polymarket.csv"] = archive(
                root, "polymarket.csv", buf.getvalue().encode()
            )
    valid = [
        r
        for r in quotes
        if r["status"] == "OK"
        and r["reference_status"] == "OK"
        and 0 <= age(now, r["observed_at_utc"]) <= 45
        and datetime.fromisoformat(r["kickoff_utc"]) > now
    ]
    if not valid:
        alerts.append("Polymarket · aucun carnet NFL frais et vérifié")
    return data, hashes, alerts, valid


def benchmark_games(pin, main, games):
    from .markets import team

    fixtures = {
        (g["home_team"], g["away_team"], kickoff(g)): g["game_id"] for g in games
    }
    sides = {}
    for r in pin:
        if (
            r["market_type"] == "moneyline"
            and r["analysis_status"] == "AVAILABLE_AT_COLLECTION"
            and r["price_status"] == "VALID"
            and r["mapping_status"] == "MAPPED"
            and r["bookmaker"] == "pinnacle"
        ):
            key = (
                datetime.fromisoformat(r["start_time"]),
                tuple(t.split()[-1] for t in r["match"].split(" vs ")),
            )
            sides.setdefault(key, []).append(r["outcome_name"])
    allowed = set()
    for r in main:
        if r["market_type"] != "moneyline":
            continue
        start = datetime.fromisoformat(r["start_date"])
        teams = r["match"].split(" vs. ")
        gid = fixtures.get((*map(team, teams), start))
        if gid and sorted(
            sides.get((start, tuple(t.split()[-1] for t in teams)), [])
        ) == ["1", "2"]:
            allowed.add(gid)
    return allowed


def run(root, poly=None, offline=False):
    (root / "runs").mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    data, hashes, alerts, books = collect(root, poly, now, offline)
    pin = data["pinnacle_nfl_board.csv"]
    pin_age = max(age(now, r["observed_at"]) for r in pin) if pin else None
    ok = bool(pin) and all(0 <= age(now, r["observed_at"]) <= 45 for r in pin)
    if not ok:
        alerts.append("Pinnacle · indisponible ou > 45 min")
    games = [
        g
        for g in data["games.csv"]
        if g["game_type"] == "REG" and int(g["season"]) >= 2022 and g["gametime"]
    ]
    if len({g["game_id"] for g in games}) != len(games):
        raise ValueError("duplicate fixture")
    cutoff = now - timedelta(hours=24)
    preds, rows, scores, simulation = backtest(games, cutoff)
    completed = {
        g["game_id"]
        for g in games
        if g["home_score"] and g["away_score"] and kickoff(g) < cutoff
    }
    stats = players(
        [r for k, v in data.items() if k.startswith("player") for r in v], completed
    )
    offers, counts = compare(*(data[k] for k in GP), games, preds, stats, now)
    if not any(r["fresh"] for r in offers):
        alerts.append("Golden Palace · aucune paire fraîche")
    ledger = root / "ledger.json"
    previous = root / "status.json"
    gap = None
    prior = {}
    if previous.exists():
        prior = json.loads(previous.read_text())
        gap = age(now, prior["asof"])
        if gap > 60:
            alerts.append("Intervalle > 60 min")
    allowed = benchmark_games(pin, data[GP[0]], games) if ok and not offline else set()
    live = paper(
        json.loads(ledger.read_text()) if ledger.exists() else {},
        offers,
        games,
        now,
        allowed,
    )
    if offline:
        alerts.append("Rejeu local · registre inchangé")
    report = dict(
        gp_age=max(age(now, r["source_observed_at"]) for r in data[GP[0]]),
        asof=now.isoformat(),
        hashes=hashes,
        alerts=alerts,
        gap=gap,
        pin_age=pin_age,
        coverage=counts,
        markets=Counter(r["market"] for r in offers),
        scores=scores,
        players=stats[2],
        simulation=simulation,
        paper=live,
        context=context(
            games,
            next((v for k, v in data.items() if k.startswith("injuries")), []),
            now,
        ),
        books=len(books),
    )
    old = {g["game"]: g["injuries"] for g in prior.get("context", [])}
    report["updates"] = [
        f"{game['game']} · {club} · {status}"
        for game in report["context"]
        for club, statuses in game["injuries"].items()
        if old.get(game["game"], {}).get(club) is not None
        for status in statuses or []
        if status not in old[game["game"]][club]
    ]
    # Historical weather observations are diagnostic only.
    report["weather"] = {
        g["game_id"]: {"temp_f": g["temp"], "wind_mph": g["wind"]}
        for g in games
        if g["game_id"] in completed and g["temp"] and g["wind"]
    }
    page = render(report, offers, books)
    dump(root / "backtest.json", rows)
    dump(root / "markets.json", offers)
    if not offline:
        dump(ledger, live["ledger"])
    dump(previous, report)
    dump(
        root / "runs" / (now.strftime("%Y%m%dT%H%M%S%f") + ".json"),
        dict(asof=report["asof"], hashes=hashes, alerts=alerts, coverage=counts),
    )
    (root / "index.html").write_text(page)
    print(counts, report["markets"], alerts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".astra"))
    parser.add_argument("--poly", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    run(args.root, args.poly, args.offline)


if __name__ == "__main__":
    main()
