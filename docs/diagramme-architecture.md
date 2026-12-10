# Diagramme d'architecture

Région : Europe (Stockholm), `eu-north-1`. Bucket : `consumer-reviews-s3`.

```mermaid
flowchart LR
    user([Utilisateur<br/>navigateur])
    site[(Site d'avis<br/>scrapé)]

    subgraph EC2["Amazon EC2 — consumer-reviews-ec2<br/>rôle Reviews-EC2-Role"]
        scraper[Scraper Python<br/>scraper/main.py]
        dash[Dashboard Streamlit<br/>port 8501]
    end

    subgraph S3["Amazon S3 — consumer-reviews-s3"]
        raw[(raw/<br/>reviews_*.json)]
        proc[(processed/<br/>reviews.json<br/>summary.json)]
    end

    lambda[AWS Lambda<br/>consumer-reviews-processor<br/>rôle Reviews-Lambda-Role]
    cw[Amazon CloudWatch Logs<br/>avis lus / nouveaux / erreurs]
    iam{{AWS IAM<br/>rôles et politiques}}

    site -- "1. scraping HTTP" --> scraper
    scraper -- "2. PutObject raw/" --> raw
    raw -- "3. événement ObjectCreated<br/>préfixe raw/, suffixe .json" --> lambda
    lambda <-- "4. lit l'historique, écrit<br/>reviews.json + summary.json" --> proc
    lambda -- "5. ligne de bilan" --> cw
    proc -- "6. GetObject processed/" --> dash
    user -- "7. http://IP:8501" --> dash

    iam -. droits .-> EC2
    iam -. droits .-> lambda
```

| Étape | Description |
|---|---|
| 1–2 | Sur EC2, le scraper collecte les avis et dépose un fichier JSON sous `raw/` |
| 3 | Le dépôt déclenche la Lambda (filtre `raw/` pour éviter une boucle) |
| 4 | La Lambda nettoie, déduplique sur `review_id`, recalcule les indicateurs dans `processed/` |
| 5 | Chaque traitement écrit dans CloudWatch le nombre d'avis lus, de nouveaux avis et d'erreurs |
| 6–7 | Le dashboard Streamlit, hébergé sur EC2, lit `processed/` et s'affiche dans le navigateur |

Droits IAM : EC2 peut `PutObject` sur `raw/*` et `GetObject` sur `processed/*` ;
Lambda lit `raw/*` et `processed/*`, écrit `processed/*` et envoie ses journaux à CloudWatch.
