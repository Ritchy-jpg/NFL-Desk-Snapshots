"""Timestamped, revisable observations of final results. No account writes."""

import hashlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from live.sources import URLS, csv_rows, fetch, now
from operations.finals import PBP, final, player_ok, plays

SOURCES = {k: URLS[k] for k in ("calendar", "stats", "roster")} | {"pbp": PBP}
FIELDS = (
    "carries",
    "rushing_yards",
    "receptions",
    "receiving_yards",
    "targets",
    "attempts",
    "passing_yards",
    "rushing_tds",
    "receiving_tds",
    "special_teams_tds",
    "passing_tds",
)


def collect(wanted, load=fetch, clock=now):
    def one(name):
        raw = load(SOURCES[name])
        meta = dict(
            url=SOURCES[name],
            observed=clock().isoformat(),
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        if name == "pbp":
            parsed = plays(raw, wanted)
        elif name == "roster":
            parsed = defaultdict(list)
            teams = {
                (gid.split("_")[1], team): gid
                for gid in wanted
                for team in gid.split("_")[2:]
            }
            for r in csv_rows(raw):
                gid = teams.get((r["week"], r["team"]))
                if gid and r["season"] == "2026":
                    parsed[gid].append(
                        {k: r[k] for k in ("gsis_id", "full_name", "team", "status")}
                    )
        else:
            parsed = defaultdict(list)
            for r in csv_rows(raw):
                if r["game_id"] in wanted:
                    parsed[r["game_id"]].append(r)
        return name, meta, parsed

    with ThreadPoolExecutor(max_workers=4) as pool:
        data = {name: (meta, parsed) for name, meta, parsed in pool.map(one, SOURCES)}
    metadata = {k: v[0] for k, v in data.items()}
    for gid, start in wanted.items():
        calendar = data["calendar"][1].get(gid, [])
        pbp = data["pbp"][1].get(gid, {})
        if len(calendar) != 1 or not final(calendar[0], start, pbp):
            yield gid, None, metadata
            continue
        yield (
            gid,
            dict(
                game=calendar[0],
                plays=pbp,
                stats=data["stats"][1].get(gid, []),
                roster=data["roster"][1].get(gid, []),
            ),
            metadata,
        )


def number(s):
    try:
        x = float(s)
        if x.is_integer():
            return int(x)
    except (ValueError, TypeError):
        pass


class Outcome:
    def __init__(self, result):
        self.game = result["game"]
        self.pbp = result["plays"]
        self.stats = {r["player_id"]: r for r in result["stats"]}
        self.counts = Counter(r["player_id"] for r in result["stats"])
        self.status = {(r["gsis_id"], r["team"]): r["status"] for r in result["roster"]}
        self.usage = Counter()
        for row in result["stats"]:
            if self.counts[row["player_id"]] == 1 and row.get("season_type") == "REG":
                for metric in ("carries", "targets", "attempts"):
                    value = number(row.get(metric))
                    if value is not None:
                        self.usage[row["team"], metric] += value
        self.away = int(self.game["away_score"])
        self.home = int(self.game["home_score"])

    def player(self, pid, club):
        row = self.stats.get(pid)
        status = self.status.get((pid, club))
        trace = self.pbp["participation"].get(pid)
        reason = "ok"
        if status == "INA":
            reason = "inactive_conflict" if trace else "inactive_unconfirmed_gp"
        elif not row:
            reason = "missing_stats"
        elif self.counts[pid] != 1:
            reason = "duplicate_stats"
        elif row["team"] != club or not player_ok(row, self.game["game_id"], self.pbp):
            reason = "unverified_participation"
        stats = {k: number(row.get(k)) for k in FIELDS} if reason == "ok" else {}
        shares = {
            k: stats[k] / self.usage[club, k]
            for k in ("carries", "targets", "attempts")
            if stats.get(k) is not None and self.usage[club, k] > 0
        }
        return dict(
            roster=status, trace=trace, proof=reason, stats=stats, shares=shares
        )

    def grade(self, r):
        m = r["market"]
        if r["pid"]:
            player = self.player(r["pid"], r["club"])
            if player["proof"] != "ok":
                return None, None, player["proof"]
            stats = player["stats"]
            fields = (
                ("rushing_tds", "receiving_tds", "special_teams_tds")
                if m == "touchdowns"
                else (m,)
            )
            if any(stats.get(k) is None for k in fields):
                return None, None, "missing_field"
            value = sum(stats[k] for k in fields)
        else:
            value = self.home + self.away if m == "total" else self.home - self.away
        delta = value + (r["line"] if m == "spread" else -r["line"])
        if not delta:
            return value, None, "push"
        return value, int(delta > 0), "td_proxy" if m == "touchdowns" else "verified"
