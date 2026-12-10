# Dashboard Streamlit (Membre 4)

Affiche les résultats écrits par la Lambda dans `processed/` :

- total d'avis uniques, note moyenne et satisfaction (part des avis notés 4 ou 5) ;
- répartition des notes de 1 à 5 ;
- liste des avis, avec recherche et filtre par note.

## Lancer sans AWS

Les fichiers de `samples/` contiennent des avis **fictifs**.

```bash
cd dashboard
pip install -r requirements.txt
LOCAL_DATA_DIR=samples streamlit run app.py
```

## Lancer avec S3

```bash
S3_BUCKET=consumer-reviews-s3 AWS_REGION=eu-north-1 streamlit run app.py
```

Sur l'EC2, `setup.sh` fournit ces variables et le rôle IAM donne l'accès à S3.

## Actualisation

Les données sont relues au plus toutes les 30 secondes, quand la page est
rechargée. Le bouton **Rafraîchir** les relit immédiatement.

## Tests

```bash
cd dashboard
python -m unittest discover -s tests -v
```
