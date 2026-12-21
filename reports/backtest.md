# ASTRA NFL · Évaluation rétrospective

2026-12-21T21:51:03.200935+00:00

Saisons régulières. Une ligne par match et marché principal, côté domicile ou over. Les props correspondent au premier prix bilatéral horodaté par joueur, statistique, match et seuil. Un résultat nul sur la ligne est exclu des scores binaires.

Les colonnes appariées donnent le modèle puis le marché sans marge. Un écart de Brier positif favorise le marché. IC descriptif à 95 % par bootstrap de matchs, 1 000 tirages, graine 20261221. Les matchs impliquant les mêmes équipes ne sont pas indépendants.

| Échantillon | N | Brier | Log loss | Δ Brier | IC 95 % |
|---|---:|---|---|---:|---|
| all moneyline | 1035 | 0.2246 / 0.2101 | 0.6400 / 0.6077 | +0.0145 | +0.0084 à +0.0205 |
| all spread | 1012 | 0.2622 / 0.2501 | 0.7193 / 0.6933 | +0.0121 | +0.0058 à +0.0183 |
| all total | 1033 | 0.2572 / 0.2501 | 0.7087 / 0.6934 | +0.0071 | +0.0012 à +0.0131 |
| 2023 moneyline | 272 | 0.2269 / 0.2187 | 0.6453 / 0.6273 | +0.0082 | -0.0020 à +0.0172 |
| 2023 spread | 258 | 0.2577 / 0.2500 | 0.7096 / 0.6931 | +0.0077 | -0.0029 à +0.0184 |
| 2023 total | 270 | 0.2568 / 0.2501 | 0.7076 / 0.6933 | +0.0067 | -0.0041 à +0.0183 |
| 2024 moneyline | 272 | 0.2271 / 0.2002 | 0.6455 / 0.5875 | +0.0270 | +0.0140 à +0.0401 |
| 2024 spread | 268 | 0.2639 / 0.2511 | 0.7231 / 0.6953 | +0.0128 | -0.0013 à +0.0272 |
| 2024 total | 269 | 0.2545 / 0.2498 | 0.7029 / 0.6927 | +0.0047 | -0.0050 à +0.0152 |
| 2025 moneyline | 271 | 0.2242 / 0.2121 | 0.6386 / 0.6094 | +0.0121 | +0.0005 à +0.0240 |
| 2025 spread | 271 | 0.2627 / 0.2496 | 0.7209 / 0.6923 | +0.0131 | +0.0010 à +0.0249 |
| 2025 total | 272 | 0.2533 / 0.2504 | 0.7005 / 0.6940 | +0.0029 | -0.0090 à +0.0137 |
| 2026 moneyline | 220 | 0.2191 / 0.2094 | 0.6281 / 0.6061 | +0.0096 | -0.0041 à +0.0225 |
| 2026 spread | 215 | 0.2648 / 0.2496 | 0.7241 / 0.6924 | +0.0152 | +0.0019 à +0.0268 |
| 2026 total | 222 | 0.2658 / 0.2502 | 0.7269 / 0.6936 | +0.0156 | +0.0015 à +0.0296 |
| passing_yards | 671 | 0.2947 / 0.2500 | 0.7904 / 0.6931 | +0.0447 | +0.0213 à +0.0704 |
| rushing_yards | 1289 | 0.2558 / 0.2480 | 0.7100 / 0.6885 | +0.0078 | -0.0044 à +0.0204 |
| receiving_yards | 0 | — | — | — | — |
| receptions | 1176 | 0.2600 / 0.2460 | 0.7188 / 0.6852 | +0.0140 | +0.0051 à +0.0237 |
| carries | 664 | 0.2697 / 0.2463 | 0.7450 / 0.6855 | +0.0234 | +0.0052 à +0.0422 |
| touchdowns | 0 | — | — | — | — |

## Portefeuille rétrospectif indépendant

Moneyline domicile, 500 € virtuels, 10 € par position. 286 positions, solde final 199.86 €, drawdown maximal 436.14 €.
ROI simulé -10.49%.
Aucun ordre réel. Les prix nflverse historiques ne prouvent pas la disponibilité du prix à un instant donné. CLV historique indisponible.

## Projections joueurs depuis 2025

| Statistique | N | Erreur absolue moyenne |
|---|---:|---:|
| passing_yards | 1141 | 63.801 |
| rushing_yards | 5641 | 12.325 |
| carries | 5720 | 2.070 |
| touchdowns | 6752 | 0.426 |
| receiving_yards | 8535 | 16.946 |
| receptions | 8536 | 1.285 |

## Couverture et traçabilité

Archives GP {'no_time': 134, 'files': 54, 'no_result': 205}

Les saisons et les seuils ne sont pas des échantillons indépendants. Aucun ajustement de stratégie sur ces résultats. Voir README pour les règles et les limites.

Empreintes SHA-256 des entrées du rapport courant

- games.csv `d74123b778562e1bc7db63f2448a317234dd7fbf698365fd1fbad881ef6b4157`
- player2024.csv `c5157f045df4dfefe25ebe915f54980d712299551fa27e4c8cd48a2be5d0518e`
- player2025.csv `a188e8e99a825beb9c7a4f54b56c02cb224ecb9e9cb371f62bb85d2feb97d861`
- player2026.csv `1323e9a0f52b66818462bdad24cbe8ad0ab242dc3d79240449b6d52703327a31`
- injuries2026.csv `f8acc824b73d5fab5f4fd266459a2cb76dfe449711e4282f52d3fc48c5a369ba`
- gp_main_nfl_latest.csv `fe4003daa71600912c92e6ba93219d33df89cd69f5a3faf29c4e5309a22068ff`
- gp_native_nfl_latest.csv `011c1accb6d06cbe7455c17216b79810ffc52bebc16bd9540e1817e3096b61d5`
- pinnacle_nfl_board.csv `be54bcd1629fccf4e32083f1c16c07678fa1c51d312a64b02cb1ed14e581adce`
- pinnacle_nfl_metadata.json `8934f8bddaf027e373b8ae23de9f1026c3c47995cc2ae1aa1d1a4af66f56666d`
- gp_nfl_manifest.json `bfbf10ac65d47c421385a0b9f8d3a0674c996ca4df129169bf1a2113dddabed4`
