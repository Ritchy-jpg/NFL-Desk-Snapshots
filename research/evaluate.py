"""Paired weekly inference and independent counterfactual virtual accounts."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .inputs import ROOT

COST = 0.01
UNIT = 10
DEST = Path("reports/v2")


def settlement(delta, positive, price):
    if pd.isna(delta):
        return None
    if delta == 0:
        return 0.0
    return UNIT * (price - 1) if (delta > 0) == positive else -UNIT


def positions(df, prob):
    # No result field is used to reserve the first eligible offer per game.
    candidates = df.copy()
    p = candidates[prob]
    plus = p * candidates.price - 1
    minus = ((1 - p) * candidates.other - 1).fillna(-np.inf)
    candidates["plus"] = plus >= minus
    candidates["edge"] = np.maximum(plus, minus) - COST
    selected = (
        candidates[candidates.edge >= 0.05]
        .sort_values(
            ["period", "published", "start", "gid", "edge", "player_id"],
            ascending=[True, True, True, True, False, True],
        )
        .drop_duplicates("gid")
    )
    ledger = []
    balance = 500.0
    locked = 0.0
    for week, batch in selected.groupby("period"):
        free = max(0, min(5, int((balance - locked) // (UNIT * (1 + COST)))))
        for r in batch.head(free).sort_values(["start", "gid"]).itertuples():
            dec = r.price if r.plus else r.other
            gross = settlement(r.delta, r.plus, dec)
            net = None if gross is None else gross - (UNIT * COST if r.delta else 0)
            if net is not None:
                balance += net
            else:
                locked += UNIT * (1 + COST)
            ledger.append(
                dict(
                    gid=r.gid,
                    player=r.player_id,
                    period=week,
                    price=dec,
                    side="+" if r.plus else "-",
                    line=r.line,
                    gross=gross,
                    net=net,
                    balance=balance,
                    reserved=locked,
                    commit=r.commit,
                    odd_id=r.odd_id if r.plus else r.other_id,
                )
            )
    return ledger


def interval(a):
    a = np.asarray(a)
    a = a[np.isfinite(a)]
    return (
        [float(v) for v in np.quantile(a, [0.025, 0.975])]
        if len(a) > 1
        else [None, None]
    )


def boot_ratio(nums, den, draw):
    n = nums[draw].sum(axis=1)
    d = den[draw].sum(axis=1)
    return np.divide(n, d, out=np.full(len(n), np.nan), where=d > 0)


def account(ledger, periods, draw):
    weekly = np.zeros(len(periods))
    bets = weekly.copy()
    settled = [r for r in ledger if r["net"] is not None]
    for r in settled:
        i = periods.index(r["period"])
        weekly[i] += r["net"]
        bets[i] += 1
    path = np.r_[0, weekly.cumsum()]
    bootstrap = np.column_stack([np.zeros(len(draw)), weekly[draw].cumsum(axis=1)])
    stake = len(settled) * UNIT
    pending = [row for row in ledger if row["net"] is None]
    committed = len(ledger) * UNIT
    return dict(
        roi_all_missing_lost=(weekly.sum() - len(pending) * UNIT * (1 + COST))
        / committed
        if committed
        else None,
        active_weeks=int(np.count_nonzero(bets)),
        bets=len(settled),
        unresolved=len(ledger) - len(settled),
        gross=sum(r["gross"] for r in settled) / stake if stake else None,
        net=weekly.sum() / stake if stake else None,
        roi_ci=interval(boot_ratio(weekly, UNIT * bets, draw))
        if np.count_nonzero(bets) > 1
        else [None, None],
        drawdown=float((np.maximum.accumulate(path) - path).max()) if stake else None,
        dd_ci=interval(
            (np.maximum.accumulate(bootstrap, axis=1) - bootstrap).max(axis=1)
        )
        if np.count_nonzero(bets) > 1
        else [None, None],
    )


def evaluate(df):
    df = df.copy()
    df["period"] = df.season * 100 + df.week
    periods = sorted(df.period.unique())
    draw = np.random.default_rng(20261221).integers(
        len(periods), size=(2000, len(periods))
    )
    sample = df[df.win.notna()]
    w = np.searchsorted(periods, sample.period)

    def weekly(x):
        return np.bincount(w, weights=x, minlength=len(periods))

    counts = weekly(np.ones(len(w)))
    result = []
    calibration = []
    positions_log = []
    for col in df.filter(regex="^p_").columns:
        if df[col].isna().all():
            continue
        if not df[col].between(0, 1, inclusive="neither").all():
            raise ValueError(col)
        name = col[2:]
        p = sample[col].to_numpy()
        y = sample.win.to_numpy()
        b = (p - y) ** 2
        loss = -np.log(np.where(y, p, 1 - p))
        stats = dict(
            model=name,
            n=len(y),
            games=sample.gid.nunique(),
            weeks=len(periods),
            pushes=int(df.delta.eq(0).sum()),
            missing=int(df.delta.isna().sum()),
            brier=b.mean(),
            log_loss=loss.mean(),
            brier_ci=interval(boot_ratio(weekly(b), counts, draw)),
            loss_ci=interval(boot_ratio(weekly(loss), counts, draw)),
        )
        for ref in ("market", "v1"):
            if sample["p_" + ref].isna().any():
                continue
            diff = b - (sample["p_" + ref].to_numpy() - y) ** 2
            stats["delta_" + ref] = diff.mean()
            samples = boot_ratio(weekly(diff), counts, draw)
            stats[ref + "_ci"] = interval(samples)
            if ref == "market" and name == "hybrid":
                # Ten predeclared two-sided comparisons. Familywise sensitivity check.
                stats["adjusted_ci"] = list(np.quantile(samples, [0.0025, 0.9975]))
        bins = (p * 10).astype(int)
        ece = np.zeros(len(draw))
        stats["ece"] = 0.0
        for bucket in sorted(set(bins)):
            mask = bins == bucket
            err = weekly((p - y) * mask)
            ece += np.abs(err[draw].sum(axis=1))
            stats["ece"] += abs(err.sum()) / len(y)
            calibration.append(
                dict(
                    model=name,
                    lower=bucket / 10,
                    n=int(mask.sum()),
                    forecast=p[mask].mean(),
                    observed=y[mask].mean(),
                    ci=interval(boot_ratio(weekly(y * mask), weekly(mask), draw)),
                )
            )
        stats["ece_ci"] = interval(ece / counts[draw].sum(axis=1))
        ledger = positions(df, col)
        positions_log.extend(dict(model=name, **row) for row in ledger)
        stats.update(account(ledger, periods, draw))
        result.append(stats)
    return result, calibration, positions_log


def generate():
    data = pd.read_parquet(ROOT / "predictions.parquet")
    tables = [[], [], []]
    for (source, kind), panel in data.groupby(["source", "kind"]):
        for t, items in zip(tables, evaluate(panel)):
            t.extend(dict(source=source, market=kind, **item) for item in items)
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rows in zip(["metrics", "calibration", "paper"], tables):
        d = pd.DataFrame(rows)
        for k in list(d):
            if k.endswith("_ci") or k == "ci":
                d[[k + "_low", k + "_high"]] = pd.DataFrame(
                    [x if isinstance(x, list) else [None, None] for x in d.pop(k)]
                )
        d.to_csv(DEST / (name + ".csv"), index=False, float_format="%.8g")
    pd.DataFrame(
        json.loads((ROOT / "folds.json").read_text()),
        columns=[
            "market",
            "test_year",
            "train",
            "calibration",
            "test_including_missing",
        ],
    ).to_csv(DEST / "folds.csv", index=False)
    data.sort_values(["source", "kind", "gid", "player_id"]).to_csv(
        DEST / "predictions.csv.gz",
        index=False,
        float_format="%.10g",
        compression={"method": "gzip", "mtime": 0},
    )
    annual = []
    for (season, market), group in data[data.source == "NFL"].groupby(
        ["season", "kind"]
    ):
        scored = group[group.win.notna()]
        for col in scored.filter(regex="^p_").dropna(axis=1):
            p = scored[col]
            y = scored.win
            annual.append(
                dict(
                    season=season,
                    market=market,
                    model=col[2:],
                    n=len(y),
                    brier=((p - y) ** 2).mean(),
                    log_loss=-np.log(np.where(y, p, 1 - p)).mean(),
                )
            )
    pd.DataFrame(annual).to_csv(DEST / "annual.csv", index=False, float_format="%.8g")
    data[data.source != "NFL"][
        [
            "gid",
            "kind",
            "player_id",
            "line",
            "price",
            "other",
            "stamp",
            "published",
            "start",
            "odd_id",
            "other_id",
            "commit",
            "delta",
        ]
    ].to_csv(DEST / "observations.csv", index=False)


if __name__ == "__main__":
    generate()
