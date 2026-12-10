#!/usr/bin/env bash
# Installation du scraper et du dashboard sur l'EC2 (Amazon Linux 2023).
# Usage (sur l'EC2, utilisateur ec2-user) :
#   curl -sO https://raw.githubusercontent.com/AbdelkrimAKKAL/aws-consumer-reviews/main/infrastructure/ec2/setup.sh
#   bash setup.sh            # branche main par défaut
#   BRANCH=develop bash setup.sh
# Le script est relançable : il met à jour le code et les dépendances.
set -euo pipefail

REPO_URL="https://github.com/AbdelkrimAKKAL/aws-consumer-reviews.git"
BRANCH="${BRANCH:-main}"
APP_DIR="$HOME/aws-consumer-reviews"
BUCKET="consumer-reviews-s3"
REGION="eu-north-1"

echo "== 1. Paquets système (git, Python 3.11)"
# Python 3.9 d'Amazon Linux est trop ancien pour le scraper (syntaxe "str | None").
sudo dnf install -y git python3.11 python3.11-pip

echo "== 2. Code source (branche $BRANCH)"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin
  git -C "$APP_DIR" checkout "$BRANCH"
  git -C "$APP_DIR" reset --hard "origin/$BRANCH"
else
  git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

echo "== 3. Environnement Python commun"
python3.11 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip -q
for req in scraper/requirements.txt dashboard/requirements.txt; do
  [ -s "$APP_DIR/$req" ] && "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/$req"
done
# Garantit les dépendances minimales même si un requirements.txt est vide.
"$APP_DIR/.venv/bin/pip" install -q streamlit boto3 python-dotenv requests beautifulsoup4

echo "== 4. Configuration (.env, ignoré par Git, sans clé AWS)"
cat > "$APP_DIR/.env" <<ENV
S3_BUCKET=$BUCKET
AWS_REGION=$REGION
ENV
cp "$APP_DIR/.env" "$APP_DIR/scraper/.env"
cp "$APP_DIR/.env" "$APP_DIR/dashboard/.env"

echo "== 5. Service Streamlit (port 8501, redémarre seul)"
sudo cp "$APP_DIR/infrastructure/ec2/streamlit.service" /etc/systemd/system/streamlit.service
sudo systemctl daemon-reload
sudo systemctl enable --now streamlit
sudo systemctl restart streamlit

echo "== 6. Vérification de l'accès S3 via le rôle IAM"
"$APP_DIR/.venv/bin/python" - <<PY
import boto3
s3 = boto3.client("s3", region_name="$REGION")
try:
    body = s3.get_object(Bucket="$BUCKET", Key="processed/summary.json")["Body"].read()
    print("OK lecture processed/summary.json :", body[:200].decode())
except Exception as exc:
    print("ATTENTION lecture processed/summary.json :", exc)
PY

IP=$(curl -s -m 3 https://checkip.amazonaws.com || echo "<IP-publique>")
echo
echo "Terminé. Dashboard : http://$IP:8501"
echo "(le port 8501 doit être ouvert dans le groupe de sécurité de l'instance)"
