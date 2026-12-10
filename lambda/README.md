# Lambda : nettoyage, déduplication et indicateurs (Membre 3)

Fonction AWS : `consumer-reviews-processor` (région Stockholm, `eu-north-1`),
rôle `Reviews-Lambda-Role`, runtime **Python 3.12**, handler `lambda_function.lambda_handler`.

## Ce que fait la fonction

À chaque fichier `.json` déposé sous `raw/` dans `consumer-reviews-s3` :

1. lit le fichier brut et `processed/reviews.json` (liste vide au premier passage) ;
2. nettoie chaque avis : espaces superflus supprimés, `review_id` obligatoire,
   `rating` entier de 1 à 5 ou `null` ;
3. déduplique sur `review_id` (contre les avis connus et au sein du fichier) ;
4. réécrit `processed/reviews.json` puis `processed/summary.json` ;
5. écrit une ligne de bilan JSON dans CloudWatch.

| Cas | Comportement |
|---|---|
| Avis invalide (pas de `review_id`, note hors 1 à 5) | ignoré et compté dans `errors`, le reste est traité |
| Note `null` | avis gardé, exclu de la moyenne et de la distribution |
| Même fichier redéposé sous un autre nom | `new_reviews` = 0, indicateurs inchangés |
| Fichier illisible ou qui n'est pas une liste | log `ERROR`, la fonction échoue, rien n'est écrit sous `processed/` |
| Clé hors de `raw/*.json` | ignorée (protection contre une boucle si le déclencheur est mal filtré) |

## Fichiers produits

`processed/reviews.json` : liste des avis uniques, mêmes champs que le fichier brut
(section 4 de `docs/architecture.md`) + `processed_at` (horodatage UTC du traitement).

`processed/summary.json` (lu par le dashboard) :

```json
{
  "total_unique_reviews": 40,
  "average_rating": 2.98,
  "rating_distribution": {"1": 8, "2": 9, "3": 7, "4": 8, "5": 8},
  "reviews_without_rating": 0,
  "last_processed_file": "raw/reviews_20261201T204840.json",
  "last_updated": "2026-12-01T20:49:10+00:00"
}
```

`average_rating` est arrondie à 2 décimales ; elle vaut `null` si aucun avis n'a de note.

Ligne de bilan CloudWatch (une par fichier, format de `docs/cloudwatch.md`) :

```json
{"file": "raw/reviews_20261201T204840.json", "reviews_read": 40, "new_reviews": 40, "duplicates": 0, "errors": 0}
```

## Tests locaux (sans AWS)

```
cd lambda
pip install boto3
python -m unittest discover -s tests -v
```

## Configuration AWS

- Délai d'expiration : 30 s ; mémoire : 256 Mo.
- Concurrence réservée : 1 si le compte le permet (évite que deux dépôts simultanés
  s'écrasent dans `reviews.json`). Sinon, déposer les fichiers un par un.
- Déclencheur S3 : `consumer-reviews-s3`, tous les événements de création d'objet,
  préfixe `raw/`, suffixe `.json`.
- Droit nécessaire en plus de `Reviews-Lambda-S3` : `s3:ListBucket` sur le bucket,
  limité au préfixe `processed/`. Sans lui, S3 répond « accès refusé » au lieu de
  « fichier absent » au premier passage :

```json
{
  "Effect": "Allow",
  "Action": "s3:ListBucket",
  "Resource": "arn:aws:s3:::consumer-reviews-s3",
  "Condition": {"StringLike": {"s3:prefix": "processed/*"}}
}
```

  À défaut, déposer une fois un fichier `processed/reviews.json` contenant `[]`.

## Test manuel sur AWS

`samples/reviews_test.json` contient 3 avis de test, et `samples/event_test.json`
un événement de test pour la console Lambda (il pointe vers `raw/reviews_test.json`).
