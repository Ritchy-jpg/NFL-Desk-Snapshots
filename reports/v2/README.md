# ASTRA V2 · Résultats chronologiques NFL

Saisons de test rétrospectif 2023 à 2026, arrêt à la semaine 14 de 2026. La réserve prospective des semaines 16 à 18 reste intacte. Aucune opération réelle.

La différence de Brier est calculée contre le marché sur les mêmes lignes. Une valeur négative favorise le modèle. Les intervalles à 95 % rééchantillonnent les semaines entières. Les prédictions sont conditionnelles à une décision hors push. Le nombre de décisions exclut les données de résultat absentes.

## Critère principal · hybride régularisé

| Prix | Marché | N | Brier marché | Brier V1 | Brier V2 | Δ et IC 95 % | Log loss V2 | ECE V2 |
|---|---|---:|---:|---:|---:|---|---:|---:|
| GP | carries | 113 | 0.2482 | 0.2785 | 0.2624 | 0.0141 [0.0033, 0.0256] | 0.7191 | 0.1068 |
| GP | moneyline | 20 | 0.1618 | 0.2132 | 0.1683 | 0.0065 [0.0024, 0.0093] | 0.5197 | 0.1599 |
| GP | passing_yards | 38 | 0.2504 | 0.2729 | 0.2569 | 0.0064 [-0.0118, 0.0226] | 0.7069 | 0.1439 |
| GP | receptions | 252 | 0.2474 | 0.2577 | 0.2430 | -0.0044 [-0.0136, 0.0017] | 0.6788 | 0.0582 |
| GP | rushing_yards | 116 | 0.2473 | 0.2486 | 0.2528 | 0.0054 [-0.0032, 0.0190] | 0.6984 | 0.1304 |
| GP | spread | 20 | 0.2478 | 0.3025 | 0.2483 | 0.0005 [-0.0032, 0.0041] | 0.6897 | 0.0906 |
| GP | total | 21 | 0.2487 | 0.2798 | 0.2470 | -0.0017 [-0.0036, 0.0023] | 0.6871 | 0.1611 |
| NFL | moneyline | 1022 | 0.2101 | 0.2248 | 0.2113 | 0.0013 [0.0001, 0.0024] | 0.6105 | 0.0501 |
| NFL | spread | 998 | 0.2501 | 0.2622 | 0.2502 | 0.0001 [-0.0003, 0.0006] | 0.6935 | 0.0037 |
| NFL | total | 1019 | 0.2501 | 0.2567 | 0.2497 | -0.0004 [-0.0012, 0.0005] | 0.6926 | 0.0157 |

## Toutes les variantes

NFL désigne les cotes historiques nflverse non horodatées. GP désigne les prix Golden Palace horodatés. GP-single ne permet aucune estimation bilatérale du marché. Les deux séries ne sont jamais additionnées. Le rendement net simulé retranche un stress de 0,10 € par décision à une mise virtuelle de 10 €. Le coût réel est inconnu. Un tiret indique une valeur non mesurable. DD est la baisse maximale du solde aux fins de semaines. Les scénarios partagent des observations et ne constituent pas un portefeuille cumulé.

### GP · carries

113 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 3 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0310 | 7 | 0 | -67.4% [-101.0%, -6.4%] | 50.50 |
| market | 0.2482 | 0.6894 | 0.0373 | 0 | 0 | — | — |
| v1 | 0.2785 | 0.7603 | 0.1795 | 18 | 1 | -25.0% [-60.3%, 21.1%] | 53.02 |
| ridge | 0.3677 | 1.0863 | 0.3441 | 17 | 2 | -30.4% [-53.9%, 18.5%] | 61.55 |
| trees | 0.3341 | 1.0127 | 0.2820 | 17 | 2 | -7.6% [-52.5%, 54.7%] | 57.98 |
| hybrid | 0.2624 | 0.7191 | 0.1068 | 17 | 2 | -24.3% [-72.4%, 32.0%] | 73.88 |
| mean | 0.3935 | 1.1793 | 0.3712 | 17 | 2 | -30.8% [-67.9%, 8.1%] | 68.08 |
| opportunity | 0.3711 | 1.1123 | 0.3386 | 17 | 2 | -6.4% [-37.5%, 36.2%] | 38.45 |

### GP · moneyline

20 décisions, 20 matchs avec résultats, 5 semaines, 0 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0000 | 17 | 0 | -57.5% [-75.4%, -51.0%] | 97.70 |
| market | 0.1618 | 0.5041 | 0.2100 | 0 | 0 | — | — |
| v1 | 0.2132 | 0.6174 | 0.2370 | 14 | 0 | -101.0% [-101.0%, -101.0%] | 141.40 |
| elo | 0.1831 | 0.5522 | 0.1634 | 12 | 0 | -45.2% [-78.0%, -1.0%] | 56.80 |
| epa | 0.2008 | 0.5897 | 0.1635 | 9 | 0 | -84.3% [-101.0%, -36.7%] | 75.90 |
| splits | 0.1955 | 0.5786 | 0.1606 | 8 | 0 | -82.2% [-101.0%, -36.7%] | 65.80 |
| success | 0.2046 | 0.5986 | 0.1509 | 9 | 0 | -84.3% [-101.0%, -36.7%] | 75.90 |
| pace | 0.2405 | 0.6739 | 0.0498 | 15 | 0 | -51.7% [-68.1%, -44.8%] | 77.50 |
| redzone | 0.2509 | 0.6955 | 0.1651 | 12 | 0 | -41.8% [-80.2%, -9.6%] | 50.20 |
| qb | 0.2464 | 0.6858 | 0.2354 | 13 | 0 | -68.7% [-101.0%, -26.8%] | 89.30 |
| ridge | 0.1948 | 0.5774 | 0.0903 | 7 | 0 | -101.0% [-101.0%, -101.0%] | 70.70 |
| health | 0.1949 | 0.5775 | 0.0905 | 8 | 0 | -101.0% [-101.0%, -101.0%] | 80.80 |
| trees | 0.1820 | 0.5513 | 0.1275 | 9 | 0 | -74.3% [-101.0%, -32.4%] | 66.90 |
| hybrid | 0.1683 | 0.5197 | 0.1599 | 1 | 0 | -101.0% [—] | 10.10 |

### GP · passing_yards

38 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.1053 | 0 | 0 | — | — |
| market | 0.2504 | 0.6940 | 0.1018 | 0 | 0 | — | — |
| v1 | 0.2729 | 0.7475 | 0.1395 | 18 | 0 | -30.4% [-75.3%, 23.1%] | 85.20 |
| ridge | 0.2989 | 0.8004 | 0.2696 | 17 | 0 | -47.3% [-78.1%, 3.8%] | 88.60 |
| trees | 0.2758 | 0.7484 | 0.1941 | 19 | 0 | -24.7% [-53.8%, 7.7%] | 55.13 |
| hybrid | 0.2569 | 0.7069 | 0.1439 | 2 | 0 | -9.3% [-101.0%, 82.3%] | 10.10 |
| mean | 0.2801 | 0.7918 | 0.1729 | 19 | 0 | -5.2% [-35.5%, 33.2%] | 40.97 |
| opportunity | 0.3008 | 0.8382 | 0.2049 | 19 | 0 | -15.2% [-44.0%, 30.8%] | 40.97 |

### GP · receptions

252 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 16 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0159 | 14 | 5 | -15.6% [-78.5%, 41.9%] | 48.20 |
| market | 0.2474 | 0.6879 | 0.0371 | 0 | 0 | — | — |
| v1 | 0.2577 | 0.7140 | 0.1154 | 18 | 1 | 22.4% [-57.5%, 76.3%] | 49.70 |
| ridge | 0.2508 | 0.6975 | 0.0961 | 18 | 1 | 24.9% [-20.4%, 73.2%] | 11.80 |
| trees | 0.2542 | 0.7072 | 0.1331 | 17 | 2 | -13.9% [-70.6%, 54.1%] | 53.88 |
| hybrid | 0.2430 | 0.6788 | 0.0582 | 14 | 1 | 37.7% [3.3%, 89.9%] | 1.70 |
| mean | 0.2610 | 0.7199 | 0.1380 | 18 | 1 | 10.5% [-28.7%, 55.7%] | 16.29 |
| opportunity | 0.2631 | 0.7249 | 0.1260 | 17 | 2 | 3.4% [-27.2%, 55.8%] | 21.90 |

### GP · rushing_yards

116 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 4 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0259 | 3 | 0 | 65.7% [—] | 0.00 |
| market | 0.2473 | 0.6883 | 0.0534 | 0 | 0 | — | — |
| v1 | 0.2486 | 0.6955 | 0.0532 | 16 | 3 | 0.5% [-41.0%, 28.6%] | 14.17 |
| ridge | 0.3141 | 0.8588 | 0.2481 | 16 | 3 | 32.4% [-16.4%, 66.4%] | 10.10 |
| trees | 0.3352 | 0.9079 | 0.3209 | 15 | 4 | 7.5% [-40.1%, 62.1%] | 27.97 |
| hybrid | 0.2528 | 0.6984 | 0.1304 | 16 | 3 | 32.4% [-16.4%, 66.4%] | 10.10 |
| mean | 0.3101 | 0.8703 | 0.2515 | 15 | 4 | -16.1% [-59.8%, 30.6%] | 45.27 |
| opportunity | 0.3121 | 0.8657 | 0.2526 | 16 | 3 | -21.4% [-48.6%, 0.6%] | 37.37 |

### GP · spread

20 décisions, 20 matchs avec résultats, 5 semaines, 0 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0500 | 0 | 0 | — | — |
| market | 0.2478 | 0.6887 | 0.0590 | 0 | 0 | — | — |
| v1 | 0.3025 | 0.8001 | 0.3603 | 8 | 0 | -101.0% [-101.0%, -101.0%] | 80.80 |
| elo | 0.2499 | 0.6930 | 0.0978 | 0 | 0 | — | — |
| epa | 0.2496 | 0.6924 | 0.0481 | 0 | 0 | — | — |
| splits | 0.2489 | 0.6909 | 0.1460 | 0 | 0 | — | — |
| success | 0.2509 | 0.6950 | 0.1092 | 0 | 0 | — | — |
| pace | 0.2467 | 0.6865 | 0.0710 | 0 | 0 | — | — |
| redzone | 0.2503 | 0.6938 | 0.0480 | 0 | 0 | — | — |
| qb | 0.2487 | 0.6906 | 0.2476 | 0 | 0 | — | — |
| ridge | 0.2510 | 0.6951 | 0.0526 | 1 | 0 | -101.0% [—] | 10.10 |
| health | 0.2521 | 0.6973 | 0.0522 | 0 | 0 | — | — |
| trees | 0.2512 | 0.6956 | 0.0560 | 0 | 0 | — | — |
| hybrid | 0.2483 | 0.6897 | 0.0906 | 0 | 0 | — | — |

### GP · total

21 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.1190 | 0 | 0 | — | — |
| market | 0.2487 | 0.6905 | 0.1204 | 0 | 0 | — | — |
| v1 | 0.2798 | 0.7565 | 0.1948 | 13 | 0 | -31.3% [-75.3%, 7.3%] | 40.63 |
| elo | 0.2468 | 0.6867 | 0.0975 | 0 | 0 | — | — |
| epa | 0.2452 | 0.6835 | 0.0986 | 0 | 0 | — | — |
| splits | 0.2439 | 0.6809 | 0.2466 | 0 | 0 | — | — |
| success | 0.2452 | 0.6835 | 0.1003 | 0 | 0 | — | — |
| pace | 0.2450 | 0.6832 | 0.0974 | 0 | 0 | — | — |
| redzone | 0.2440 | 0.6811 | 0.1011 | 0 | 0 | — | — |
| qb | 0.2461 | 0.6854 | 0.0967 | 0 | 0 | — | — |
| ridge | 0.2423 | 0.6778 | 0.0979 | 0 | 0 | — | — |
| health | 0.2426 | 0.6783 | 0.0979 | 0 | 0 | — | — |
| trees | 0.2471 | 0.6874 | 0.1089 | 0 | 0 | — | — |
| hybrid | 0.2470 | 0.6871 | 0.1611 | 0 | 0 | — | — |

### GP-single · receiving_yards

252 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 15 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.1111 | 17 | 2 | 22.5% [-84.0%, 174.0%] | 50.50 |
| v1 | 0.2370 | 0.6708 | 0.0951 | 19 | 0 | 45.2% [-45.5%, 141.3%] | 20.40 |
| ridge | 0.2393 | 0.6780 | 0.0803 | 17 | 2 | 69.2% [2.0%, 142.3%] | 10.10 |
| trees | 0.2413 | 0.6906 | 0.0718 | 17 | 2 | 69.2% [2.0%, 142.3%] | 10.10 |
| mean | 0.2571 | 0.7231 | 0.1505 | 18 | 1 | -1.7% [-58.9%, 70.0%] | 39.10 |
| opportunity | 0.2514 | 0.7214 | 0.1138 | 18 | 1 | 11.7% [-43.5%, 77.0%] | 39.10 |

### GP-single · touchdowns

374 décisions, 21 matchs avec résultats, 6 semaines, 0 pushes, 51 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.2861 | 12 | 7 | -101.0% [-101.0%, -101.0%] | 121.20 |
| v1 | 0.1701 | 0.5224 | 0.0908 | 11 | 8 | -101.0% [-101.0%, -101.0%] | 111.10 |
| ridge | 0.1655 | 0.5132 | 0.0287 | 12 | 7 | -101.0% [-101.0%, -101.0%] | 121.20 |
| trees | 0.1665 | 0.5170 | 0.0287 | 11 | 8 | -101.0% [-101.0%, -101.0%] | 111.10 |
| mean | 0.1642 | 0.5230 | 0.0385 | 10 | 9 | -101.0% [-101.0%, -101.0%] | 101.00 |
| opportunity | 0.1718 | 0.5504 | 0.0421 | 10 | 9 | -101.0% [-101.0%, -101.0%] | 101.00 |

### NFL · moneyline

1022 décisions, 1022 matchs avec résultats, 68 semaines, 2 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0391 | 340 | 0 | -11.3% [-26.2%, 3.6%] | 414.80 |
| market | 0.2101 | 0.6076 | 0.0255 | 0 | 0 | — | — |
| v1 | 0.2248 | 0.6403 | 0.0515 | 340 | 0 | 1.0% [-14.7%, 16.1%] | 237.95 |
| elo | 0.2259 | 0.6434 | 0.0296 | 339 | 0 | -7.6% [-21.9%, 6.8%] | 391.99 |
| epa | 0.2271 | 0.6451 | 0.0198 | 340 | 0 | -9.4% [-23.3%, 4.9%] | 445.00 |
| splits | 0.2274 | 0.6456 | 0.0230 | 339 | 0 | -9.4% [-23.5%, 5.7%] | 387.76 |
| success | 0.2273 | 0.6456 | 0.0187 | 340 | 0 | -8.7% [-22.0%, 4.5%] | 398.51 |
| pace | 0.2408 | 0.6742 | 0.0353 | 340 | 0 | -1.0% [-15.6%, 15.0%] | 306.74 |
| redzone | 0.2332 | 0.6580 | 0.0365 | 340 | 0 | -2.9% [-18.6%, 12.7%] | 330.20 |
| qb | 0.2371 | 0.6672 | 0.0473 | 340 | 0 | -11.1% [-27.0%, 5.7%] | 382.71 |
| ridge | 0.2237 | 0.6377 | 0.0372 | 338 | 0 | -11.5% [-26.8%, 4.2%] | 465.91 |
| health | 0.2225 | 0.6353 | 0.0499 | 177 | 0 | -28.1% [-45.9%, -9.2%] | 497.55 |
| trees | 0.2243 | 0.6397 | 0.0305 | 340 | 0 | -2.7% [-19.6%, 13.6%] | 303.24 |
| hybrid | 0.2113 | 0.6105 | 0.0501 | 175 | 0 | -5.1% [-28.3%, 18.5%] | 351.95 |

### NFL · spread

998 décisions, 998 matchs avec résultats, 68 semaines, 26 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0030 | 0 | 0 | — | — |
| market | 0.2501 | 0.6933 | 0.0087 | 0 | 0 | — | — |
| v1 | 0.2622 | 0.7194 | 0.0888 | 339 | 0 | -4.4% [-15.6%, 6.0%] | 192.17 |
| elo | 0.2499 | 0.6930 | 0.0042 | 2 | 0 | 101.5% [99.0%, 104.0%] | 0.00 |
| epa | 0.2503 | 0.6937 | 0.0030 | 0 | 0 | — | — |
| splits | 0.2507 | 0.6945 | 0.0117 | 12 | 0 | 12.2% [-49.7%, 64.8%] | 20.20 |
| success | 0.2503 | 0.6938 | 0.0235 | 13 | 0 | -11.7% [-66.7%, 47.2%] | 30.70 |
| pace | 0.2499 | 0.6930 | 0.0209 | 26 | 0 | 5.2% [-35.5%, 45.1%] | 54.57 |
| redzone | 0.2503 | 0.6938 | 0.0089 | 1 | 0 | 99.0% [—] | 0.00 |
| qb | 0.2499 | 0.6929 | 0.0030 | 1 | 0 | 104.0% [—] | 0.00 |
| ridge | 0.2511 | 0.6954 | 0.0222 | 69 | 0 | -8.0% [-32.1%, 15.4%] | 85.15 |
| health | 0.2509 | 0.6949 | 0.0363 | 64 | 0 | -6.5% [-31.8%, 17.6%] | 83.45 |
| trees | 0.2513 | 0.6958 | 0.0131 | 54 | 0 | -21.9% [-43.7%, 1.6%] | 128.41 |
| hybrid | 0.2502 | 0.6935 | 0.0037 | 0 | 0 | — | — |

### NFL · total

1019 décisions, 1019 matchs avec résultats, 68 semaines, 5 pushes, 0 résultats absents.

| Modèle | Brier | Log loss | ECE | Réglées | Inconnues | ROI simulé net (IC 95 %) | DD € |
|---|---:|---:|---:|---:|---:|---|---:|
| flat | 0.2500 | 0.6931 | 0.0132 | 0 | 0 | — | — |
| market | 0.2501 | 0.6933 | 0.0129 | 0 | 0 | — | — |
| v1 | 0.2567 | 0.7075 | 0.0639 | 337 | 0 | 6.3% [-4.0%, 16.2%] | 181.93 |
| elo | 0.2503 | 0.6938 | 0.0287 | 163 | 0 | 2.8% [-14.7%, 19.2%] | 168.76 |
| epa | 0.2511 | 0.6953 | 0.0289 | 182 | 0 | -6.7% [-22.4%, 9.0%] | 223.87 |
| splits | 0.2502 | 0.6936 | 0.0255 | 141 | 0 | -9.0% [-25.9%, 8.7%] | 196.14 |
| success | 0.2511 | 0.6953 | 0.0282 | 175 | 0 | -4.7% [-20.8%, 11.8%] | 234.39 |
| pace | 0.2521 | 0.6973 | 0.0474 | 237 | 0 | -13.0% [-26.2%, -0.1%] | 423.24 |
| redzone | 0.2505 | 0.6942 | 0.0280 | 138 | 0 | -3.0% [-20.5%, 16.0%] | 195.11 |
| qb | 0.2508 | 0.6948 | 0.0264 | 110 | 0 | -6.1% [-27.5%, 16.2%] | 135.23 |
| ridge | 0.2502 | 0.6936 | 0.0340 | 181 | 0 | 2.0% [-11.4%, 15.8%] | 121.55 |
| health | 0.2506 | 0.6945 | 0.0287 | 178 | 0 | 4.3% [-9.1%, 19.5%] | 118.09 |
| trees | 0.2504 | 0.6940 | 0.0293 | 228 | 0 | 1.4% [-11.0%, 14.4%] | 87.69 |
| hybrid | 0.2497 | 0.6926 | 0.0157 | 0 | 0 | — | — |

## Traçabilité

883 révisions GP, 754 sans heure source explicite, 1595 contrats retenus avant identification des joueurs. 241 identités inconnues ou ambiguës. 105 contrats identifiés sans observation statistique, avant filtrage des historiques insuffisants. 51313 lignes de snaps rapprochées sur 51315 lignes statistiques.

Les intervalles peuvent être dégénérés sur quelques positions. Les données GP ne couvrent que cinq ou six semaines. Gains virtuels et baisses de Brier isolés ne valident pas une stratégie.

[Protocole](../../research/PROTOCOL.md) · [Méthode](../../research/README.md) · [Tous les intervalles](metrics.csv) · [Calibration](calibration.csv) · [Années](annual.csv) · [Découpages](folds.csv) · [Prix GP](observations.csv) · [Positions](paper.csv) · [Prédictions](predictions.csv.gz)
