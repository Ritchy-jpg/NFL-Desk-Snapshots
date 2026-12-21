"""One-time export. Requires locked V2 source data and the dedicated research env."""

import csv
import gzip
import hashlib
import json
from collections import defaultdict

import pandas as pd
from threadpoolctl import threadpool_limits

from astra.models import kickoff
from research import features, fit, inputs, players, run

from .inference import TEAMS, predict


def encode(learner, cols):
    m = {"cols": cols}
    if hasattr(learner, "_predictors"):
        m["base"] = float(learner._baseline_prediction.item())
        m["trees"] = [
            [
                [float(n["value"])]
                if n["is_leaf"]
                else [
                    int(n["feature_idx"]),
                    float(n["num_threshold"]),
                    bool(n["missing_go_to_left"]),
                    int(n["left"]),
                    int(n["right"]),
                ]
                for n in group[0].nodes
            ]
            for group in learner._predictors
        ]
    else:
        scale, model = learner[-2], learner[-1]
        m.update(
            coef=model.coef_.ravel().tolist(),
            bias=float(model.intercept_.item()),
            center=scale.mean_.tolist(),
            scale=scale.scale_.tolist(),
        )
        if len(learner) == 3:
            m["impute"] = learner[0].statistics_.tolist()
    return m


def clean(row):
    return {k: None if pd.isna(v) else v for k, v in row.items()}


def weights():
    models = defaultdict(dict)
    f = pd.read_parquet(inputs.ROOT / "players.parquet")
    q = pd.read_parquet(inputs.ROOT / "player_quotes.parquet")
    for kind in fit.MARKETS + fit.STATS:

        def save(name, cols, learner, cal):
            m = (
                encode(learner, cols)
                if learner
                else dict(field=kind + ("_8" if name == "mean" else "_opp"))
            )
            if kind in TEAMS:
                m["cal"] = [cal.coef_.item(), cal.intercept_.item()]
            else:
                m["residual"] = cal.tolist()
            models[kind][name] = m

        if kind in TEAMS:
            panel, _ = fit.fit_teams(kind, save)
            xx, _ = fit.team_columns(fit.team_data(kind), kind)
            panel = panel[panel.season == 2026]
            rows = xx.loc[panel.index].to_dict("records")
        else:
            panel, _ = fit.fit_players(kind, f, q, save)
            rows = (
                panel[["gid", "player_id"]]
                .merge(
                    f,
                    left_on=["gid", "player_id"],
                    right_on=["game_id", "player_id"],
                    validate="one_to_one",
                )
                .to_dict("records")
            )
        errors = []
        for x, r in zip(rows, panel.to_dict("records"), strict=True):
            probs, proj = predict(
                models,
                kind,
                clean(x),
                r["line"],
                None if pd.isna(r["p_market"]) else r["p_market"],
            )
            errors.extend(abs(r["p_" + k] - p) for k, p in probs.items())
            errors.extend(abs(r["projection_" + k] - v) for k, v in proj.items())
        if max(errors) > 1e-8:
            raise ValueError((kind, max(errors)))
        print(kind, len(rows), max(errors), flush=True)
    return models


def baseline():
    history = {g["game_id"]: g for g in inputs.games()}
    box = features.pbp(history)
    with (inputs.RAW / "games.csv").open() as f:
        targets = [
            g
            for g in csv.DictReader(f)
            if g["season"] == "2026"
            and g["game_type"] == "REG"
            and int(g["week"]) in (16, 17, 18)
        ]
    if len(targets) != 48 or any(g["home_score"] or g["away_score"] for g in targets):
        raise ValueError("not pre-season holdout")
    # Evaluate one calendar day at a time, never enqueue any prior holdout game.
    team = {}
    for day in sorted({g["gameday"] for g in targets}):
        day_games = {g["game_id"]: g for g in targets if g["gameday"] == day}
        frame = features.team_frame({**history, **day_games}, box, {})
        frame = frame.loc[frame.gid.isin(day_games)].set_index("gid")
        frame["line"] = 0
        for kind in TEAMS:
            x, _ = fit.team_columns(frame, kind)
            for gid, row in x.to_dict("index").items():
                team.setdefault(gid, {})[kind] = row
    past = players.weekly(history)
    ids = defaultdict(set)
    for r in past.itertuples():
        ids[r.team + "|" + r.player_display_name.casefold()].add(r.player_id)
    tail = past.groupby("player_id").tail(8)
    last = tail.drop_duplicates("player_id", keep="last").set_index("player_id")
    first = min(kickoff(g) for g in targets)
    points = pd.DataFrame(
        [
            dict(
                player_id=pid,
                start=first,
                game_id="query",
                season=2026,
                week=16,
                team=team,
            )
            for pid, team in last.team.items()
        ]
    )
    query = players.lagged(pd.concat([tail, points], ignore_index=True), {})
    players_by_id = {}
    for row in query[query.game_id == "query"].to_dict("records"):
        pid = row["player_id"]
        players_by_id[pid] = dict(
            last=last.loc[pid, "start"].isoformat(),
            team=last.loc[pid, "team"],
            values=clean(
                {
                    k: v
                    for k, v in row.items()
                    if k not in ("game_id", "player_id", "week", "season", *fit.STATS)
                }
            ),
        )
    identity = {
        k: next(iter(v))
        for k, v in ids.items()
        if len(v) == 1 and next(iter(v)) in players_by_id
    }
    return dict(teams=team, players=players_by_id, names=identity, usage=players.USAGE)


if __name__ == "__main__":
    with threadpool_limits(1):
        inputs.verify()
        run.restore()
        data = dict(
            revision="39b3cbfb796ebcc693a0c3a0efc6e2cfdc84c392",
            models=weights(),
            **baseline(),
        )
        raw = gzip.compress(
            json.dumps(
                data, sort_keys=True, allow_nan=False, separators=(",", ":")
            ).encode(),
            mtime=0,
        )
        print("digest", hashlib.sha256(raw).hexdigest())
        (inputs.ROOT / "v2-export.json.gz").write_bytes(raw)
