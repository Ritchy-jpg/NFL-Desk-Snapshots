"""Generate reproducible Markdown from the actual ledgers and scored rows."""

import json
from pathlib import Path

from .models import uncertainty


def summary(root):
    def load(name):
        return json.loads((root / (name + ".json")).read_text())

    d = load("status")
    s = d["simulation"]
    props = load("prop_scores")
    rows = load("backtest")
    prows = load("prop_results")
    lines = [
        "# ASTRA NFL · Évaluation rétrospective",
        "",
        d["asof"],
        "",
        "Saisons régulières. Une ligne par match et marché principal, côté domicile ou over. Les props correspondent au premier prix bilatéral horodaté par joueur, statistique, match et seuil. Un résultat nul sur la ligne est exclu des scores binaires.",
        "",
        "Les colonnes appariées donnent le modèle puis le marché sans marge. Un écart de Brier positif favorise le marché. IC descriptif à 95 % par bootstrap de matchs, 1 000 tirages, graine 20261221. Les matchs impliquant les mêmes équipes ne sont pas indépendants.",
        "",
        "| Échantillon | N | Brier | Log loss | Δ Brier | IC 95 % |",
        "|---|---:|---|---|---:|---|",
    ]
    for key, v in {**d["scores"], **props["scores"]}.items():
        a, b = v["model"], v["market_p"]
        if not a["n"]:
            lines.append(f"| {key} | 0 | — | — | — | — |")
            continue
        if " " in key:
            year, kind = key.split()
            sample = [
                r
                for r in rows
                if r["market"] == kind and year in ("all", str(r["season"]))
            ]
        else:
            sample = [r for r in prows if r["market"] == key]
        assert sum(r["win"] is not None for r in sample) == a["n"]
        ci = uncertainty(sample)
        bounds = f"{ci['low']:+.4f} à {ci['high']:+.4f}" if ci else "—"
        lines.append(
            f"| {key} | {a['n']} | {a['brier']:.4f} / {b['brier']:.4f} | {a['log_loss']:.4f} / {b['log_loss']:.4f} | {a['brier'] - b['brier']:+.4f} | {bounds} |"
        )
    lines += [
        "",
        "## Portefeuille rétrospectif indépendant",
        "",
        f"Moneyline domicile, 500 € virtuels, 10 € par position. {s['n']} positions, solde final {s['balance']:.2f} €, drawdown maximal {s['drawdown']:.2f} €.",
        f"ROI simulé {s['roi']:.2%}." if s["roi"] is not None else "ROI indisponible.",
        "Aucun ordre réel. Les prix nflverse historiques ne prouvent pas la disponibilité du prix à un instant donné. CLV historique indisponible.",
        "",
        "## Projections joueurs depuis 2025",
        "",
        "| Statistique | N | Erreur absolue moyenne |",
        "|---|---:|---:|",
    ]
    for kind, v in d["players"].items():
        lines.append(f"| {kind} | {v['n']} | {v['mae']:.3f} |")
    lines += [
        "",
        "## Couverture et traçabilité",
        "",
        "Archives GP " + str(props["coverage"]),
        "",
        "Les saisons et les seuils ne sont pas des échantillons indépendants. Aucun ajustement de stratégie sur ces résultats. Voir README pour les règles et les limites.",
        "",
        "Empreintes SHA-256 des entrées du rapport courant",
        "",
    ]
    lines.extend(f"- {k} `{v}`" for k, v in d["hashes"].items())
    (root / "backtest.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    summary(Path(".astra"))
