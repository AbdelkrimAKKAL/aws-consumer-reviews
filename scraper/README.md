# Scraper

Collecte des avis (books.toscrape.com, description du livre dans `text`) et dépôt
du fichier brut sous `raw/` dans S3. Format des fichiers : voir `docs/architecture.md`.

## Installation

```
cd scraper
python -m venv venv
venv\Scripts\activate        # Linux/EC2 : source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # puis renseigner S3_BUCKET et AWS_REGION
```

## Utilisation

| Besoin | Commande |
|---|---|
| Collecte locale (dossier `output/`) | `python main.py --pages 3` |
| Collecte + dépôt S3 sous `raw/` | `python main.py --pages 3 --upload` |
| Redéposer un fichier sous un autre nom (démo doublons) | `python main.py --from-file output/<fichier>.json --upload --key raw/copie.json` |

La clé S3 doit commencer par `raw/` : c'est ce préfixe qui déclenche Lambda.
Les identifiants AWS viennent du rôle IAM (EC2) ou de `aws configure` en local.

## Tests

```
python -m unittest discover -s tests
```
