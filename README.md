# aws-consumer-reviews
AWS Consumer Reviews
Projet ESGI - M1 IA & Big Data

Objectif
Collecter des avis consommateurs via scraping, les stocker sur AWS S3, les traiter via AWS Lambda et les visualiser avec Streamlit.

Technologies
Python
AWS EC2
AWS S3
AWS Lambda
AWS IAM
AWS CloudWatch
Streamlit
Architecture
Scraping → S3/raw → Lambda → S3/processed → Streamlit → Dashboard

Équipe
Abdelkrim
Shun
Koceila
Daouda
Maxime

## Configuration AWS et documentation

- Bucket : `consumer-reviews-s3`, avec les préfixes `raw/` et `processed/`.
- Région retenue : Europe (Stockholm), `eu-north-1`.
- [Politiques IAM, rôles EC2 et Lambda et étapes de configuration](infrastructure/iam/README.md).
- [Consultation CloudWatch et démonstration de déduplication](docs/cloudwatch.md).
- [Se connecter à la machine EC2 depuis le navigateur AWS](docs/connexion-ec2.md).


