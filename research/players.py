"""Lagged usage and efficiency. Labels are kept separate from pregame features."""

import json
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from astra.models import STATS, kickoff

from .features import LAG, LEAD, injuries
from .inputs import RAW, ROOT, games

USAGE = {
    "passing_yards": "attempts",
    "rushing_yards": "carries",
    "receiving_yards": "targets",
    "receptions": "targets",
    "carries": "snaps",
    "touchdowns": "touches",
}
VALUES = list(STATS) + ["targets", "attempts", "snaps", "pct", "touches"]


def weekly(fixtures):
    ids = pd.read_parquet(
        RAW / "players.parquet", columns=["gsis_id", "pfr_id"]
    ).dropna()
    ids = ids[~ids.pfr_id.duplicated(keep=False) & ~ids.gsis_id.duplicated(keep=False)]
    lookup = ids.set_index("pfr_id").gsis_id
    frames = []
    for year in range(2018, 2027):
        raw = pd.read_csv(RAW / f"stats_player_week_{year}.csv", low_memory=False)
        snaps = pd.read_csv(RAW / f"snap_counts_{year}.csv")
        snaps["player_id"] = snaps.pfr_player_id.map(lookup)
        snaps = snaps.dropna(subset=["player_id"]).rename(
            columns={"offense_snaps": "snaps", "offense_pct": "pct"}
        )
        d = raw[
            raw.game_id.isin(fixtures)
            & raw.position.isin(["QB", "RB", "TE", "WR", "FB"])
        ].copy()
        d = d.merge(
            snaps[["game_id", "player_id", "snaps", "pct"]],
            on=["game_id", "player_id"],
            how="left",
            validate="one_to_one",
        )
        d["touchdowns"] = d.rushing_tds + d.receiving_tds + d.special_teams_tds
        d["touches"] = d.carries + d.targets
        d["start"] = d.game_id.map({gid: kickoff(g) for gid, g in fixtures.items()})
        frames.append(
            d[
                [
                    "start",
                    "game_id",
                    "player_id",
                    "player_display_name",
                    "team",
                    "position",
                    "season",
                    "week",
                    *VALUES,
                ]
            ]
        )
    return (
        pd.concat(frames)
        .sort_values(["start", "game_id", "player_id"])
        .reset_index(drop=True)
    )


def lagged(d, health):
    if d.duplicated(["player_id", "game_id"]).any():
        raise ValueError("duplicate stats")
    prev = d.groupby("player_id")
    elapsed = d.start - prev.start.shift()
    if (elapsed < LEAD + LAG).any():
        raise ValueError("insufficient embargo")
    features = {}
    for n in (3, 8):
        prior = (
            prev[VALUES]
            .shift()
            .groupby(d.player_id)
            .rolling(n, min_periods=1)
            .mean()
            .droplevel(0)
            .sort_index()
        )
        for col in VALUES:
            features[f"{col}_{n}"] = prior[col]
    for col in STATS:
        for i in range(1, 9):
            features[f"{col}_lag{i}"] = prev[col].shift(i)
        use = USAGE[col]
        features[f"{col}_rate"] = features[col + "_8"] / features[use + "_8"].replace(
            0, np.nan
        )
        features[f"{col}_opp"] = features[f"{col}_rate"] * (
            0.6 * features[use + "_3"] + 0.4 * features[use + "_8"]
        )
    features["snap_change"] = features["pct_3"] - features["pct_8"]
    features["target_change"] = features["targets_3"] - features["targets_8"]
    features["carry_change"] = features["carries_3"] - features["carries_8"]
    features["gap_days"] = elapsed.dt.total_seconds() / 86400
    features["changed_team"] = prev.team.shift().ne(d.team).astype(float)
    features["injury"] = [
        int(health.get((g, t), {}).get(pid) in ("Questionable", "Doubtful", "Out"))
        for g, t, pid in zip(d.game_id, d.team, d.player_id)
    ]
    for pos in ("QB", "RB", "WR", "TE"):
        features["was_" + pos] = prev.position.shift().eq(pos).astype(float)
    f = pd.DataFrame(features, index=d.index)
    labeled = pd.concat(
        [d[["game_id", "player_id", "season", "week", *STATS]], f], axis=1
    )
    return labeled[prev.cumcount() >= 5].copy()


def match(quotes, weekly, fixtures):
    identities = defaultdict(list)
    for r in weekly.itertuples():
        identities[r.team, r.player_display_name.casefold()].append(
            (r.start, r.player_id)
        )
    counts = Counter()
    out = []
    for q in quotes:
        if q["kind"] not in STATS:
            continue
        cut = kickoff(fixtures[q["gid"]]) - LEAD
        pids = {pid for t, pid in identities[q["club"], q["player"]] if t + LAG <= cut}
        if len(pids) != 1:
            counts["ambiguous_or_unknown"] += 1
            continue
        out.append(dict(q, player_id=next(iter(pids))))
    return pd.DataFrame(out), counts


def build():
    fixtures = {g["game_id"]: g for g in games()}
    d = weekly(fixtures)
    health = injuries(fixtures)
    f = lagged(d, health)
    quotes = json.loads((ROOT / "offers.json").read_text())["quotes"]
    q, counts = match(quotes, d, fixtures)
    q = q.merge(
        d[["game_id", "player_id", "team"]],
        left_on=["gid", "player_id", "club"],
        right_on=["game_id", "player_id", "team"],
        how="left",
        validate="many_to_one",
    )
    counts["missing_stats"] = int(q.game_id.isna().sum())
    # Missing outcomes must not remove an entry candidate or reveal who played.
    # Append only a feature query, never a zero stat or a synthetic appearance.
    extra = []
    groups = {pid: s for pid, s in d.groupby("player_id")}
    for row in q[q.game_id.isna()].drop_duplicates(["gid", "player_id"]).itertuples():
        g = fixtures[row.gid]
        start = kickoff(g)
        past = groups[row.player_id]
        if (past.game_id == row.gid).any():
            raise ValueError("conflicting team")
        past = past[past.start <= start - LEAD - LAG].tail(8)
        if len(past) < 5:
            continue
        point = pd.DataFrame(
            [
                dict(
                    start=start,
                    game_id=row.gid,
                    player_id=row.player_id,
                    team=row.club,
                    season=int(g["season"]),
                    week=int(g["week"]),
                )
            ]
        )
        extra.append(
            lagged(pd.concat([past, point], ignore_index=True), health).tail(1)
        )
    if extra:
        f = pd.concat([f, *extra], ignore_index=True)
    q["game_id"] = q.gid
    q = q.drop_duplicates(["game_id", "kind", "player_id"], keep=False)
    print(
        "snap coverage",
        d.pct.notna().mean(),
        "player rows",
        len(f),
        counts,
        "matched",
        len(q),
    )
    q.to_parquet(ROOT / "player_quotes.parquet", index=False)
    f.to_parquet(ROOT / "players.parquet", index=False)
    (ROOT / "player_coverage.json").write_text(
        json.dumps(
            {
                **counts,
                "weekly_rows": len(d),
                "snap_rows": int(d.pct.notna().sum()),
                "matched": len(q),
            }
        )
    )


if __name__ == "__main__":
    build()
