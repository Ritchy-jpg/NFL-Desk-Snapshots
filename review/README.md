# ASTRA REVIEW V1 · NFL, semaines 16 à 18 de 2026

REVIEW relie les décisions figées et chaque évaluation pré-match à un résultat sportif versionné. Il lit LIVE et EARLY, vérifie les empreintes des index et des objets utilisés, et retrouve la ligne d'origine des décisions. Il ne fait ni appel à un prédicteur, ni écriture de position, ni envoi Telegram. Un résultat n'est jamais une variable d'entrée du modèle.

## Exécution

Le job public existant propose une étape facultative après EARLY et INTEL. Même runner Linux standard, aucune tâche planifiée supplémentaire, aucune minute privée, aucune dépendance Python externe, aucun secret. Exécution seulement sur les cycles non redondants dont EARLY a réussi. Le budget de l'étape est de 150 secondes. `ASTRA_REVIEW=false` permet de la désactiver. La disponibilité dépend de GitHub Actions et des sources publiques. Aucune cadence garantie.

Le premier passage lit la chaîne existante et prépare les paires Polymarket une fois par événement. Le traitement suivant repart de la tête déjà vérifiée. Le contrôle des résultats débute au premier cycle après H+2. Tant que la fin du match n'est pas prouvée, nouvelle vérification au plus toutes les 30 minutes pendant deux jours. Après confirmation ou après deux jours, contrôle des révisions toutes les six heures, puis quotidien à partir de J+7, tant que les cycles tournent. Six nouvelles versions de résultats au maximum par passage. Le surplus reste en attente. Un changement du règlement inscrit dans les portefeuilles est lu indépendamment de ce délai. Les index datés et les données de présentation sont remplaçables. L'historique est constitué d'objets immuables sur la branche astra-live. Une étape inachevée n'est pas publiée dans l'archive.

Avec Python 3.11 ou supérieur, depuis la racine du dépôt, sur une **copie** complète du journal incluant son site généré, exécuter `python -m review --root /chemin/vers/copie`. Le site HTML est requis pour garantir que le rapport et le dashboard désignent la même tête LIVE. Le site n'est pas dans la branche de données. Le test de reproduction ci-dessous fournit sa propre page minimale dans un dossier temporaire.

## Archives et preuves

| Chemin relatif à la racine de astra-live | Contenu |
|---|---|
| `review-index.json` | Index des cycles et des révisions par rencontre, semaines, états en attente et dernière vérification |
| `history/review-ledger/<sha>.gz` | Empreinte de l'index avec tip nul, tête LIVE et lien vers la version précédente |
| `history/review-tape/<sha>.gz` | Événement, observations, contexte, carnets et comparateurs retenus |
| `history/review-results/<sha>.gz` | Score, dernière action, participation, statistiques, effectif, URL, horodatage de lecture et empreinte de chaque source, lien prev |
| `history/review-case/<sha>.gz` | Données pré-match de la rencontre, séries de cotes, contexte et publications INTEL |
| `history/review-revision/<sha>.gz` | Lien entre les preuves, le cas, les décisions, l'analyse et la révision précédente |
| `history/review-detail/<sha>.gz` | Évaluations, joueurs, séries intermédiaires et tableaux de métriques |
| `history/review-decisions/<sha>.gz` | CONFIRMED, EARLY et WATCH pour le bilan hebdomadaire |
| `history/review-week/<sha>.gz` | Synthèse par semaine des décisions, avec références et versions antérieures |
| `history/review-lessons/<sha>.gz` | Hypothèses, preuves, contre-exemples, cas indéterminés, confiance, essais futurs |
| `review-brief.json` | Brouillons Telegram de type game, partial ou week, déterminés par leur révision |

Les documents gzip contiennent du JSON dont le SHA-256 décompressé est le nom de fichier. Depuis `review-index.json`, suivre `games[gid].revision`, puis `details`, `case` et `proof`. Une nouvelle version de fait est archivée si le contenu propre au match change. Un simple rafraîchissement du calendrier global ne crée pas une correction. Le dossier de preuves conserve les extraits utiles et l'empreinte des fichiers complets. Il ne reconstitue pas les corrections antérieures à la première observation de REVIEW.

Les brouillons n'incluent ni destinataire ni jeton. L'envoi n'est pas activé. Une intégration future devra contrôler la tête LIVE, dédupliquer l'identifiant de révision et ignorer les synthèses partial. La page affiche les semaines incomplètes. Le panneau REVIEW reste indisponible si son cycle diffère de LIVE.

## Sources et qualité

- [Calendrier nflverse](https://github.com/nflverse/nfldata/blob/master/data/games.csv), [jeu par jeu](https://github.com/nflverse/nflverse-data/releases/tag/pbp), [statistiques hebdomadaires](https://github.com/nflverse/nflverse-data/releases/tag/stats_player), [effectifs](https://github.com/nflverse/nflverse-data/releases/tag/weekly_rosters). Ces données sont relayées par nflverse. Aucune certification indépendante par le bookmaker.
- Score numérique, coup d'envoi et identités concordants, dernière action END_GAME unique et scores cumulés concordants. Une suspension LIVE reste en attente. Un horaire incohérent exclut le relevé de la notation. Une suspension EARLY est signalée à part.
- Statistique individuelle unique et trace GSIS sur une action. Le statut ACT seul ne suffit pas. Absence, données contradictoires ou règle inconnue ne valent jamais zéro ou remboursement. Les TD du protocole incluent course, réception et équipes spéciales, hors passes lancées. Les conditions GP sont incertaines. Aucun statut DNP n'est inféré d'une ligne manquante. Les partages de volume portent sur les statistiques disponibles. Ils ne mesurent pas les snaps.
- Le contexte est celui de chaque événement. Pour INTEL, la première synthèse datée archivée avant la décision constitue la preuve conservatrice de disponibilité. Les liens, heures de publication et d'observation sont conservés. Une publication antérieure découverte plus tard est exclue des informations connues. Les signaux éditoriaux restent hors des probabilités. Leur présence ne prouve pas qu'ils auraient changé le résultat. Les rôles, absences et rotations sont décrits par chronologie, rang et parts des opportunités.

## Lecture quantitative

- Un contrat binaire correspond au match, à l'événement, à l'équipe, au joueur, au marché, à l'horaire et à la ligne normalisée. Les deux côtés constituent une seule épreuve. Chaque observation garde la cote et les identifiants fournisseur, même répétés. Les dimensions `all`, `market`, `horizon`, `decision`, `quality`, `cross` et `ev` se recoupent. Ne pas additionner ces groupes. Les tranches d'EV sont négative, [0,3 %[, [3,5 %[ et ≥ 5 %. Les WATCH et PASS sont retenus indépendamment de leur résultat.
- Les scores distinguent les décisions principales des relevés OBS, y compris les prix périmés et les sélections sans paire. `models` conserve tous les modèles archivés. `first_contract` donne un poids par première occurrence du contrat dans la tranche. `brier_game` donne un poids égal à chaque match noté. Le nombre de matchs est l'unité de dépendance minimale. Aucune indépendance supposée entre contrats d'une même rencontre, aucun test de significativité ni sélection de stratégie.
- Brier et Log Loss sur l'issue positive, calibration en dix classes et ECE pondérée. Les logarithmes sont bornés numériquement à 1e-15. Les pushes sont exclus des scores binaires. Le taux de réussite du côté choisi diffère du classement à 50 %. L'erreur signée correspond à prévision moins réalisé. Biais, MAE et RMSE uniquement dans une même unité avec une projection ponctuelle disponible. Les modèles équipe donnent des probabilités, sans prévision ponctuelle en points.
- L'écart de yards est décomposé, quand les deux projections Ridge contemporaines existent, en écart de volume multiplié par l'efficacité prévue, puis écart d'efficacité multiplié par le volume réel. Courses pour yards au sol, réceptions pour yards reçus. Les tentatives de passe ne sont pas projetées. La variance de Bernoulli p(1−p) et le résidu y−p décrivent l'incertitude. Une part causale de malchance ne peut être isolée sur un match.
- `paired` compare l'hybride V2 au milieu de l'intervalle commun des deux carnets Polymarket par paire simultanée admissible, à événement, horaire, marché, sens du handicap et ligne concordants. Les bornes de fraîcheur de 120 s s'appliquent aux deux horloges. Ce repère ne constitue pas un prix exécutable. Seuls les marchés équipe avec règles reconnues sont comparés. L'inactivité peut régler un contrat Polymarket joueur sur Under alors que les règles GP restent incertaines. Le second repère est la paire GP sans marge qui entre dans l'hybride V2.
- Les séries `tracks` classent chaque source fraîche et bilatérale. Chaque niveau contient la ligne, la probabilité GP sans marge et les cotes positive et négative. À heure égale la ligne représentative est la plus proche de 50 %. Les mouvements ultérieurs sont signés en faveur du côté retenu, en inversant le handicap domicile. Le prix relatif vaut cote initiale divisée par dernière cote comparable moins un. `last_*` désigne la dernière observation disponible, `outside_*` une mesure exploratoire avant H−30 min, `window_*` une mesure dans la fenêtre. Seule `official` reprend la CLV de prix PAPER vérifiée dans le registre gelé. La CLV de ligne reste une mesure de recherche. Les taux de couverture officiels ont les positions PAPER au dénominateur.
- Le ROI provient exclusivement du profit net déjà inscrit, pour 10 € virtuels par position réglée hors pushes. Les changements de résultat sont signalés sans modifier le profit historique. Les hypothèses du journal sont exploratoires et ne déclenchent aucune action.

## Reproduction du cas initial

```sh
sha256sum --check operations/frozen.sha256
python -m unittest discover -s tests
PYTHONPATH=. python tests/check_review.py /copie/du/cycle34 /dossier/nflverse
```

Le test facultatif attend le commit public [32fe25c](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/tree/32fe25c981883932475d0f5c0817ccf776d999b9) et les quatre fichiers d'audit `calendar.csv`, `pbp.csv.gz`, `stats.csv`, `roster.csv`. Les fichiers publiés ultérieurement peuvent comporter des corrections. Aucune cote ni résultat n'est ajouté au code du modèle. La vérification contrôle aussi les empreintes des deux registres avant et après deux exécutions. Les exemples des tests unitaires sont synthétiques et isolés.
