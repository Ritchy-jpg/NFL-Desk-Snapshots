"""Portable, inert V2 coefficients. The production process cannot fit a model."""

import bisect
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).parent
PRIORITY = ("receptions", "total", "rushing_yards")
TEAMS = ("moneyline", "spread", "total")


def frozen():
    content = (HERE / "v2.json.gz").read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if digest != (HERE / "v2.sha256").read_text().strip():
        raise ValueError("V2 lock")
    return json.loads(gzip.decompress(content)), digest


def clip(x):
    if not math.isfinite(x):
        raise ValueError("invalid prediction")
    return max(0.001, min(0.999, x))


def linear_or_tree(m, x):
    values = [x.get(k) for k in m["cols"]]
    if "trees" in m:
        result = m["base"]
        for tree in m["trees"]:
            node = tree[0]
            while len(node) > 1:
                i, t, missing, left, right = node
                v = values[i]
                node = tree[left if (missing if v is None else v <= t) else right]
            result += node[0]
        return result
    return m["bias"] + sum(
        w * ((v if v is not None else m["impute"][j]) - mu) / scale
        for j, (v, w, mu, scale) in enumerate(
            zip(values, m["coef"], m["center"], m["scale"])
        )
    )


def predict(models, kind, x, line, market):
    x = dict(x, line=line)
    probs = {"flat": 0.5}
    projections = {}
    for name, m in models[kind].items():
        if kind in TEAMS:
            score = linear_or_tree(m, x)
            a, b = m["cal"]
            probs[name] = clip(1 / (1 + math.exp(-max(-600, min(600, a * score + b)))))
        else:
            mu = linear_or_tree(m, x) if "cols" in m else x[m["field"]]
            projections[name] = mu
            residual = m["residual"]
            n = len(residual)
            probs[name] = clip(
                (n - bisect.bisect_right(residual, line - mu) + 1) / (n + 2)
            )
    if kind in TEAMS:
        delta = x["scoring"] + (-line if kind == "total" else line)
        probs["v1"] = clip((1 + math.erf(delta / (14 * math.sqrt(2)))) / 2)
    else:
        past = [
            x[f"{kind}_lag{i}"]
            for i in range(1, 9)
            if x.get(f"{kind}_lag{i}") is not None
        ]
        probs["v1"] = (1 + sum(v > line for v in past)) / (2 + len(past))
    if market is not None:
        p = clip(market)
        r = probs["ridge"]
        probs["hybrid"] = 1 / (1 + ((1 - p) / p) ** 0.75 * ((1 - r) / r) ** 0.25)
    return probs, projections
