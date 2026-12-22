# Audit ASTRA · 21 décembre 2026

Révision de départ 69527da, 532 fichiers suivis dont 519 CSV. Inventaire des fichiers et workflows, analyse syntaxique Python et YAML, examen du scanner et des exports NFL, exécution des tests. La couverture ne constitue pas une revue manuelle de chaque ligne des historiques. Les composants et résultats privés restent dans leur dépôt d’origine.

## Constats

- Les huit derniers départs planifiés du scanner au moment de la vérification ont réussi. L’intervalle entre les départs du 21 décembre à 09:46:13 et 19:32:53 UTC atteint 9 h 46 min 40 s. Le succès d’un job ne garantit pas la cadence.
- Au relevé, 1 282 sélections principales et 4 518 sélections joueurs GP. Le manifeste contrôle les octets. Sur 5 800 lignes, 1 430 sélections bilatérales, 235 joueurs-seuils à cote unique et 4 135 exclusions. Les exclusions incluent les périodes partielles, les contrats non pris en charge, les statuts fermés, les lignes entières et les identités non vérifiables. L’identifiant 765 est ambigu entre yards après réception et yards reçus. Il n’est pas assimilé à 4337.
- Le seuil Pinnacle reste fixé à 45 min. Le dernier horodatage observé est 12:42:36 UTC. L’âge croît après l’audit initial. Aucune position prospective ouverte sur cette capture. Aucune relance payante.
- Les scores historiques agrégés sont moins bons que le marché pour les trois marchés principaux et les quatre catégories de props comparables. Sur les yards à la course, l’intervalle de l’écart de Brier inclut zéro. Les résultats disponibles ne démontrent aucun avantage. Les joueurs et les seuils multiples induisent une dépendance statistique.
- 188 fichiers historiques GP joueurs et 4 principaux examinés pour l’index local. 187 contenus joueurs distincts après déduplication binaire. Les sources restent intactes. Les 134 fichiers joueurs sans heure d’observation explicite ne sont pas utilisés pour le rejeu des prix. 54 fichiers horodatés donnent 3 800 comparaisons. 205 cas sans résultat exploitable sont exclus. Aucune comparaison bilatérale fiable sur les touchdowns et yards reçus dans cet échantillon.

## Limites opérationnelles

Les lectures directes Gamma et le téléchargement d’artefacts via le stockage GitHub sont bloqués dans le cloud de développement. Une panne de collecte est visible même si le calcul local aboutit. Aucun résultat de carnet de substitution. Les lectures réseau, les identités d’exécution et la branche de données en production devront être contrôlées après revue des workflows. Le rattrapage lit jusqu’aux 1 000 derniers artefacts, traite au plus 10 archives par cycle, vérifie leur empreinte GitHub et ne conserve que les lignes NFL. Les artefacts déjà expirés ne sont pas récupérables par ce mécanisme.

Les objets compressés par empreinte et les manifestes de collecte sont conservés sans date d’expiration dans Git après activation. L’index SQLite local est reconstructible. Les plafonds de stockage Git, la durée de vie du dépôt, les droits du jeton et le débit des runners restent des contraintes. Ni l’archivage en production ni un hébergement web permanent ne sont actifs dans cette PR.

Les actualités sont limitées aux changements des rapports de blessures nflverse. Le toit et le repos sont disponibles avant match. Les observations météo historiques sont exclues des prédictions. Aucune prévision météo en direct ni source éditoriale supplémentaire. La validité du prix final, l’activation réelle d’un joueur, les règles de remboursement et la publication exacte des corrections historiques ne sont pas vérifiables dans toutes les sources. Ces limites interdisent de présenter les résultats comme une performance réalisable.

Contrôle structurel des 519 CSV sur 2 104 487 lignes de données. Aucune ligne de longueur incohérente. Un doublon de nom de colonne source_observed_at apparaît dans gp_nfl_selection_quality.csv. La correction est apportée au générateur en amont et les archives restent inchangées. ASTRA lit les exports sources à en-têtes distincts et rejette les identifiants de sélection dupliqués. Fraîcheur GP limitée à 5 minutes.
