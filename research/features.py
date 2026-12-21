"""All features are as-of kickoff minus one day. No game-day player participation."""

from collections import defaultdict, deque
from datetime import timedelta

import numpy as np
import pandas as pd

from astra.models import forecast, kickoff, score

from .inputs import RAW, ROOT, games

LEAD = timedelta(days=1)
LAG = timedelta(days=2)
BLOCKS = {
    "epa": ["epa"],
    "splits": ["drop", "rush"],
    "success": ["success"],
    "pace": ["plays", "possessions", "pace"],
    "redzone": ["rz_rate", "rz_visits"],
    "qb": ["qb_epa", "qb_change"],
    "injury": ["listed", "out", "questionable", "qb_out"],
}


def pbp(fixtures):
    ids = set(fixtures)
    cols = "game_id play_id posteam play_type epa qb_dropback rush_attempt qb_kneel qb_spike fixed_drive yardline_100 rush_touchdown pass_touchdown passer_player_id qtr game_seconds_remaining".split()
    results = []
    for year in range(2015, 2027):
        raw = pd.read_parquet(RAW / f"play_by_play_{year}.parquet", columns=cols)
        p = (
            raw.loc[
                raw.game_id.isin(ids)
                & raw.play_type.isin(["pass", "run"])
                & (raw.qb_kneel != 1)
                & (raw.qb_spike != 1)
                & raw.epa.notna()
            ]
            .sort_values(["game_id", "play_id"])
            .copy()
        )
        keys = ["game_id", "posteam"]
        db = p.qb_dropback.eq(1)
        p["drop"] = p.epa.where(db)
        p["rush"] = p.epa.where(~db & p.rush_attempt.eq(1))
        p["success"] = p.epa.gt(0)
        p["td"] = p.pass_touchdown.eq(1) | p.rush_touchdown.eq(1)
        p["red"] = p.yardline_100.le(20)
        dt = -p.groupby(keys + ["fixed_drive", "qtr"]).game_seconds_remaining.diff()
        p["pace"] = dt.where(dt.between(1, 45))
        values = p.groupby(keys).agg(
            epa=("epa", "mean"),
            drop=("drop", "mean"),
            rush=("rush", "mean"),
            success=("success", "mean"),
            plays=("epa", "size"),
            possessions=("fixed_drive", "nunique"),
            pace=("pace", "mean"),
        )
        drives = p.groupby(keys + ["fixed_drive"])[["red", "td"]].max()
        rz = drives.loc[drives.red].groupby(level=[0, 1]).td.agg(["sum", "size"])
        values["rz_visits"] = rz["size"].reindex(values.index, fill_value=0)
        values["rz_td"] = rz["sum"].reindex(values.index, fill_value=0)
        passers = (
            p[db]
            .groupby(keys + ["passer_player_id"])
            .epa.agg(["sum", "size"])
            .reset_index()
        )
        qb = (
            passers.sort_values(["size", "passer_player_id"])
            .drop_duplicates(keys, keep="last")
            .set_index(keys)
        )
        results.append(values.join(qb))
    return pd.concat(results).to_dict("index")


def injuries(fixtures):
    grid = {
        (int(g["season"]), int(g["week"]), club): (gid, kickoff(g) - LEAD)
        for gid, g in fixtures.items()
        for club in [g["home_team"], g["away_team"]]
    }
    known = defaultdict(dict)
    for year in range(2018, 2027):
        d = pd.read_csv(RAW / f"injuries_{year}.csv")
        if "date_modified" not in d:
            continue
        d["modified"] = pd.to_datetime(d.date_modified, utc=True, errors="coerce")
        for r in d[d.game_type.eq("REG")].sort_values("modified").itertuples():
            key = (year, int(r.week), r.team)
            if key not in grid:
                continue
            gid, cut = grid[key]
            if cut - timedelta(days=7) <= r.modified <= cut and pd.notna(r.gsis_id):
                known[gid, r.team][r.gsis_id] = r.report_status
    return known


def elo_delta(a, b, home, margin):
    # Strength of opponent enters the expected result, including for a draw.
    expected = 1 / (1 + 10 ** ((b - a - 45 * home) / 400))
    return 22 * ((1 if margin > 0 else 0 if margin < 0 else 0.5) - expected)


def team_frame(fixtures, box, health):
    elo = defaultdict(float)
    hist = defaultdict(list)
    rolling = defaultdict(lambda: deque(maxlen=8))
    qbs = defaultdict(lambda: deque(maxlen=8))
    to_update = deque()
    out = []
    season = None
    for gid, g in fixtures.items():
        cut = kickoff(g) - LEAD
        while to_update and to_update[0][0] <= cut:
            _, old = to_update.popleft()
            h, a = fixtures[old]["home_team"], fixtures[old]["away_team"]
            x, y = score(fixtures[old])
            delta = elo_delta(
                elo[h], elo[a], fixtures[old]["location"] == "Home", x - y
            )
            elo[h] += delta
            elo[a] -= delta
            hist[h].append((x, y))
            hist[a].append((y, x))
            for club, opp in [(h, a), (a, h)]:
                if (old, club) not in box or (old, opp) not in box:
                    continue
                own = box[old, club]
                rolling[club].append((own, box[old, opp]))
                if pd.notna(own["passer_player_id"]):
                    qbs[own["passer_player_id"]].append((own["sum"], own["size"]))
        if season != g["season"]:
            for club in list(elo):
                elo[club] *= 0.75
            season = g["season"]
        to_update.append((kickoff(g) + LAG, gid))
        v1 = forecast(hist, g)
        if not v1:
            continue
        row = dict(
            gid=gid,
            season=int(season),
            week=int(g["week"]),
            home=int(g["location"] == "Home"),
            v1_margin=v1[0],
            v1_total=v1[1],
        )
        for side in ["home", "away"]:
            club = g[side + "_team"]
            stack = list(rolling[club])
            if not stack:
                raise ValueError(club)
            cur = stack[-1][0]["passer_player_id"]
            n = sum(m for _, m in qbs[cur])
            statuses = health.get((gid, club), {})
            features = dict(
                qb_epa=sum(v for v, _ in qbs[cur]) / (n + 40),
                qb_change=int(
                    len(stack) > 1 and cur != stack[-2][0]["passer_player_id"]
                ),
                listed=int(bool(statuses)),
                out=sum(v == "Out" for v in statuses.values()),
                questionable=sum(
                    v in ("Questionable", "Doubtful") for v in statuses.values()
                ),
                qb_out=int(statuses.get(cur) == "Out"),
            )
            for name, val in features.items():
                row[f"{side}_{name}"] = val
            for i, role in enumerate(["off", "def"]):
                past = [pair[i] for pair in stack]
                for k in (
                    "epa",
                    "drop",
                    "rush",
                    "success",
                    "plays",
                    "possessions",
                    "pace",
                    "rz_visits",
                ):
                    row[f"{side}_{role}_{k}"] = np.nanmean([v[k] for v in past])
                row[f"{side}_{role}_rz_rate"] = (sum(v["rz_td"] for v in past) + 1) / (
                    sum(v["rz_visits"] for v in past) + 2
                )
        row["elo"] = elo[g["home_team"]] - elo[g["away_team"]]
        out.append(row)
    return pd.DataFrame(out)


def build():
    fixtures = {g["game_id"]: g for g in games()}
    health = injuries(fixtures)
    box = pbp(fixtures)
    teams = team_frame(fixtures, box, health)
    teams.to_parquet(ROOT / "teams.parquet", index=False)
    print(
        "teams",
        teams.shape,
        "team games with dated injuries",
        len(health),
        "pbp",
        len(box),
        flush=True,
    )


if __name__ == "__main__":
    build()
