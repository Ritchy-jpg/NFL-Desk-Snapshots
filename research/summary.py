"""French, auditable scorecard with complete numerical results in CSV files."""

import json

import pandas as pd

from .evaluate import DEST
from .inputs import ROOT


def num(x, prec=4):
    return "—" if pd.isna(x) else f"{x:.{prec}f}"


def write_summary():
    d = pd.read_csv(DEST / "metrics.csv")
    coverage = json.loads((ROOT / "player_coverage.json").read_text())
    archive = json.loads((ROOT / "offers.json").read_text())["coverage"]
    lines = [
        "# ASTRA V2 · Résultats chronologiques NFL",
        "",
        "Saisons de test rétrospectif 2023 à 2026, arrêt à la semaine 14 de 2026. La réserve prospective des semaines 16 à 18 reste intacte. Aucune opération réelle.",
        "",
        "La différence de Brier est calculée contre le marché sur les mêmes lignes. Une valeur négative favorise le modèle. Les intervalles à 95 % rééchantillonnent les semaines entières. Les prédictions sont conditionnelles à une décision hors push. Le nombre de décisions exclut les données de résultat absentes.",
        "",
        "## Critère principal · hybride régularisé",
        "",
        "| Prix | Marché | N | Brier marché | Brier V1 | Brier V2 | Δ et IC 95 % | Log loss V2 | ECE V2 |",
        "|---|---|---:|---:|---:|---:|---|---:|---:|",
    ]
    for (source, market), panel in d.groupby(["source", "market"]):
        v = panel.set_index("model")
        if "hybrid" not in v.index:
            continue
        r = v.loc["hybrid"]
        lines.append(
            f"| {source} | {market} | {int(r.n)} | {num(v.loc['market'].brier)} | {num(v.loc['v1'].brier)} | {num(r.brier)} | {num(r.delta_market)} [{num(r.market_ci_low)}, {num(r.market_ci_high)}] | {num(r.log_loss)} | {num(r.ece)} |"
        )
    lines += [
        "",
        "## Toutes les variantes",
        "",
        "NFL désigne les cotes historiques nflverse non horodatées. GP désigne les prix Golden Palace horodatés. GP-single ne permet aucune estimation bilatérale du marché. Les deux séries ne sont jamais additionnées. Le rendement net simulé retranche un stress de 0,10 € par décision à une mise virtuelle de 10 €. Le coût réel est inconnu. Un tiret indique une valeur non mesurable. DD est la baisse maximale du solde aux fins de semaines. Les scénarios partagent des observations et ne constituent pas un portefeuille cumulé.",
    ]
    for (source, market), panel in d.groupby(["source", "market"]):
        r = panel.iloc[0]
        lines += [
            "",
            f"### {source} · {market}",
            "",
            f"{int(r.n)} décisions, {int(r.games)} matchs avec résultats, {int(r.weeks)} semaines, {int(r.pushes)} pushes, {int(r.missing)} résultats absents.",
            "",
            "| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |",
            "|---|---:|---:|---:|---:|---:|---|---:|",
        ]
        for v in panel.itertuples():
            roi = (
                "—"
                if not v.bets
                else f"{v.net:.1%} [{v.roi_ci_low:.1%}, {v.roi_ci_high:.1%}]"
            )
            if v.bets and pd.isna(v.roi_ci_low):
                roi = f"{v.net:.1%} [—]"
            lines.append(
                f"| {v.model} | {num(v.brier)} | {num(v.log_loss)} | {num(v.ece)} | {v.bets} | {v.unresolved} | {roi} | {num(v.drawdown, 2)} |"
            )
    lines += [
        "",
        "## Traçabilité",
        "",
        f"{archive['commits']} révisions GP, {archive['unclocked']} sans heure source explicite, {archive['contracts']} contrats retenus avant identification des joueurs. {coverage['ambiguous_or_unknown']} identités inconnues ou ambiguës. {coverage['missing_stats']} contrats identifiés sans observation statistique, avant filtrage des historiques insuffisants. {coverage['snap_rows']} lignes de snaps rapprochées sur {coverage['weekly_rows']} lignes statistiques.",
        "",
        "Les intervalles peuvent être dégénérés sur quelques positions. Les données GP ne couvrent que cinq ou six semaines. Gains virtuels et baisses de Brier isolés ne valident pas une stratégie.",
        "",
        "[Protocole](../../research/PROTOCOL.md) · [Méthode](../../research/README.md) · [Tous les intervalles](metrics.csv) · [Calibration](calibration.csv) · [Années](annual.csv) · [Découpages](folds.csv) · [Prix GP](observations.csv) · [Positions](paper.csv) · [Prédictions](predictions.csv.gz)",
    ]
    (DEST / "README.md").write_text("\n".join(lines) + "\n")
