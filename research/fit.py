"""Fixed annual folds. No tuning on evaluation seasons or paper results."""

import gzip
import json

import numpy as np
import pandas as pd
from scipy.special import expit, logit
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from astra.models import MARKETS, STATS, kickoff, market, probability, result

from .features import BLOCKS
from .inputs import ROOT
from .players import USAGE, VALUES


def games():
    return json.loads(gzip.decompress((ROOT / "games.json.gz").read_bytes()))


TREE = dict(
    max_iter=70,
    max_leaf_nodes=5,
    learning_rate=0.05,
    min_samples_leaf=40,
    l2_regularization=10,
    early_stopping=False,
    random_state=20261221,
)


def clip(p):
    return np.clip(p, 0.001, 0.999)


def hybrid(base, p):
    return expit(0.75 * logit(clip(base)) + 0.25 * logit(clip(p)))


def fold(frame, year):
    if year not in range(2023, 2027):
        raise ValueError("reserved")
    fit = frame.loc[frame.season < year - 1]
    cal = frame.loc[frame.season == year - 1]
    test = frame.loc[frame.season == year]
    if min(map(len, (fit, cal, test))) == 0 or (year == 2026 and test.week.max() > 14):
        raise ValueError("empty or reserved partition")
    return fit, cal, test


def base_output(frame, kind):
    rows = frame[
        [
            "gid",
            "season",
            "week",
            "line",
            "price",
            "other",
            "source",
            "stamp",
            "published",
            "odd_id",
            "other_id",
            "commit",
            "delta",
            "player_id",
            "start",
        ]
    ].copy()
    rows["kind"] = kind
    rows["win"] = np.where(
        rows.delta.isna() | (rows.delta == 0), np.nan, (rows.delta > 0).astype(float)
    )
    rows["p_flat"] = 0.5
    rows["p_market"] = rows.other / (rows.price + rows.other)
    rows["implicit"] = 1 / rows.price
    return rows


def team_data(kind):
    stats = pd.read_parquet(ROOT / "teams.parquet")
    quotes = json.loads((ROOT / "offers.json").read_text())["quotes"]
    by_game = {q["gid"]: q for q in quotes if q["kind"] == kind}
    out = []
    for g in games():
        prices = market(g, kind)
        gid = g["game_id"]
        extra = dict(gid=gid, start=kickoff(g).isoformat(), player_id="")
        if prices:
            line, price, other = prices
            out.append(
                dict(
                    **extra,
                    source="NFL",
                    price=price,
                    other=other,
                    line=line,
                    delta=result(g, kind, line),
                )
            )
        if gid in by_game:
            q = by_game[gid]
            out.append(
                {**extra, **q, "source": "GP", "delta": result(g, kind, q["line"])}
            )
    data = pd.DataFrame(out).merge(stats, on="gid", validate="many_to_one")
    return data[data.season >= 2016].reset_index(drop=True)


def team_columns(data, kind):
    total = kind == "total"
    # Sum offensive and allowed scores for totals, take differences for sides.
    x = pd.DataFrame({"home": data.home, "line": data.line}, index=data.index)
    blocks = {"elo": ["rating"]}
    x["rating"] = data.elo.abs() if total else data.elo
    for block, metrics in BLOCKS.items():
        blocks[block] = []
        for metric in metrics:
            for role in [""] if block in ["qb", "injury"] else ["off_", "def_"]:
                k = role + metric
                a, b = data["home_" + k], data["away_" + k]
                x[k] = a + b if total else a - b
                blocks[block].append(k)
    x["scoring"] = data.v1_total if total else data.v1_margin
    full = [c for c in x.columns if c not in blocks["injury"]]
    variants = {k: ["home", "line"] + v for k, v in blocks.items() if k != "injury"}
    variants.update(ridge=full, health=list(x.columns), trees=full)
    return x, variants


def fit_teams(kind, export=None):
    d = team_data(kind)
    x, variants = team_columns(d, kind)
    panels = []
    sizes = []
    for year in range(2023, 2027):
        fit, cal, test = fold(d, year)
        train = fit[(fit.delta != 0) & (fit.source == "NFL")]
        calibrate = cal[(cal.delta != 0) & (cal.source == "NFL")]
        out = base_output(test, kind)
        out["p_v1"] = [
            probability((r.v1_margin, r.v1_total), kind, r.line)
            for r in test.itertuples()
        ]
        sizes.append([kind, year, len(train), len(calibrate), len(test)])
        for name, cols in variants.items():
            learner = (
                HistGradientBoostingClassifier(**TREE)
                if name == "trees"
                else make_pipeline(
                    StandardScaler(), LogisticRegression(C=0.1, max_iter=500)
                )
            )
            learner.fit(x.loc[train.index, cols], train.delta.gt(0))

            def logits(frame):
                return learner.decision_function(x.loc[frame.index, cols]).reshape(
                    -1, 1
                )

            platt = LogisticRegression(C=1).fit(
                logits(calibrate), calibrate.delta.gt(0)
            )
            if export is not None and year == 2026:
                export(name, cols, learner, platt)
            out["p_" + name] = clip(platt.predict_proba(logits(test))[:, 1])
        out["p_hybrid"] = hybrid(out.p_market, out.p_ridge)
        panels.append(out)
    return pd.concat(panels), sizes


def residual_probability(actual, estimated, pred, line):
    # Season Y-1 residual CDF, conditional on being in the predeclared usage cohort.
    residuals = np.sort(np.asarray(actual) - np.asarray(estimated))
    if not len(residuals):
        raise ValueError("no residuals")
    return (
        len(residuals)
        - np.searchsorted(residuals, np.asarray(line) - np.asarray(pred), side="right")
        + 1
    ) / (len(residuals) + 2)


def fit_players(kind, f, q, export=None):
    # Only observations with prior opportunities enter the cohort.
    use = USAGE[kind]
    cohort = f.loc[f[use + "_8"].gt(0) & f[kind + "_opp"].notna()].copy()
    train, cal, test = fold(cohort, 2026)
    test = test.merge(
        q[q.kind == kind], on=["game_id", "player_id"], validate="one_to_one"
    )
    if test.empty:
        raise ValueError("no test contracts " + kind)
    test["source"] = np.where(test.other.notna(), "GP", "GP-single")
    test["delta"] = test[kind] - test.line
    test["start"] = test.gid.map(
        {g["game_id"]: kickoff(g).isoformat() for g in games()}
    )
    out = base_output(test, kind)
    lags = test[[f"{kind}_lag{i}" for i in range(1, 9)]].to_numpy()
    out["p_v1"] = (1 + (lags > test.line.to_numpy()[:, None]).sum(axis=1)) / (
        2 + np.isfinite(lags).sum(axis=1)
    )
    cols = [f"{k}_{n}" for k in VALUES for n in (3, 8)] + [
        kind + "_rate",
        kind + "_opp",
        "gap_days",
        "snap_change",
        "carry_change",
        "target_change",
        "changed_team",
        "was_QB",
        "was_RB",
        "was_TE",
        "was_WR",
        "injury",
    ]
    for name in ("mean", "opportunity", "ridge", "trees"):
        if name in ("ridge", "trees"):
            learner = (
                HistGradientBoostingRegressor(**TREE)
                if name == "trees"
                else make_pipeline(
                    SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=150)
                )
            )
            learner.fit(train[cols], train[kind])
            estimate = learner.predict(cal[cols])
            pred = learner.predict(test[cols])
        else:
            field = kind + ("_8" if name == "mean" else "_opp")
            estimate = cal[field]
            pred = test[field]
        if export is not None:
            export(name, cols, learner if name in ("ridge", "trees") else None, np.sort(np.asarray(cal[kind]) - np.asarray(estimate)))
        out["p_" + name] = clip(
            residual_probability(cal[kind], estimate, pred, test.line)
        )
        out["projection_" + name] = pred
    out["p_hybrid"] = hybrid(out.p_market, out.p_ridge)
    return out, [[kind, 2026, len(train), len(cal), len(test)]]


def build():
    panels = []
    sizes = []
    f = pd.read_parquet(ROOT / "players.parquet")
    q = pd.read_parquet(ROOT / "player_quotes.parquet")
    for kind in MARKETS + STATS:
        panel, counts = fit_teams(kind) if kind in MARKETS else fit_players(kind, f, q)
        panels.append(panel)
        sizes += counts
        print(kind, len(panel), flush=True)
    full = pd.concat(panels, ignore_index=True)
    if full.duplicated(["gid", "source", "kind", "player_id"]).any():
        raise ValueError("duplicate contract")
    full.to_parquet(ROOT / "predictions.parquet", index=False)
    (ROOT / "folds.json").write_text(json.dumps(sizes))


if __name__ == "__main__":
    with threadpool_limits(1):
        build()
