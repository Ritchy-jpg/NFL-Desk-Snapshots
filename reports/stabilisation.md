# ASTRA NFL V3.1 · Incident du 23 décembre 2026

## Ce que montre le registre

À 08 h 50 à Bruxelles (07:50 UTC), le dernier traitement était le cycle 12 à 02:34:33,916 UTC, soit 5 h 15 min 26 s de retard à la seconde près. Le calcul à la minute affichée donne 5 h 16. La dernière observation GP datait du 22 à 22:15:21,656 UTC. Elle avait déjà plus de 259 minutes au traitement.

Les **1 340 lignes normalisées GP** ont toutes reçu le motif STALE. Le contrôle de péremption précède celui de la paire. Il ne faut donc pas en déduire que les 1 340 lignes auraient été admissibles. Les **1 314 issues Polymarket** dont les carnets étaient vérifiés au traitement restaient distinctes des prix GP.

| Cycle | Traitement UTC | Écart approximatif | Commit du registre |
|---|---|---|---|
| 5 | 22 déc. 15:06:04 | | |
| 6 | 22 déc. 16:22:56 | 76 min 52 s | |
| 7 | 22 déc. 16:26:49 | 3 min 53 s | 3f6bc5a |
| 8 | 22 déc. 16:57:36 | 30 min 47 s | 7acf389 |
| 9 | 22 déc. 17:21:04 | 23 min 28 s | 4cc5974 |
| 10 | 22 déc. 22:09:27 | 288 min 23 s | a542d1c |
| 11 | 22 déc. 22:17:10 | 7 min 43 s | eb99707 |
| 12 | 23 déc. 02:34:33 | 257 min 24 s | [2df7d56](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/commit/2df7d56) |
| 13 | 23 déc. 08:06:20 | 331 min 46 s | [b3b21bd](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/commit/b3b21bd) |

Les écarts de 76, 288 et 257 minutes existent sur des couples différents, séparés par des cycles courts. Les heures de traitement sont tronquées à la seconde dans le tableau.

## De la planification à la publication

L'ancien scanner visait les minutes 17 et 47. Le 22 décembre, GitHub a créé les runs [51115903469](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51115903469) et [51182390991](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51182390991) à 16:55:46 et 22:07:35 UTC. Le suivant [51229098073](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51229098073) a été créé le 23 à 02:32:52. Pour ces trois runs, le démarrage déclaré par Actions coïncide avec la création. L'attente avant le premier job vaut respectivement 6, 7 et 7 secondes. Les grands écarts se situent avant la création des runs. L'API ne permet pas de dater précisément un créneau omis ou retardé.

- **Cycle 12** · premier job de 02:32:59 à 02:34:11, observations Polymarket de 02:34:01 à 02:34:04, second runner à 02:34:18, traitement à 02:34:33, commit à 02:35:03 et fin de vérification Pages à 02:35:33. Le dernier export GP était encore celui du [22 décembre](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/commit/bd357b996). Le succès du scanner ne renouvelait pas ce prix.
- **Cycle 13** · reprise avec un vrai relevé GP de 08:04:30 à 08:04:33. [Commit public](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/commit/7bab3d4c3) à 08:05:44, [LIVE](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51282652954) créé à 08:05:50, premier job à 08:05:58, observations Polymarket de 08:06:13 à 08:06:17, traitement à 08:06:20, commit du registre à 08:06:29, fin de publication du registre à 08:06:32 et vérification de Pages à 08:06:55. Du premier prix GP au traitement, 110 secondes, puis 35 secondes jusqu'au contrôle du site. La reprise s'est faite avec la version de production antérieure à ces modifications.

## Rejets et intégrité

Au cycle 12, 10 824 sélections brutes ont été lues. Parmi les 8 770 exclusions avant regroupement, un reclassement du premier motif retrouve 351 sélections de statut fournisseur différent de zéro, 7 436 types hors périmètre, 750 contrats ou lignes non normalisables, 232 identités absentes de la correspondance joueur-équipe et une observation sans données d'utilisation suffisantes. Les 2 054 sélections restantes donnent 1 340 lignes. Au cycle 11 avec le même export encore frais, 714 lignes étaient avant H−24 et 626 sans paire exploitable.

Au cycle 13, 11 817 sélections GP ont donné 737 lignes avant H−24 et 709 sans paire exploitable. Les 16 rencontres couvertes et 1 284 issues Polymarket admissibles s'entendent à l'heure du traitement. Une paire manquante, incohérente ou hors contrat ne constitue jamais une cote bilatérale. L'absence de décision CONFIRMED était normale à cet horizon.

| Portefeuille virtuel | Positions cycles 12 et 13 | Solde | Réservé |
|---|---:|---:|---:|
| CONFIRMED | 0 | 500 € | 0 € |
| EARLY | 5 | 500 € | 50,50 € |

Le statut LIVE seul concerne CONFIRMED. Quatre positions EARLY ont été enregistrées au cycle 9, la cinquième au cycle 11. Toutes ont une observation GP antérieure à la décision, âgée de moins de 300 secondes, et précèdent le coup d'envoi. Aucune position ajoutée au redémarrage, aucun résultat réglé. Les 231 décisions EARLY du cycle 12 comprenaient 124 contrôles, 92 EV sous le seuil, 7 limites par match, 3 limites hebdomadaires et 5 signaux. Au cycle 13 ces nombres valent 126, 98, 7, 4 et 5. Les 221 veilles initiales au cycle 12 portaient notamment 175 alertes d'effectif, 159 de météo et 4 de rôle, motifs cumulables. Une veille passée peut avoir été suivie d'une décision. Les mouvements cumulés sont passés de 743 à 1 085 et les premières observations de 643 à 677. Neuf objets ont été ajoutés dans history, sans modification ou suppression des précédents.

## Correction et limites opérationnelles

Le collecteur GP autorisé reste l'unique source GP. Deux essais publics directs ont reçu HTTP 403. Cette voie est retirée. Le push d'un manifeste déclenche immédiatement une collecte Polymarket NFL avant LIVE, avec une limite de 70 s et au plus deux reprises transitoires par requête. Seul le traitement quantitatif gelé décide. La référence externe Polymarket n'écrase ni le prix GP ni la probabilité bilatérale utilisée par V2. Pinnacle reste un diagnostic historique à 45 min. Aucun appel à OddsPapi.

Le scanner mixte est retiré. Le secours public vise les minutes 19 et 49 UTC et s'efface devant un cycle de moins de 20 minutes. Les cycles partiels gardent leur preuve. Un push GP sans prix frais ou une absence de carnets vérifiés fait échouer le contrôle après sauvegarde. Le rattrapage des anciens artefacts NFL est isolé des décisions, par lots limités tous les quatre cycles et sur demande. Le verrou d'écriture reste unique. GitHub peut remplacer une exécution en attente si plusieurs arrivent, même sans interrompre le traitement actif.

Le délai cible est 30 minutes, avec renfort GP le dimanche. Dix ou quinze minutes en continu ne sont pas démontrées gratuites et soutenables. [GitHub décrit les retards et suppressions possibles des tâches planifiées](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Un minuteur sur une machine déjà disponible et autorisée pourrait envoyer un workflow_dispatch, mais suppose disponibilité continue et autorisation d'écriture Actions. Aucun minuteur tiers, compte ni abonnement créé. L'alarme au-delà de 45 minutes peut elle-même arriver tard si GitHub retarde le contrôle. Le dashboard compare l'heure du navigateur à celle du traitement.

## Lecture NFL pour ChatGPT

Après le premier cycle publié par cette version, [market-index.json](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/astra-live/market-index.json) donne la révision du registre, la séquence, les deux portefeuilles, les horaires et les matchs par source. Avant cette publication, utiliser [le statut CONFIRMED](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/astra-live/live-status.json), [le résumé EARLY](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/astra-live/early-brief.json), [les lignes principales GP](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/main/output/gp_main_nfl_latest.csv) et [l'index joueurs GP](https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/main/output/gp_native_nfl_index.csv). L'archive Polymarket compressée est référencée dans l'événement du cycle sous sources.books. Ne jamais présenter ces fichiers comme des prix actuels sans vérifier leurs heures.

Avec Python 3.11, consulter l'index puis un match. Les identifiants ci-dessous proviennent du cycle 13 et peuvent disparaître.

```bash
python -m operations.read
python -m operations.read gp 16516846 total
python -m operations.read poly nfl-ari-no-2026-12-27 receptions
```

Le lecteur n'écrit rien. Utiliser `--root CHEMIN` sur une copie de la branche astra-live. Avec un connecteur GitHub en lecture seule, résoudre d'abord le SHA Git de cette branche. Lire au même SHA l'index puis les chemins de source → gp ou poly → matches → identifiant → pages. Vérifier les SHA-256 puis le même head de journal. Recharger en cas de divergence. Les identifiants GP et Polymarket sont propres à chaque fournisseur.

Chaque page contient match, identifiants, heure de début, joueur si reconnu, marché, ligne, côté, sélection, cote décimale, horodatage réel, source et statut fournisseur. Un champ inconnu reste nul. Sur GP, le handicap normalisé est celui du côté sélectionné. Sur Polymarket, la ligne fournisseur concerne le libellé de la question. Vérifier ce libellé avant toute comparaison. L'inverse de l'ask est brut, la cote nette pour 10 pUSD est distincte. Bid, ask, quantités au meilleur prix, frais et heure du carnet restent disponibles quand observés. Les niveaux complets restent dans les preuves brutes.

- OPEN décrit un prix vérifié au relevé, sans garantie d'exécution. Recalculer l'âge à la lecture. Au-delà de 300 s GP ou de 120 s pour l'un des deux horodatages Polymarket, la lecture est STALE. Après le coup d'envoi, ENDED_PREGAME exclut le pré-match.
- CLOSED exige une fermeture explicite. UNAVAILABLE indique un statut indisponible. NOT_COLLECTED couvre notamment le carnet manquant, un match inconnu et les recherches sans preuve de couverture.
- ABSENT exige une couverture complète et récente de la rencontre dans le périmètre interrogé. Ce périmètre est celui du tableau NFL renvoyé par GP et des rencontres Polymarket des sept prochains jours. Il n'atteste aucune exhaustivité du site.
- FILTERED, UNMAPPED et INVALID conservent les motifs d'inéligibilité. Un prix à lui seul ne rend pas une paire, un joueur ou une décision admissibles.

## Reproduction

```bash
sha256sum --check operations/frozen.sha256
python -m unittest discover -s tests
python -m live --root CHEMIN_ARCHIVE --verify
python -m early --root CHEMIN_ARCHIVE --verify
python -m operations.verify --root CHEMIN_COPIE_AVEC_INDEX
```

Les deux premières vérifications de registre exigent une copie complète de l'archive. La dernière recalcule les résumés dans une copie locale de travail. [Deux captures isolées](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51286168834) ont retenu 2 156 puis 2 100 issues Polymarket fraîches et refusé l'export GP ancien. Le contrôle historique du même fichier retrouve 2 448 prix ouverts à l'heure réelle du manifeste et zéro 301 secondes plus tard. Il ne crée aucune décision. [La vérification mobile](https://github.com/Ritchy-jpg/NFL-Desk-Snapshots/actions/runs/51286168827) a chargé EARLY et INTELLIGENCE sur le journal 8be43f6f7fd63fb9. La nouvelle cadence ne peut être mesurée en production avant validation et déploiement.
