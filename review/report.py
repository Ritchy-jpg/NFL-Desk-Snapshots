"""Small public projections of the audit and append-only research questions."""

import re
from collections import Counter, defaultdict

from live.sources import stamp

QUESTIONS = {
    "role": (
        "Une hausse de rang précède-t-elle une sous-estimation du volume de courses ?",
        "Comparer à rôle stable et à effectif comparable, en séparant les annonces antérieures et postérieures à l’entrée.",
    ),
    "edge": (
        "Les PASS à EV de 0 à moins de 5 % précèdent-ils une ligne plus favorable à l’entrée ?",
        "Comparer à heure fixe et à marché identique, indépendamment du résultat sportif.",
    ),
    "price": (
        "Une amélioration du prix relatif peut-elle coexister avec un résultat défavorable ?",
        "Vérifier sur les clôtures admissibles et contrôler la dispersion par match.",
    ),
    "scenario": (
        "Le modèle sous-estime-t-il les volumes au sol quand le total reste sous la ligne ?",
        "Comparer les scénarios avec et sans baisse du rythme, sans intégrer le résultat dans les variables.",
    ),
}


def hypotheses(gid, rows, intel):
    """Fixed descriptive probes only. Keep both signs and missing evidence."""

    def example(r, **extra):
        return dict(
            gid=gid,
            cohort=r["cohort"],
            head=r["head"],
            key=r["key"],
            at=r["at"],
            line=r["line"],
            correct=r["correct"],
            **extra,
        )

    tests = defaultdict(list)
    totals = [r for r in rows if r["cohort"] == "CONFIRMED" and r["market"] == "total"]
    for r in rows:
        if r["market"] == "carries" and r["cohort"] == "CONFIRMED":
            error = r["point_error"]
            for note in intel:
                if note.get("pid") != r["pid"] or note["kind"] != "depth":
                    continue
                change = re.search(r"rang (\d+) → (\d+)", note["title"])
                if not change or int(change[1]) <= int(change[2]):
                    continue
                tests["role"].append(
                    (
                        None if error is None else error < 0,
                        example(
                            r,
                            error=error,
                            note=note["id"],
                            known=stamp(note["available"]).timestamp()
                            <= r["timestamp"],
                        ),
                    )
                )
            if totals and totals[0]["y"] == 0:
                tests["scenario"].append(
                    (
                        None if error is None else error < 0,
                        example(r, error=error, total=totals[0]["key"]),
                    )
                )
        m = r["movement"]
        if r["action"] == "PASS" and 0 <= r["ev"] < 0.05 and r["market"] != "moneyline":
            change = m["last_line"]
            tests["edge"].append(
                (None if change is None else change > 0, example(r, move=change))
            )
        if m["last_price"] is not None and m["last_price"] > 0:
            tests["price"].append(
                (
                    None if r["correct"] is None else not r["correct"],
                    example(r, move=m["last_price"]),
                )
            )
    return {
        key: dict(
            support=[e for b, e in items if b is True],
            counter=[e for b, e in items if b is False],
            unknown=[e for b, e in items if b is None],
        )
        for key, items in tests.items()
    }


def journal(games):
    register = []
    for key, (description, test) in QUESTIONS.items():
        evidence = {
            name: [x for g in games for x in g["hypotheses"].get(key, {}).get(name, [])]
            for name in ("support", "counter", "unknown")
        }
        register.append(
            dict(
                id=key,
                description=description,
                test=test,
                confidence="exploratoire · aucune règle validée",
                games=len(
                    {
                        x["gid"]
                        for name in ("support", "counter")
                        for x in evidence[name]
                    }
                ),
                **evidence,
            )
        )
    return register


def compact(p):
    v = p["models"]["hybrid"]
    ridge = p["models"].get("ridge", {})
    return {
        k: p[k]
        for k in (
            "cohort",
            "by",
            "value",
            "n",
            "contracts",
            "scored",
            "paper",
            "settled",
            "roi",
            "side_hit",
            "closing_coverage",
            "disputed",
        )
    } | dict(
        brier=v["brier"],
        v2_n=v["n"],
        ece=v["ece"],
        loss=v["log_loss"],
        mae=ridge.get("mae"),
        bias=ridge.get("bias"),
        rmse=ridge.get("rmse"),
        pm=p["paired"]["Polymarket"]["Polymarket"]["brier"],
        pm_n=p["paired"]["Polymarket"]["hybrid"]["n"],
        paired=p["paired"]["Polymarket"]["hybrid"]["brier"],
        gp=p["paired"]["GP"]["GP"]["brier"],
        official=p["moves"]["official"]["mean"],
        price=p["moves"]["last_price"],
        line=p["moves"]["last_line"],
    )


def select(parts):
    return [
        compact(p)
        for p in parts
        if p["by"] in ("all", "market", "ev", "horizon")
        and (p["cohort"] != "OBS" or p["by"] == "all")
    ]


def summary(gid, result, case, rows, parts, players):
    primary = [r for r in rows if r["cohort"] != "OBS"]
    signals = []
    for r in primary:
        info = {
            k: r[k]
            for k in (
                "player",
                "market",
                "cohort",
                "decision",
                "price",
                "ev",
                "p",
                "at",
                "line",
                "positive",
                "point_error",
                "actual",
                "proof",
                "correct",
                "decomposition",
                "movement",
                "intel_before",
                "conflict",
            )
        }
        info.update(projection=r["projections"].get("ridge"))
        info["usage"] = players.get(r["pid"], {}).get("shares", {})
        signals.append(info)
    g = result["game"]
    intel = [
        {k: i.get(k) for k in ("title", "kind", "source", "available", "level")}
        for i in case["intel"]
    ]
    return dict(
        gid=gid,
        away=int(g["away_score"]),
        home=int(g["home_score"]),
        signals=signals,
        scores=select(parts),
        intel=intel,
        players=len(players),
        verified=sum(v["proof"] == "ok" for v in players.values()),
        quality=Counter(r["quality"] for r in rows if r["cohort"] == "OBS"),
        gaps=Counter(
            r["movement"]["missing"] for r in primary if r["movement"]["missing"]
        ),
    )


def bulletin(item, weekly=False):
    if weekly:
        label = f"Semaine {item['week']} · {item['count']}/{item['expected']} matchs"
    else:
        _, _, a, h = item["gid"].split("_")
        label = f"{a} {item['away']} – {item['home']} {h}"
    lines = ["ASTRA REVIEW · NFL · PAPER uniquement", label]
    for p in item["scores"]:
        if p["by"] != "all" or p["cohort"] == "OBS":
            continue
        text = f"{p['cohort']} · {p['scored']}/{p['n']} évaluables"
        if p["brier"] is not None:
            text += f" · Brier {p['brier']:.3f}"
        if p["paper"]:
            text += f" · PAPER réglées {p['settled']}/{p['paper']}"
            if p["roi"] is not None:
                text += f" · ROI registre {p['roi']:+.1%}"
        lines.append(text)
    if not weekly:
        papers = [r for r in item["signals"] if r["decision"] == "PAPER"]
        for r in papers:
            side = "Plus de" if r["positive"] else "Moins de"
            labels = {
                "rushing_yards": "yards au sol",
                "total": "total du match",
                "receptions": "réceptions",
            }
            value = "indéterminé" if r["actual"] is None else str(r["actual"])
            lines.append(
                f"{r['player'] or 'Match'} · {labels.get(r['market'], r['market'])} · {side} {r['line']} · réalisé {value}"
            )
        closed = sum(r["movement"]["official"] is not None for r in papers)
        lines.append(
            f"Joueurs vérifiés {item['verified']}/{item['players']} · CLV officielle {closed}/{len(papers)} PAPER"
        )
    missed = [p for p in item["scores"] if p["by"] == "ev"]
    if missed:
        lines.append(
            "PASS et WATCH · mouvements de ligne observés "
            + str(sum(p["line"]["up"] for p in missed))
            + " favorables, "
            + str(sum(p["line"]["down"] for p in missed))
            + " défavorables."
        )
    lines += [
        "Conditions GP incertaines · aucune mise sur PASS ou WATCH.",
        "https://ritchy-jpg.github.io/NFL-Desk-Snapshots/#review",
    ]
    return "\n".join(lines)
