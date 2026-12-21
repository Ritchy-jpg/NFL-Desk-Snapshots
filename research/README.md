# ASTRA NFL V2 · Recherche reproductible

[Résultats complets](../reports/v2/README.md) · [Protocole avant comparaison](PROTOCOL.md) · [Mesures et intervalles](../reports/v2/metrics.csv)

## Conclusion au 21 décembre 2026

**Aucun avantage statistique robuste démontré.** Aucun des dix intervalles ajustés de l’écart de Brier entre l’hybride et le marché ne se situe entièrement sous zéro. Le marché reste la référence. Aucun modèle n’est promu au vu de son ROI.

Sur les 1 022 moneylines décidées de nflverse, le Brier passe de 0,2248 en V1 à 0,2113 pour l’hybride. Le marché atteint 0,2101. Les spreads sont presque à égalité. Sur les totaux, le petit gain de 0,0004 est compatible avec le bruit. Sur GP, les réceptions donnent 0,2430 contre 0,2474 pour le marché. L’intervalle à 95 % de la différence va de −0,0136 à +0,0017. Le rendement net simulé de +37,7 % porte sur 14 décisions réparties sur cinq semaines actives et une position sans résultat. Il ne justifie aucune sélection de stratégie. Sur les yards à la course, le rendement simulé positif coexiste avec une dégradation du Brier. L’estimation régularisée des carries est particulièrement mal calibrée. La dispersion des volumes entre postes et le décalage entre joueurs cotés et joueurs observés méritent une étude indépendante.

## Reproduire sans téléchargement de données ni accès à un bookmaker

Depuis la racine du dépôt avec Python 3.11 sous Linux, dans un environnement isolé.

```bash
python3.11 -m venv .astra/v2/env
source .astra/v2/env/bin/activate
python -m pip install --only-binary=:all: -r research/requirements.txt
python -m research.run
python -m unittest research.test_protocol
python -m unittest discover -s tests
```

La commande vérifie les empreintes des six fichiers de research/frozen, réentraîne les modèles et régénère reports/v2. Les données figées sont des matrices et observations dérivées, sans modèle déjà ajusté. Les sorties de travail dans .astra/v2 sont indépendantes du registre virtuel V1. La CI de recherche s’exécute en lecture seule sur les PR concernées. Le flux de production V1 ne choisit pas de nouvelle stratégie.

Pour reconstruire aussi les variables avec l’historique Git complet, lancer `python -m research.run --rebuild`. Les fichiers bruts sont attendus dans .astra/v2/raw ou récupérés par HTTPS. Les SHA-256 sont dans sources.json. Les sources saisonnières amont peuvent changer. Le programme s’arrête si les octets diffèrent. Dans ce cas, utiliser la reproduction figée pour cette étude et établir un nouveau protocole pour une autre version. La capture GP s’arrête au commit 69527da65b90aae2ad9ab8cc52180fc4ce31045c.

## Séparation des données

Le protocole a été enregistré avant la comparaison dans e47655a8. Les résultats disponibles en 2026 ont en partie été vus en V1. La validation rétrospective ne constitue donc pas une confirmation prospective. La semaine 15 incomplète est exclue. Les semaines 16 à 18 de 2026 sont réservées. Les matrices de recherche n’en contiennent aucune ligne. Elles ne doivent servir ni au réglage ni à la sélection. Une mesure prospective demandera des prévisions datées et archivées avant chaque match ainsi que les résultats ultérieurs. Le présent code n’ouvre pas cette réserve.

| Test matchs | Apprentissage | Calibration |
|---|---|---|
| 2023 | 2016–2021 | 2022 |
| 2024 | 2016–2022 | 2023 |
| 2025 | 2016–2023 | 2024 |
| 2026 S1–14 | 2016–2024 | 2025 |

L’origine avance d’une saison. La saison 2015 initialise les historiques. Les transformations, imputations et modèles sont ajustés uniquement sur l’apprentissage. La calibration est renouvelée sur l’année suivante et reste fixe pendant le test. Les variables dynamiques se mettent à jour au fil des matchs. Les résultats d’un match antérieur doivent dater d’au moins 48 h à la coupure de 24 h avant le match cible. Le délai court depuis le coup d’envoi. Les identifiants historiques des franchises sont normalisés. Les scores finaux, les statistiques et les informations du match cible ne sont jamais des entrées, hormis le contrat évalué, la localisation, les équipes, la date et les informations préalables éligibles.

Pour les joueurs, les prix GP bilatéraux horodatés ne permettent qu’un bloc de test en 2026. Apprentissage sur les statistiques 2018–2024 et calibration en 2025. Les fenêtres sont actualisées à chaque apparition. Les résultats manquants conservent une ligne de prévision fondée uniquement sur le passé si celui-ci suffit. Une absence n’est jamais codée comme une contre-performance. Les cotes historiques nflverse ne servent pas à inventer des seuils joueurs.

## Modèles comparés

Chaque bloc de match est testé avec le contexte domicile et le seuil du contrat. Pour les issues directionnelles, les entrées sont les différences domicile moins visiteur. Pour les totaux, les sommes et la valeur absolue de l’écart Elo sont utilisées.

| Identifiant | Variables ou estimateur |
|---|---|
| flat, market, v1 | 50 %, probabilités implicites normalisées des deux côtés, modèle V1 réévalué avec le même calendrier et les mêmes prix |
| elo | Mise à jour 22 × (résultat − probabilité attendue contre l’adversaire), échelle 400, bonus domicile 45, régression de 25 % entre saisons |
| epa, splits | EPA par action en attaque et concédé en défense, puis séparément sur dropbacks et courses hors dropbacks |
| success | Fréquence des actions d’EPA strictement positive |
| pace | Nombre de jeux et drives offensifs admissibles, secondes d’horloge entre actions du même drive et quart-temps, intervalles de 1 à 45 s |
| redzone | Drives avec un snap à 20 yards ou moins, fraction avec TD de passe ou course lissée par un succès et un échec |
| qb | Passeur le plus utilisé du dernier match, changement par rapport au précédent et EPA de ses dropbacks identifiés régularisé par 40 actions neutres |
| ridge, health | Régression logistique L2 standardisée, C = 0,1. Blocs précédents et historique des scores V1, avec ajout des blessures dans health |
| trees | Gradient boosting histogramme, 70 itérations, 5 feuilles, minimum 40 observations par feuille, taux 0,05, pénalité L2 de 10 |
| mean, opportunity | Moyenne des huit apparitions précédentes et projection par volume × efficacité |
| ridge, trees joueurs | Régression Ridge standardisée α = 150 et gradient boosting en régression sur les variables de rôle et de volume |
| hybrid | Moyenne sur les log-odds, 75 % marché sans marge et 25 % ridge. Poids fixes. Aucune valeur hybride sans paire |

Les agrégats d’équipe portent sur huit matchs au plus, hors kneels et spikes. Les moyennes des taux par match donnent le même poids à chaque match. Le rythme est une approximation issue de l’horloge de jeu. Les prédictions de match apprises sont calibrées par régression logistique sur le score brut, saison de calibration uniquement. Les marchés GP sont évalués sans réajustement sur les observations GP. Les variantes V1 conservent leurs formules avec les mêmes restrictions temporelles que V2. Une comparaison directe aux chiffres publiés en V1 serait trompeuse car le calendrier et la stratégie de simulation diffèrent.

Les blessures doivent avoir une date de modification dans les sept jours précédant la coupure. Seules 2018–2024 possèdent cette date dans les fichiers consultés. En 2025 et 2026 les statuts courants sont donc absents. Aucune disponibilité de titulaire n’est déduite des snaps ou du QB réellement aligné au match cible. La variable de couverture distingue une liste disponible dans le modèle équipes. Les paramètres blessures appris sur les anciennes années ne valident pas un effet actuel.

Les statistiques joueurs couvrent QB, RB, FB, WR et TE avec au moins cinq apparitions antérieures et un historique d’opportunité positif. Fenêtres de 3 et 8 apparitions, variations de snaps, targets et carries, poste précédent, changement d’équipe, jours de repos et blessure datée. Les opportunités sont respectivement tentatives de passe, carries, cibles pour réceptions et yards reçus, snaps offensifs pour carries, et carries plus cibles pour TD. La projection simple multiplie le ratio sur huit matchs par 60 % du volume récent et 40 % du volume long. Les probabilités de dépassement utilisent la distribution empirique des résidus de calibration avec lissage de Laplace. Cette distribution est commune au marché, ce qui ne modélise pas toute l’hétérogénéité des postes. Les TD couvrent courses, réceptions et équipes spéciales, sans TD lancés. Le règlement exact d’un contrat bookmaker peut différer.

## Prix, settlement et risque

- **NFL** correspond à la série nflverse. Aucune heure d’offre fiable. Les simulations sur cette série servent à mesurer la sensibilité aux cotes historiques. Une valeur de spread_line positive indique un favori domicile. Le handicap appliqué au domicile est son opposé. Sur GP, la ligne domicile et les deux libellés de sélection doivent être cohérents. Le total utilise les points cumulés. Le score est celui incluant les prolongations.
- **GP** demande un horodatage source explicite, publication Git sous cinq minutes et prix observé et publié entre 24 h et 10 min avant le début. Le commit constitue une trace de publication et ne garantit ni l’exécution ni la liquidité. On utilise le dernier relevé admissible par contrat et la ligne bilatérale la plus proche de 50 %. L’identification exige un match exact et un joueur non ambigu déjà vu dans cette équipe. Codes fermés, doublons, lignes ambiguës, entiers GP à risque de push et marchés partiels sont exclus. L’identifiant 765 n’est pas assimilé à des yards reçus. Les cotes unilatérales de **GP-single** sont traitées uniquement côté plus. Leur probabilité implicite brute figure dans les prédictions, jamais présentée comme une probabilité corrigée de la marge.
- Sur les lignes historiques entières NFL, nul sur la ligne ou égalité moneyline donnent un remboursement dans cette simulation. Les pushes ne participent ni à la calibration ni aux scores binaires. Une estimation d’EV conditionnelle hors push ignore sa probabilité lorsqu’elle décide du seuil. Les règles exactes de tie, participation, annulation et règlement des fournisseurs n’ont pas été attestées. Le carnet Polymarket et ses frais n’ont pas été transposés aux prix GP.
- Chaque combinaison source, marché et modèle représente un compte virtuel alternatif de 500 €, sans addition entre scénarios. Seuil de 5 % d’EV après stress de coût, premier signal admissible par match dans l’ordre des publications, puis EV décroissante à publication identique. Pour NFL, ordre du coup d’envoi. Au plus cinq positions par semaine, chacune de 10 € et réserve de 0,10 € pour le stress. Les mises sans résultat restent réservées. Les prix de clôture et volumes exécutables manquent pour valider un véritable profit net.
- Le ROI **simulé** divise le résultat par les mises réglées, remboursements inclus. Les colonnes gross et net utilisent les mêmes positions. Le stress forfaitaire de 1 % par décision hors push est une hypothèse et non un tarif fournisseur. Une perte complète avec ce stress donne −101 %. roi_all_missing_lost traite les inconnues comme pertes dans un scénario défavorable distinct. Le drawdown hebdomadaire en euros ne capte pas les creux en cours de semaine.

## Incertitude et contrôle des biais

Les scores et leurs écarts appariés rééchantillonnent 2 000 fois des semaines NFL avec remise, graine 20261221. Les IC à 95 % sont descriptifs. Les intervalles adjusted_ci de l’hybride correspondent aux quantiles 0,25 % et 99,75 % pour dix comparaisons bilatérales, correction de Bonferroni approximative. Les queues restent très peu résolues. Le bootstrap de ROI et de baisse maximale rééchantillonne les flux hebdomadaires déjà simulés sans réentraîner ni reconstruire les décisions. Aucun intervalle économique sur une seule semaine active. Les autres variantes restent exploratoires et ne sont pas choisies selon leur rendement. L’ECE pondère les écarts absolus entre probabilité moyenne et fréquence réelle dans dix classes fixes. Les corrélations entre semaines, les révisions nflverse, les données manquantes et l’inégalité de couverture limitent les inférences. Une journée GP non observée n’est jamais imputée.

## Sources et attribution

Données transformées à partir des travaux de [nflverse](https://github.com/nflverse/nflverse-data) sous [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), dont le play-by-play nflfastR, stats_player, players, blessures et snap_counts issus de Pro Football Reference. Calendrier et marché [nfldata](https://github.com/nflverse/nfldata/tree/8aeb12d8e6940f56501c8bb802166791d80c5395). Prix issus des exports Golden Palace déjà publics de ce dépôt. Les révisions et heures de publication utilisées sont consignées dans observations.csv. Aucun fichier privé, jeton ou donnée d’ordre n’entre dans les matrices.
