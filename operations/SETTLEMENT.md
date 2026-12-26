# Contrôle de preuve avant règlement PAPER

Proposition indépendante soumise à validation. Le point d'entrée LIVE applique `operations.settlement.restrict` avant le cycle. Le CLI EARLY passe un lecteur filtré à `update`. Les appels Python directs au moteur gelé restent des fonctions bas niveau qui supposent des entrées déjà validées. Utiliser uniquement les deux CLI pour les traitements opérationnels.

## Règles d'admission proposées

- Conserver le délai minimal de 24 h et les suspensions existantes. Vérifier la clé NFL 2026 REG, la date et les deux équipes. Exiger deux scores décimaux non négatifs et un seul marqueur final END_GAME en dernière ligne du jeu par jeu nflverse. Les scores finaux et cumulés du jeu par jeu doivent correspondre au calendrier. Un score nul reste valide.
- Pour chaque joueur exiger une statistique unique de la bonne saison, équipe et semaine et une trace GSIS sur une action. Les pénalités seules et les actions annulées sont insuffisantes. Ce contrôle conservateur peut laisser des joueurs sans statistique offensive en attente, y compris si un snap a bien été joué. La participation ne prouve pas une condition GP particulière.
- Une source absente ou contradictoire reporte le règlement. Les remboursements du protocole concernent les pushes. Aucun zéro, abandon, forfait ou remboursement n’est déduit d’une statistique absente. La composition des TD reste le proxy V2. Les termes opérateur demeurent incertains. Un règlement désigne exclusivement le traitement virtuel V2.
- Chaque admission garde les références dans `history/settlement/<sha256>.gz` sur astra-live. Pour LIVE, voir la source settlement de l'événement. Pour EARLY, les empreintes des CSV filtrés du champ results.evidence permettent de retrouver les empreintes originales et le contrôle de fin de rencontre. Le jeu par jeu 2026 compressé est téléchargé à la demande et mis en cache au plus 180 secondes dans le même job. Les autres données proviennent des lectures nflverse existantes.

Cette proposition peut retarder la libération de capital virtuel. Elle ne modifie aucun enregistrement passé, aucune position, aucun coefficient, aucune règle d'entrée, aucun seuil EV ni aucun fichier protégé par `operations/frozen.sha256`. Aucun recalcul des règlements lors de la relecture. Une correction tardive nécessite un examen distinct. Le filtre ne dépend pas de REVIEW.

## Contrôles

```sh
sha256sum --check operations/frozen.sha256
python -m unittest discover -s tests
```

Essai isolé sur une copie du cycle 34, rencontre 2026_16_HOU_PHI. Le jeu par jeu se termine à l'action 4296, Houston 17 et Philadelphia 13. À la borne théorique H+24, les copies admettent 31 décisions CONFIRMED et 20 EARLY. L'essai ne constate aucun règlement réel de production et ne produit aucun bénéfice comptabilisé.
