"""Read-only NFL evidence shared by two independent consumers. No model imports."""

import csv
import gzip
import io
import re
from collections import defaultdict

from astra.models import kickoff
from live.sources import BASE, stamp

PBP = BASE + "pbp/play_by_play_2026.csv.gz"
GAME = re.compile(r"2026_1[678]_[A-Z]{2,3}_[A-Z]{2,3}")
SCORES = ("away_score", "home_score")


def game_rows(data, wanted):
    """Stream the season. Discard unrelated games before creating row dictionaries."""
    with gzip.open(io.BytesIO(data), "rt", encoding="utf-8-sig", newline="") as src:
        reader = csv.reader(src)
        columns = next(reader, [])
        idx = columns.index("game_id")
        for values in reader:
            if len(values) > idx and values[idx] in wanted:
                yield dict(zip(columns, values, strict=True))


def plays(data, wanted):
    results = defaultdict(lambda: dict(last={}, participation={}, ends=0))
    for row in game_rows(data, wanted):
        item = results[row["game_id"]]
        item["last"] = {
            k: row[k]
            for k in (
                "game_id",
                "season_type",
                "play_id",
                "play_type_nfl",
                "desc",
                "away_team",
                "home_team",
                *SCORES,
                "total_away_score",
                "total_home_score",
            )
        }
        item["ends"] += row["play_type_nfl"] == "END_GAME"
        if row.get("play_type") in ("no_play", "NA", ""):
            continue
        for key, pid in row.items():
            if (
                key.endswith("_player_id")
                and key != "penalty_player_id"
                and pid.startswith("00-")
            ):
                item["participation"].setdefault(pid, [row["play_id"], key])
    return dict(results)


def final(g, start, proof):
    """A non-empty pair of scores alone is never sufficient."""
    try:
        last = proof["last"]
        return (
            bool(GAME.fullmatch(g["game_id"]))
            and g["game_type"] == last["season_type"] == "REG"
            and "_".join(g[k] for k in ("season", "week", "away_team", "home_team"))
            == g["game_id"]
            and kickoff(g) == stamp(start)
            and all(last[k] == g[k] for k in ("game_id", "away_team", "home_team"))
            and proof["ends"] == 1
            and last["play_type_nfl"] == "END_GAME"
            and last["desc"].strip().upper() == "END GAME"
            and all(
                re.fullmatch(r"[0-9]{1,3}", g[k])
                and last[k] == last["total_" + k] == g[k]
                for k in SCORES
            )
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def player_ok(row, gid, proof):
    return (
        row.get("game_id") == gid
        and row.get("season_type") == "REG"
        and row.get("season") == "2026"
        and row.get("week") == gid.split("_")[1]
        and row.get("team") in gid.split("_")[2:]
        and row.get("player_id") in proof.get("participation", {})
    )
