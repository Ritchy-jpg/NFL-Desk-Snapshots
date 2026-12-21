"""Public NFL observations only. No account, secret or transaction interface."""

import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from statistics import mean
from urllib.request import Request, urlopen

from astra.models import kickoff
from astra.pipeline import GP, archive, fresh_book, pin_health

from .inference import HERE

BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
URLS = {
    "calendar": "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv",
    "stats": BASE + "stats_player/stats_player_week_2026.csv",
    "injury": BASE + "injuries/injuries_2026.csv",
    "roster": BASE + "weekly_rosters/roster_weekly_2026.csv",
    "snaps": BASE + "snap_counts/snap_counts_2026.csv",
}
NFL = "https://www.nfl.com/inactives/"
LOCATIONS = json.loads((HERE / "locations.json").read_text())
NWS = "https://api.weather.gov"


def now():
    return datetime.now(UTC)


def stamp(t):
    dt = datetime.fromisoformat(t)
    if not dt.tzinfo:
        raise ValueError("UTC offset required")
    return dt.astimezone(UTC)


def fetch(url):
    req = Request(
        url,
        headers={
            "User-Agent": "ASTRA NFL research (github.com/Ritchy-jpg/NFL-Desk-Snapshots)"
        },
    )
    with urlopen(req, timeout=12) as res:
        data = res.read(32000001)
    if len(data) > 32000000:
        raise ValueError("response too large")
    return data


def csv_rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def forecast(game, at, load=fetch):
    start = kickoff(game)
    lat, lon = LOCATIONS[game["home_team"]]
    url = f"{NWS}/points/{lat},{lon}"
    location = json.loads(load(url))["properties"]
    target = location["forecastHourly"]
    if not re.fullmatch(
        r"https://api\.weather\.gov/gridpoints/[A-Z]{3}/[0-9]+,[0-9]+/forecast/hourly",
        target,
    ):
        raise ValueError("NWS forecast URL")
    f = json.loads(load(target))["properties"]
    updated = stamp(f["updateTime"])
    if not timedelta(0) <= at - updated <= timedelta(hours=12):
        raise ValueError("forecast age")
    period = next(
        p for p in f["periods"] if stamp(p["startTime"]) <= start < stamp(p["endTime"])
    )
    return dict(
        url=target,
        issued=updated.isoformat(),
        temperature=period["temperature"],
        unit=period["temperatureUnit"],
        wind=period["windSpeed"],
        text=period["shortForecast"],
    )


class InactivePage(HTMLParser):
    """Only accept player links on an explicitly dated NFL week page."""

    def __init__(self):
        super().__init__()
        self.text = []
        self.anchor = None
        self.names = set()
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "a" and re.fullmatch(
            r"(?:https://www.nfl.com)?/players/[a-z0-9-]+/?",
            dict(attrs).get("href") or "",
        ):
            self.anchor = []

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data.strip())
            if self.anchor is not None:
                self.anchor.append(data.strip())

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag == "a" and self.anchor is not None:
            self.names.add(" ".join(self.anchor).strip().casefold())
            self.anchor = None


def official_names(raw, week):
    page = InactivePage()
    page.feed(raw.decode())
    label = " ".join(" ".join(page.text).split())
    # Ambiguous menus, undated listings or dynamic HTML never prove absence.
    if not re.search(
        rf"\b2026\b.{{0,40}}\bWeek {week}\b.{{0,30}}\bInactives\b", label, re.I
    ):
        return set()
    return page.names


def context(games, inputs, at, load=fetch):
    result = {}
    errors = []
    roster = defaultdict(dict)
    injury = defaultdict(dict)
    for r in inputs.get("roster", []):
        if r["game_type"] == "REG" and r["season"] == "2026":
            roster[r["team"], r["week"]][r["gsis_id"]] = r
    for r in inputs.get("injury", []):
        if r["game_type"] == "REG" and r["season"] == "2026" and r["report_status"]:
            injury[r["team"], r["week"]][r["gsis_id"]] = r["report_status"]
    stats = defaultdict(list)
    for r in inputs.get("stats", []):
        if r["game_id"] in games and kickoff(games[r["game_id"]]) >= at:
            continue
        if r["season_type"] == "REG" and r["season"] == "2026":
            stats[r["team"], r["player_id"]].append(r)
    snaps = {
        (r["game_id"], r["pfr_player_id"]): r["offense_pct"]
        for r in inputs.get("snaps", [])
        if r["game_type"] == "REG"
    }
    near = {
        gid: g for gid, g in games.items() if at < kickoff(g) <= at + timedelta(days=7)
    }
    direct = {}
    for week in {
        g["week"] for g in near.values() if kickoff(g) - at <= timedelta(hours=2)
    }:
        try:
            direct[week] = official_names(load(NFL), week)
        except (OSError, ValueError):
            direct[week] = set()
        if not direct[week]:
            errors.append("NFL.com · liste officielle non confirmée")
    for gid, g in near.items():
        week = g["week"]
        c = dict(injuries={}, ina={}, official={}, roles={}, teams=[], roof=g["roof"])
        for club in [g["home_team"], g["away_team"]]:
            team_roster = roster[club, week]
            c["injuries"].update(injury[club, week])
            if team_roster:
                c["teams"].append(club)
            for pid, r in team_roster.items():
                if r["status"] == "INA":
                    c["ina"][pid] = r["full_name"]
                    if r["full_name"].casefold() in direct.get(week, set()):
                        c["official"][pid] = r["full_name"]
            for (team, pid), samples in stats.items():
                if team != club:
                    continue
                past = sorted(
                    [r for r in samples if int(r["week"]) < int(week)],
                    key=lambda r: int(r["week"]),
                )
                if len(past) < 4 or past[-1]["position"] not in (
                    "QB",
                    "RB",
                    "FB",
                    "WR",
                    "TE",
                ):
                    continue
                last = past[-1]
                previous = past[-4:-1]
                role = {"through": last["week"], "name": last["player_display_name"]}
                for key in ("targets", "carries", "attempts"):
                    if all(r[key] for r in past[-4:]):
                        role[key] = round(
                            float(last[key]) - mean(float(r[key]) for r in previous), 2
                        )
                pfr = next(
                    (
                        roster[team, str(n)][pid]["pfr_id"]
                        for n in range(int(week), 0, -1)
                        if pid in roster[team, str(n)]
                    ),
                    None,
                )
                v = [snaps.get((r["game_id"], pfr)) for r in past[-4:]]
                if all(v):
                    role["snap_pp"] = round(
                        (float(v[-1]) - mean(map(float, v[:3]))) * 100, 1
                    )
                c["roles"][pid] = role
        result[gid] = c

    def weather(item):
        gid, g = item
        if (
            g["roof"] == "dome"
            or g["location"] != "Home"
            or kickoff(g) - at > timedelta(hours=72)
        ):
            return
        try:
            result[gid]["weather"] = forecast(g, at, load)
        except (KeyError, ValueError, TypeError, OSError, StopIteration):
            errors.append(f"Météo NWS · {gid} indisponible")

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(weather, near.items()))
    return result, errors


def collect(root, model, poly=None, provider=Path("output"), load=fetch):
    sources = {}
    data = {}
    alerts = []

    def read(key):
        try:
            raw = load(URLS[key])
            rows = csv_rows(raw)
            if not rows:
                raise ValueError(key)
            return (
                key,
                rows,
                dict(
                    url=URLS[key],
                    observed=now().isoformat(),
                    sha256=hashlib.sha256(raw).hexdigest(),
                ),
            )
        except (OSError, ValueError, csv.Error):
            return key, [], None

    with ThreadPoolExecutor(5) as pool:
        for key, rows, meta in pool.map(read, URLS):
            if meta:
                data[key] = rows
                sources[key] = meta
            else:
                alerts.append(f"nflverse · {key} indisponible")
    games = {
        r["game_id"]: r
        for r in data.get("calendar", [])
        if r["game_id"] in model["teams"] and r["gametime"] and r["game_type"] == "REG"
    }
    if len(games) != 48:
        alerts.append(f"Calendrier incomplet · {len(games)}/48")
    ctx, issues = context(games, data, now(), load)
    alerts.extend(issues)
    quotes = []
    files = {}
    try:
        manifest = json.loads((provider / "gp_nfl_manifest.json").read_text())["files"]
        for name in GP:
            raw = (provider / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != manifest[name]:
                raise ValueError("GP")
            files[name] = csv_rows(raw)
            sources[name] = dict(
                sha256=archive(root, name, raw), observed=now().isoformat()
            )
    except (OSError, KeyError, ValueError, TypeError, csv.Error):
        alerts.append("GP · export absent ou manifeste invalide")
        files = {}
    try:
        pin = (provider / "pinnacle_nfl_board.csv").read_bytes()
        meta = json.loads((provider / "pinnacle_nfl_metadata.json").read_text())
        minutes, good = pin_health(csv_rows(pin), meta, now())
        sources["pinnacle"] = dict(
            sha256=archive(root, "pinnacle_nfl_board.csv", pin),
            minutes=minutes,
            fresh=good,
        )
        if not good:
            alerts.append("Pinnacle · hors délai ou incohérent")
    except (OSError, ValueError, KeyError, csv.Error):
        alerts.append("Pinnacle indisponible")
    if poly and poly.exists():
        quotes = [q for q in csv_rows(poly.read_bytes()) if q.get("league") == "nfl"]
        if quotes:
            raw = json.dumps(quotes, sort_keys=True).encode()
            sources["books"] = dict(
                sha256=archive(root, "books.json", raw), observed=now().isoformat()
            )
    at = now()
    books = [r for r in quotes if fresh_book(r, at)]
    if not books:
        alerts.append("Polymarket · aucun carnet NFL vérifié de moins de 2 min")
    if ctx and not any(g["teams"] for g in ctx.values()):
        alerts.append("Effectifs de la semaine non publiés")
    inputs = {
        "sources": sources,
        "alerts": alerts,
        "context": ctx,
        "games": games,
        "stats": data.get("stats", []),
        "books": books,
        "raw_books": len(quotes),
        "gp": files,
    }
    return inputs
