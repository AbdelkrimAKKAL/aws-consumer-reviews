# Déploiement sur EC2 (Membre 5)

| Paramètre | Valeur |
|---|---|
| Instance | `consumer-reviews-ec2` (Amazon Linux 2023) |
| Région | Europe (Stockholm), `eu-north-1` |
| Rôle IAM | `Reviews-EC2-Role` (écrit `raw/`, lit `processed/`) |
| Bucket | `consumer-reviews-s3` |
| Dossier du projet sur l'EC2 | `/home/ec2-user/aws-consumer-reviews` |
| Dashboard | `http://<IP-publique>:8501` (service systemd `streamlit`) |

Aucune clé AWS sur la machine : le SDK utilise les identifiants temporaires du rôle.

## 1. Ouvrir le port du dashboard

EC2 → Instances → `consumer-reviews-ec2` → onglet **Sécurité** → groupe de sécurité
→ **Modifier les règles entrantes** → Ajouter une règle :

| Type | Port | Source |
|---|---|---|
| TCP personnalisé | 8501 | `Mon IP` (ou `0.0.0.0/0` le temps de la soutenance) |

Garder la règle SSH (22) existante pour EC2 Instance Connect.

## 2. Installer le scraper et le dashboard

Se connecter à l'instance (voir [connexion-ec2.md](connexion-ec2.md)), puis :

```bash
curl -sO https://raw.githubusercontent.com/AbdelkrimAKKAL/aws-consumer-reviews/main/infrastructure/ec2/setup.sh
bash setup.sh
```

Le script installe Python 3.11 et Git, clone le dépôt, crée un environnement
virtuel commun, écrit `.env` (bucket + région), installe le service Streamlit et
teste la lecture de `processed/summary.json`. Il est relançable pour mettre à jour
le code après une fusion sur `main` (`BRANCH=develop bash setup.sh` pour tester `develop`).

## 3. Lancer une collecte

```bash
cd ~/aws-consumer-reviews
source .venv/bin/activate
python scraper/main.py --pages 3 --upload
```

Le fichier est déposé sous `raw/`, ce qui déclenche la Lambda `consumer-reviews-processor`.
**Un seul dépôt à la fois** : la Lambda ne peut pas être limitée à une exécution simultanée
sur le compte école.

## 4. Commandes utiles

| Besoin | Commande |
|---|---|
| État du dashboard | `sudo systemctl status streamlit` |
| Journaux du dashboard | `sudo journalctl -u streamlit -n 50 --no-pager` |
| Redémarrer après une mise à jour | `sudo systemctl restart streamlit` |
| IP publique actuelle | `curl -s https://checkip.amazonaws.com` |

L'IP publique change si l'instance est arrêtée puis redémarrée : la vérifier avant la démo.

## 5. Scénario de démonstration

1. `python scraper/main.py --pages 3 --upload` → noter le nom du fichier affiché.
2. Attendre quelques secondes, ouvrir `http://<IP>:8501` : total d'avis uniques et note moyenne.
3. Redéposer le même fichier sous un autre nom :
   `python scraper/main.py --from-file scraper/output/<fichier>.json --upload --key raw/copie.json`
4. CloudWatch → Log groups → `/aws/lambda/consumer-reviews-processor` → dernier flux :
   la ligne de `raw/copie.json` affiche `"new_reviews": 0`.
5. Rafraîchir le dashboard : mêmes résultats.

## Dépannage

| Symptôme | Cause probable |
|---|---|
| Page du dashboard inaccessible | Port 8501 fermé dans le groupe de sécurité, ou service arrêté |
| `AccessDenied` au dépôt | Rôle `Reviews-EC2-Role` non attaché à l'instance, ou clé hors `raw/` |
| `TypeError: unsupported operand type(s) for \|` | Script lancé avec `python3` (3.9) au lieu du `.venv` (3.11) |
| Dashboard vide au premier lancement | `processed/summary.json` pas encore créé : lancer une collecte |
