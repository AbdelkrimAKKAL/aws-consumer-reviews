# Architecture et contrat entre membres

> **Statut : proposition à valider par les 5 membres.** Une fois validé, ce document
> fait foi. Toute modification passe par une PR vers `develop`.

## 1. Vue d'ensemble

```
Scraper (EC2) ──► s3://<bucket>/raw/*.json ──(événement S3)──► Lambda
                                                                 │
Dashboard Streamlit (EC2) ◄── s3://<bucket>/processed/* ◄────────┘
                                         Lambda ──► CloudWatch Logs
```

| Service    | Rôle dans le projet                                                  | Responsable |
|------------|----------------------------------------------------------------------|-------------|
| EC2        | Exécute le scraper et héberge le dashboard Streamlit                 | Membre 5    |
| S3         | Stocke `raw/` (avis bruts) et `processed/` (résultats)               | Membre 1 (raw), Membre 3 (processed) |
| Lambda     | Nettoie, déduplique, calcule les indicateurs, écrit `processed/`     | Membre 3    |
| IAM        | Droits d'EC2 et de Lambda (moindre privilège)                        | Membre 2    |
| CloudWatch | Journaux de traitement par fichier                                   | Membre 2 + 3 |

Répartition (d'après le salon Discord du groupe) : M1 scraping/dépôt S3 (Daouda),
M2 IAM + CloudWatch (Abdelkrim), M3 Lambda (Koconut), M4 dashboard Streamlit (KC),
M5 EC2, déploiement, documentation et diagrammes (**non attribué**).

## 2. Décisions communes à prendre (à remplir)

| Décision                | Valeur                                 |
|-------------------------|----------------------------------------|
| Nom du bucket S3        | `À DÉFINIR` (ex. `esgi-aws-reviews-<groupe>`) |
| Région AWS              | `À DÉFINIR` (ex. `eu-west-3`)          |
| Source scrapée          | `À DÉFINIR` (défaut actuel : books.toscrape.com ; `text` = description du livre, `rating` = note de 1 à 5) |
| Runtime Lambda          | Python 3.12, bibliothèques standard + boto3 (pas de pandas) |

La source choisie influence le nettoyage : si elle fournit de vrais commentaires,
`text` contient l'avis et `date` sa date de publication.

## 3. Arborescence S3

```
s3://<bucket>/
├── raw/                      # déposé par le scraper, un fichier par collecte
│   └── reviews_20261201T204840.json
└── processed/                # écrit uniquement par Lambda
    ├── reviews.json          # tous les avis uniques nettoyés (sert aussi d'état pour la déduplication)
    └── summary.json          # indicateurs lus par le dashboard
```

Règles :
- Le scraper n'écrit **que** sous `raw/`, ne modifie ni ne supprime jamais un fichier existant.
- Lambda n'écrit **que** sous `processed/`.
- Le dashboard lit **uniquement** `processed/summary.json` et `processed/reviews.json`.

## 4. Contrat : fichier brut `raw/*.json`

Un fichier = une collecte = une liste JSON (UTF-8) d'objets :

| Champ        | Type          | Description                                              |
|--------------|---------------|----------------------------------------------------------|
| `review_id`  | string        | Identifiant stable : `sha256(source + "\|" + url)[:16]`. Même avis recollecté, même id |
| `source`     | string        | Site d'origine (ex. `books.toscrape.com`)                |
| `product`    | string        | Produit ou service évalué                                |
| `rating`     | int (1 à 5)   | Note. Peut être `null` si non trouvée                    |
| `title`      | string        | Titre de l'avis                                          |
| `text`       | string        | Contenu de l'avis                                        |
| `date`       | string        | Date ISO `YYYY-MM-DD`                                    |
| `url`        | string        | Page d'origine                                           |
| `scraped_at` | string        | Horodatage UTC ISO 8601 de la collecte                   |

Nom de fichier : `reviews_<YYYYmmddTHHMMSS>.json`. Exemple :

```json
[
  {
    "review_id": "386ef4a5b2e11a84",
    "source": "books.toscrape.com",
    "product": "A Light in the Attic",
    "rating": 3,
    "title": "A Light in the Attic",
    "text": "It's hard to imagine a world without A Light in the Attic. ...",
    "date": "2026-12-01",
    "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
    "scraped_at": "2026-12-01T20:48:36+00:00"
  }
]
```

## 5. Contrat : traitement Lambda

**Déclencheur** : événement S3 `ObjectCreated` avec filtre de préfixe **`raw/`** et suffixe
`.json`. Le filtre est obligatoire : sans lui, l'écriture dans `processed/` relancerait
la fonction en boucle.

**Traitement pour chaque fichier déposé** :
1. Lire le fichier `raw/...` et `processed/reviews.json` (vide au premier passage).
2. Nettoyer : supprimer les espaces superflus, ignorer les avis sans `review_id`,
   rejeter une `rating` hors de 1 à 5 (compter l'avis en erreur).
3. Dédupliquer sur `review_id` contre `processed/reviews.json` et au sein du fichier.
4. Ajouter les nouveaux avis, réécrire `processed/reviews.json`.
5. Recalculer et écrire `processed/summary.json`.
6. Journaliser le résultat dans CloudWatch.

Une copie du même fichier sous un autre nom doit donc donner **0 nouvel avis** et un
`summary.json` inchangé (à part `last_processed_file`).

### `processed/summary.json`

```json
{
  "total_unique_reviews": 40,
  "average_rating": 2.95,
  "rating_distribution": {"1": 8, "2": 9, "3": 7, "4": 8, "5": 8},
  "last_processed_file": "raw/reviews_20261201T204840.json",
  "last_updated": "2026-12-01T20:49:10+00:00"
}
```

### Journal CloudWatch (une ligne JSON par fichier traité)

```json
{"file": "raw/reviews_20261201T204840.json", "reviews_read": 40, "new_reviews": 40, "duplicates": 0, "errors": 0}
```

En cas d'erreur, `errors` > 0 et le message d'exception est journalisé au niveau `ERROR`.
La fonction ne doit pas planter sur un seul avis invalide.

## 6. Droits IAM (moindre privilège)

| Identité         | Droits nécessaires                                                                 |
|------------------|------------------------------------------------------------------------------------|
| Rôle EC2         | `s3:PutObject` sur `raw/*` ; `s3:GetObject` et `s3:ListBucket` sur `processed/*`   |
| Rôle Lambda      | `s3:GetObject` sur `raw/*` et `processed/*` ; `s3:PutObject` sur `processed/*` ; `logs:CreateLogGroup`, `logs:CreateLogStream`, `logs:PutLogEvents` |

Aucune clé d'accès dans le code ni dans Git : EC2 et Lambda utilisent leurs rôles.
En local, les identifiants viennent de `aws configure` ou du fichier `.env` (ignoré par Git).

## 7. Configuration

Variables communes (`.env` en local, jamais commité) :

| Variable      | Utilisée par             | Exemple             |
|---------------|--------------------------|---------------------|
| `S3_BUCKET`   | scraper, dashboard, Lambda | `esgi-aws-reviews-g1` |
| `AWS_REGION`  | scraper, dashboard       | `eu-west-3`         |

## 8. Scénario de démonstration

1. Sur EC2, lancer une collecte :
   `python scraper/main.py --pages 3 --upload`
2. Vérifier dans S3 la présence de `raw/reviews_<date>.json` puis de `processed/summary.json`.
3. Ouvrir le dashboard Streamlit : total d'avis uniques et note moyenne affichés.
4. Redéposer le même fichier sous un autre nom :
   `python scraper/main.py --from-file scraper/output/<fichier>.json --upload --key raw/copie.json`
5. Dans CloudWatch, vérifier la ligne du fichier `raw/copie.json` : `new_reviews` = 0.
6. Rafraîchir le dashboard : les résultats sont identiques.

## 9. Workflow Git

- `main` : versions stables et testées uniquement.
- `develop` : intégration. Les PR des branches `feature/*` ciblent `develop`.
- Une branche par membre (`feature/scraping`, `feature/lambda`, `feature/dashboard`, ...).
- Messages de commit : voir les conventions du README.
