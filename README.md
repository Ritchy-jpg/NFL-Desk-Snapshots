# NFL Desk Snapshots · ASTRA V1

**[Recherche quantitative V2](research/README.md)** · [Comparaisons et incertitude](reports/v2/README.md) · [Protocole](research/PROTOCOL.md)

[Rapport chiffré](reports/backtest.md) · [Audit et limites](reports/audit.md) · [Dashboard HTML à télécharger](reports/astra-nfl.html)

Le rapport versionné est une capture datée. Pour le consulter sur téléphone, télécharger le fichier HTML brut et l’ouvrir dans un navigateur avec JavaScript. Le fichier est autonome. Aucun compte de trading, ordre, dépôt, service payant ou secret applicatif. Les 500 € et chaque unité de 10 € sont virtuels.

## Installation et exécution

Depuis la racine du dépôt sous Linux, utiliser Python 3.11 avec la base de fuseaux IANA. Aucune dépendance pip pour ASTRA. Utiliser une seule instance d’écriture par répertoire.

```bash
python -m unittest discover -s tests -v
bash astra/refresh.sh
```

Le script requiert Bash et flock. Il interroge uniquement les carnets NFL publics, télécharge les fichiers nflverse et lit les exports GP et Pinnacle déjà présents. Il poursuit les calculs en cas d’échec Polymarket et retourne alors un code d’échec. La copie locale des exports suit le dernier commit récupéré. GitHub Actions utilise automatiquement les exports publiés.

Pour exécuter les calculs indépendamment de Polymarket et reconstruire l’index historique local, lancer les commandes suivantes.

```bash
python -m astra.pipeline
python -m astra.props
python -m astra.report
python -m astra.store
```

Le mode `python -m astra.pipeline --offline` utilise le cache nflverse de .astra/source et les exports du dépôt, sans écrire le registre de positions. La date de contrôle reste celle du lancement. Un fichier de cotations peut être fourni avec `--poly chemin/polymarket_quotes.csv`. Les fichiers .astra/index.html, status.json, markets.json, ledger.json, backtest.json, prop_results.json, prop_scores.json et backtest.md donnent les résultats. Le HTML ne fait aucune requête externe.

## Automatisation après revue

Le workflow historique reste compatible avec ses autres consommateurs. Seules les lignes NFL entrent dans ASTRA. Les scans planifiés à 17 et 47 minutes réutilisent leurs observations. Une publication du manifeste GP NFL ou des métadonnées Pinnacle NFL sur main déclenche aussi une lecture NFL indépendante. Un intervalle entre rapports supérieur à 60 minutes apparaît dans le suivi. Aucune garantie de cadence avec GitHub Actions.

Les jobs de production sont réservés à main. Sur une PR, les tests et la collecte historique du scanner restent en lecture seule. La tâche d’archive utilise le jeton éphémère GitHub, avec lecture des artefacts et écriture sur la branche de données astra-data. Les règles du dépôt doivent autoriser cette branche. Elle contient uniquement les observations publiques destinées à ASTRA, le journal virtuel et les rapports. Aucun push forcé. Une concurrence d’écriture non résolue échoue. La tâche ne modifie pas main.

Après activation, le dernier tableau est dans l’artefact astra-nfl et dans index.html sur astra-data. GitHub Pages n’est pas activé par ce code. La rétention de l’artefact n’affecte pas les fichiers de la branche. Prévoir une sauvegarde indépendante du dépôt et contrôler sa croissance. Le script persist.sh est réservé à un runner propre, sans ancien répertoire .astra.

## Agents déterministes et contrats

| Fonction | Implantation et sortie |
|---|---|
| Collecte, qualité | polymarket_scanner et pipeline.collect, empreintes SHA-256, manifeste GP et contrôles de carnet |
| Statistiques NFL | pipeline.sources, matchs et statistiques hebdomadaires nflverse |
| Blessures et mises à jour | pipeline.context et updates, statuts par équipe et semaine, nouvelles mentions entre deux rapports |
| Météo et contexte | toit, repos, température et vent des matchs terminés uniquement |
| Matchs | models.forecast et probability, marge et total projetés |
| Joueurs | models.players et markets.compare, statistiques glissantes et fréquence de dépassement |
| Marchés | markets.normalize et compare, lignes, paires, dévigoration et EV |
| Risque | pipeline.benchmark_games et markets.paper, blocage des prix périmés et plafond d’exposition |
| Backtesting | models.backtest et props.replay, cohortes chronologiques |
| Audit et calibration | models.audit, uncertainty et report, déciles, scores, bootstrap |
| Supervision | pipeline.run, statut, couverture, intervalles et code retour du workflow |

## Hypothèses

- Les [matchs nflverse](https://github.com/nflverse/nfldata/blob/master/data/games.csv) sont convertis de l’heure de New York vers UTC. Saison régulière uniquement. Historique dès 2022, scores à partir de 2023. Un résultat n’entre dans la base courante que 24 h après le début du match. Aucun résultat de la semaine à prédire ne sert aux projections de cette semaine. Les points marqués et encaissés sur 12 matchs au plus, minimum 6, sont moyennés avec ceux de l’adversaire. Avantage domicile de 1,5 point hors terrain neutre. Écart type normal fixe de 14 points. Hypothèses de référence, sans optimisation.
- Les [statistiques joueurs](https://github.com/nflverse/nflverse-data/releases/tag/stats_player) depuis 2024 couvrent QB, RB, WR, TE et FB. Moyenne des 8 dernières apparitions disponibles, minimum 5. Probabilité de dépassement égale à (succès + 1) / (n + 2). Erreur absolue depuis 2025 si au moins une valeur antérieure non nulle. TD = course + réception + équipes spéciales, sans TD de passe. Ce proxy ne couvre pas toutes les règles de règlement des bookmakers.
- Le rejeu des props demande une observation GP horodatée à moins de 7 jours du match, un seul match compatible, une identité précédemment observée par équipe et nom complet, puis des statistiques antérieures de plus de 48 h. Première paire valide par seuil. Absence de résultat exclue, jamais convertie en défaite. Il reste un biais de sélection lié aux joueurs disposant de statistiques.
- Les [blessures](https://github.com/nflverse/nflverse-data/releases/tag/injuries) sont affichées sans entrer dans les modèles. Aucune correction rétrospective à partir du statut final, du vent réel ou de la température réelle. Les données nflverse peuvent faire l’objet de révisions et ne constituent pas une archive horodatée de toutes les publications.
- Le modèle évalue le domicile, son spread signé ou le dépassement du total. Les deux probabilités implicites sont normalisées par leur somme. OUR FAIR = 1 / p. EV théorique = p × cote décimale − 1, hors push. Les lignes GP entières sont écartées hors moneyline. Les égalités historiques sont remboursées et exclues des scores binaires. Une cote GP unilatérale n’a pas de probabilité de marché sans marge. Prix GP observés par API, sans certification de prix exécutable. Les carnets [Polymarket](https://docs.polymarket.com/) indiquent séparément le coût net et la profondeur pour 10 pUSD, sans assimilation à 10 €.
- Le portefeuille rétrospectif sélectionne les moneylines domicile à EV théorique ≥ 5 %, dans l’ordre du fichier, pour un maximum de 50 € réservés par semaine. ROI = bénéfice / mises engagées. Drawdown = baisse maximale en euros depuis le plus haut du solde dans l’ordre de règlement simulé. Le registre prospectif distinct limite l’exposition simultanée à 50 €, une position par match. GP doit avoir au plus 5 min et Pinnacle au plus 45 min, avec paire Pinnacle sur la même rencontre. Pinnacle sert de contrôle de couverture. La probabilité du marché affichée est celle de GP. Règlement après 24 h si les scores existent. CLV indicatif = cote d’entrée / dernière cote GP ultérieure observée dans la demi-heure avant le match − 1. Une clôture absente reste inconnue.
