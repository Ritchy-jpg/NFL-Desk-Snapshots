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
from http.client import HTTPException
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
    raw = load(target)
    f = json.loads(raw)["properties"]
    updated = stamp(f["updateTime"])
    if not timedelta(0) <= at - updated <= timedelta(hours=12):
        raise ValueError("forecast age")
    period = next(
        p for p in f["periods"] if stamp(p["startTime"]) <= start < stamp(p["endTime"])
    )
    return dict(
        url=target,
        issued=updated.isoformat(),
        sha256=hashlib.sha256(raw).hexdigest(),
        period=period["startTime"],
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
    official_sources = {}
    for week in {
        g["week"] for g in near.values() if kickoff(g) - at <= timedelta(hours=2)
    }:
        try:
            raw = load(NFL)
            direct[week] = official_names(raw, week)
            official_sources[week] = dict(
                url=NFL, sha256=hashlib.sha256(raw).hexdigest(), week=week
            )
        except (OSError, HTTPException, ValueError):
            direct[week] = set()
        if not direct[week]:
            errors.append("NFL.com · liste officielle non confirmée")
    for gid, g in near.items():
        week = g["week"]
        c = dict(injuries={}, ina={}, official={}, roles={}, teams=[], roof=g["roof"])
        if week in official_sources:
            c["official_source"] = official_sources[week]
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
        except (KeyError, ValueError, TypeError, OSError, HTTPException, StopIteration):
            errors.append(f"Météo NWS · {gid} indisponible")

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(weather, near.items()))
    return result, errors


def collect(root, model, poly=None, provider=Path("output"), load=fetch):
    sources = {}
    data = {}
    alerts = []

    schemas = {
        "calendar": "game_id season week home_team away_team game_type gameday gametime home_score away_score roof location",
        "stats": "team season season_type game_id player_id player_display_name position week targets carries attempts",
        "roster": "team season game_type week gsis_id full_name status pfr_id",
        "injury": "team season game_type week gsis_id report_status",
        "snaps": "game_type game_id pfr_player_id offense_pct",
    }

    def read(key):
        try:
            raw = load(URLS[key])
            rows = csv_rows(raw)
            if not rows or not set(schemas[key].split()) <= rows[0].keys():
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
        except (OSError, HTTPException, ValueError, csv.Error):
            return key, [], None

    with ThreadPoolExecutor(5) as pool:
        for key, rows, meta in pool.map(read, URLS):
            if meta:
                data[key] = rows
                sources[key] = meta
            else:
                alerts.append(f"nflverse · {key} indisponible")
    games = {}
    seen = set()
    for r in data.get("calendar", []):
        gid = r["game_id"]
        if gid not in model["teams"] or r["game_type"] != "REG":
            continue
        if gid in seen:
            games.pop(gid, None)
            continue
        seen.add(gid)
        if gid != "_".join(
            str(r[k]) for k in ("season", "week", "away_team", "home_team")
        ):
            continue
        try:
            kickoff(r)
        except (TypeError, ValueError):
            continue
        games[gid] = r
    if len(games) != 48:
        alerts.append(f"Calendrier incomplet · {len(games)}/48")
    try:
        ctx, issues = context(games, data, now(), load)
    except (ValueError, TypeError, KeyError, OverflowError):
        ctx, issues = {}, ["Contexte NFL · format invalide"]
    alerts.extend(issues)
    quotes = []
    files = {}
    try:
        raw_manifest = (provider / "gp_nfl_manifest.json").read_bytes()
        manifest = json.loads(raw_manifest)["files"]
        sources["gp_nfl_manifest.json"] = dict(
            sha256=archive(root, "gp_nfl_manifest.json", raw_manifest),
            observed=now().isoformat(),
        )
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
        raw_meta = (provider / "pinnacle_nfl_metadata.json").read_bytes()
        meta = json.loads(raw_meta)
        sources["pinnacle_nfl_metadata.json"] = dict(
            sha256=archive(root, "pinnacle_nfl_metadata.json", raw_meta),
            observed=now().isoformat(),
        )
        minutes, good = pin_health(csv_rows(pin), meta, now())
        sources["pinnacle"] = dict(
            sha256=archive(root, "pinnacle_nfl_board.csv", pin),
            minutes=minutes,
            fresh=good,
        )
        if not good:
            alerts.append("Pinnacle · hors délai ou incohérent")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error):
        alerts.append("Pinnacle indisponible")
    if poly and poly.exists():
        try:
            quotes = [
                q
                for q in csv_rows(poly.read_bytes())
                if q.get("league") == "nfl" and None not in q
            ]
        except (OSError, ValueError, csv.Error):
            alerts.append("Polymarket · format invalide")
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
