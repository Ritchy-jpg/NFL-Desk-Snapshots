# ASTRA NFL V3 LIVE

Laboratoire prospectif NFL pour les semaines 16 à 18 de 2026. **Paper trading uniquement.** Capital initial de 500 € virtuels, unités de 10 €. Aucun avantage robuste démontré. Les modèles et le [protocole](live/POLICY.md) ont été figés avant la semaine 16. Le moteur de production ne comporte aucune étape d’entraînement.

## Deux modules indépendants en aval de LIVE

- [INTELLIGENCE](intel/README.md) réunit les titres datés, déclarations, statuts et événements d’utilisation par rencontre. X reste un annuaire manuel.
- [EARLY MARKET](early/POLICY.md) distingue les prix reçus trop tard, les premières paires fraîches, les veilles sans mise et les décisions antérieures à H−24. Chaque portefeuille part de 500 € virtuels. Les positions EARLY ne consomment aucune capacité CONFIRMED.

Les modules s’exécutent à chaque cycle de LIVE après écriture du journal principal. Les variables de dépôt facultatives `ASTRA_EARLY=false` et `ASTRA_INTEL=false` permettent de les suspendre séparément. Les données manquantes restent absentes et la page détecte une analyse manquante ou d’une autre séquence. Le bulletin privé valide à nouveau l’empreinte et la date de chaque fichier. Aucun secret Telegram dans ce dépôt.

## Mise en service unique

Après validation des PR, choisir **GitHub Actions** comme source dans [Settings → Pages](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/settings/pages). La prochaine exécution sur main publie le [tableau mobile](https://ritchy-jpg.github.io/NFL-Desk-Snapshots/) puis contrôle les octets reçus contre l’empreinte du fichier. Seul le fichier autonome index.html est déployé. Une PR produit une capture de contrôle dans l’artefact `astra-live-review`. La variable facultative `ASTRA_PAGES=false` suspend la publication. La collecte et la conservation des données restent indépendantes de Pages.

Les publications du manifeste GP sur main déclenchent une capture Polymarket NFL et un traitement LIVE sur le même runner. Un contrôle de secours aux minutes 19 et 49 UTC évite les cycles redondants si un relevé a moins de 20 minutes. GitHub peut retarder ou omettre des déclenchements. Au-delà de 45 minutes le dashboard signale le retard. Le contrôle horaire du dépôt compagnon surveille la dernière écriture et gère le bulletin privé.

**[Incident, contrôles et lecture des marchés NFL](reports/stabilisation.md)** · Après déploiement, ouvrir [l’index des prix](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/astra-live/market-index.json) ou lancer `python -m operations.read`. L'âge du dernier cycle et les dates limites de chaque prix sont distincts.

## Vérification de V3

Sous Python 3.11 avec les fuseaux IANA, un seul processus d’écriture par répertoire. Les fichiers d’une PR et les essais locaux restent hors du portefeuille de production.

```bash
python -m unittest discover -s tests
python -m live --root .astra/verification
python -m early --root .astra/verification
python -m intel --root .astra/verification --online
python -m live --root .astra/verification --verify
python -m early --root .astra/verification --verify
```

Le fichier `.astra/verification/site/index.html` permet une lecture locale. L’option `--poly chemin/polymarket_quotes.csv` accepte les carnets du scanner. Le contrôle complet s’applique aussi à un clone intégral de la branche de données `astra-live` en utilisant son chemin comme `--root`. Cette branche indépendante conserve les observations, les PASS, les changements de contexte, les preuves de règlement et les prix archivés. Les objets identiques partagent une empreinte SHA-256. Le dernier index est contrôlé à chaque reprise. Un échec de restauration bloque le cycle. Aucun push forcé. Le journal Git reste sous le contrôle des administrateurs du dépôt.

Les [sources de contexte](live/sources.py) proviennent de nflverse, de [NFL.com](https://www.nfl.com/inactives/) et du [National Weather Service](https://www.weather.gov/documentation/services-web-api). Une confirmation NFL exige le statut INA et une mention concordante pour la semaine. Les variations de rôle comparent la dernière apparition aux trois précédentes. Les prévisions horaires disponibles dans les 72 heures visent la zone du stade à domicile, hors dôme et terrain neutre. [Coordonnées de référence](https://github.com/harrybonsu/GeoJSON-NFL-Stadiums/blob/e36064d911a9d602d0c7d43fa9d104c6cdd7f571/static/data/stadiums.geojson) approximatives, notamment à Buffalo. Les lacunes sont affichées. Le CLV repose sur les prix GP ultérieurs disponibles et le coût de 0,10 € est un scénario de stress. Les frais et la profondeur Polymarket sont mesurés séparément.

## Origine et audit des prix EARLY

Le premier passage reprend la chaîne LIVE existante depuis la branche de données. Le rattrapage des cycles antérieurs importe uniquement les observations. Sur une copie locale complète, `python -m early --root CHEMIN --history-only` traite aussi le dernier événement comme historique, sans notification ni position. Les événements sont ajoutés dans `history/early` sous forme de fichiers compressés liés par SHA-256. Chaque événement pointe vers toutes les lignes et projections LIVE, et conserve les changements de prix et de lignes représentatifs, les observations nécessaires aux règlements et l'empreinte du nouvel index `early-state.json`. Le premier prix connu, même périmé, est conservé séparément du premier prix frais. `--verify` rejoue les transitions hors ligne à partir des prix GP authentifiés par le manifeste et des coefficients gelés. Les valeurs dérivées archivées sont conservées après vérification numérique à 10⁻¹² près pour les différences d'addition flottante entre versions de Python. Les prix et contrats exigent une égalité exacte.

La surveillance suit les exports GP et les cycles réellement exécutés. Une apparition entre deux collectes, un prix disparu avant lecture ou un match non reconnu par LIVE peuvent manquer. Le relevé n'est pas une preuve d'exécution ou de profondeur. Le premier prix observé par ASTRA ne prouve pas l'heure d'ouverture du marché. Les positions et alertes nécessitent une nouvelle observation admissible. Les échéances horaires de GitHub Actions sont indicatives. Les deux registres peuvent rester vides et leurs indicateurs non calculables.

## Archives de recherche V1 et V2

**[Recherche quantitative V2](research/README.md)** · [Comparaisons et incertitude](reports/v2/README.md) · [Protocole](research/PROTOCOL.md)

[Rapport chiffré](reports/backtest.md) · [Audit et limites](reports/audit.md) · [Dashboard HTML à télécharger](reports/astra-nfl.html)

Le rapport versionné est une capture datée. Pour le consulter sur téléphone, télécharger le fichier HTML brut et l’ouvrir dans un navigateur avec JavaScript. Le fichier est autonome. Aucun compte de trading, ordre, dépôt, service payant ou secret applicatif. Les 500 € et chaque unité de 10 € sont virtuels.

## Rejeu historique V1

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

## Agents et contrats historiques V1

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
