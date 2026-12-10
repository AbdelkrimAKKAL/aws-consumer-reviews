"""Traitement des avis bruts déposés sous raw/ (Membre 3).

Déclencheur : événement S3 ObjectCreated, préfixe raw/, suffixe .json.
Pour chaque fichier déposé :
  1. lit le fichier brut et processed/reviews.json (liste vide au premier passage) ;
  2. nettoie les avis (espaces superflus, review_id obligatoire, note de 1 à 5 ou null) ;
  3. déduplique sur review_id, contre les avis déjà connus et au sein du fichier ;
  4. réécrit processed/reviews.json puis processed/summary.json ;
  5. écrit une ligne de bilan JSON dans CloudWatch.

Un avis invalide est compté dans `errors` sans arrêter le traitement.
Un fichier illisible fait échouer la fonction (visible comme un échec dans
CloudWatch) et rien n'est modifié sous processed/.

Runtime : Python 3.12, bibliothèque standard + boto3 (fourni par Lambda).
"""
import json
import logging
from datetime import datetime, timezone
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

RAW_PREFIX = "raw/"
REVIEWS_KEY = "processed/reviews.json"
SUMMARY_KEY = "processed/summary.json"
FIELDS = ("review_id", "source", "product", "rating", "title", "text", "date", "url", "scraped_at")

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_s3 = None


def get_s3():
    """Client S3 créé une seule fois (réutilisé entre deux exécutions à chaud)."""
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- nettoyage

def clean_str(value) -> str:
    """Supprime les espaces superflus ; None devient une chaîne vide."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def parse_rating(value):
    """Retourne une note entière de 1 à 5, ou None si absente. Lève ValueError sinon."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"note invalide : {value!r}")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, int) or not 1 <= value <= 5:
        raise ValueError(f"note hors de 1 à 5 : {value!r}")
    return value


def clean_review(item) -> dict:
    """Retourne l'avis nettoyé. Lève ValueError si l'avis est invalide."""
    if not isinstance(item, dict):
        raise ValueError("l'avis n'est pas un objet JSON")
    review_id = clean_str(item.get("review_id"))
    if not review_id:
        raise ValueError("review_id manquant")
    review = {field: clean_str(item.get(field)) for field in FIELDS}
    review["review_id"] = review_id
    review["rating"] = parse_rating(item.get("rating"))
    return review


# ------------------------------------------------------------------ calculs

def merge_reviews(existing: list[dict], items: list, processed_at: str) -> tuple[list[dict], dict]:
    """Ajoute les nouveaux avis de `items` à `existing`.

    Retourne (tous les avis, compteurs). Le premier avis vu pour un review_id est
    conservé : un avis déjà connu n'est jamais modifié.
    """
    known = {review["review_id"] for review in existing}
    merged = list(existing)
    stats = {"reviews_read": len(items), "new_reviews": 0, "duplicates": 0, "errors": 0}
    for position, item in enumerate(items):
        try:
            review = clean_review(item)
        except ValueError as exc:
            stats["errors"] += 1
            logger.warning("Avis %d ignoré : %s", position, exc)
            continue
        if review["review_id"] in known:
            stats["duplicates"] += 1
            continue
        review["processed_at"] = processed_at
        known.add(review["review_id"])
        merged.append(review)
        stats["new_reviews"] += 1
    return merged, stats


def compute_summary(reviews: list[dict], last_file: str, updated_at: str) -> dict:
    """Indicateurs lus par le dashboard. Les avis sans note sont exclus de la moyenne."""
    ratings = [r["rating"] for r in reviews if r.get("rating") is not None]
    distribution = {str(n): ratings.count(n) for n in range(1, 6)}
    average = round(sum(ratings) / len(ratings), 2) if ratings else None
    return {
        "total_unique_reviews": len(reviews),
        "average_rating": average,
        "rating_distribution": distribution,
        "reviews_without_rating": len(reviews) - len(ratings),
        "last_processed_file": last_file,
        "last_updated": updated_at,
    }


# ----------------------------------------------------------------------- S3

def read_json(bucket: str, key: str, default=None):
    """Lit un JSON dans S3. Retourne `default` si la clé n'existe pas (et default n'est pas None)."""
    try:
        body = get_s3().get_object(Bucket=bucket, Key=key)["Body"].read()
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if default is not None and code in ("NoSuchKey", "404"):
            return default
        if code == "AccessDenied" and default is not None:
            raise RuntimeError(
                f"Accès refusé à s3://{bucket}/{key}. Si le fichier n'existe pas encore, "
                "le rôle Lambda a besoin de s3:ListBucket (préfixe processed/), "
                "ou il faut déposer une fois un fichier contenant [] à cet emplacement."
            ) from exc
        raise
    return json.loads(body.decode("utf-8-sig"))


def write_json(bucket: str, key: str, data) -> None:
    get_s3().put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType="application/json; charset=utf-8",
    )


# -------------------------------------------------------------- traitement

def process_file(bucket: str, key: str) -> dict:
    """Traite un fichier raw/ et retourne la ligne de bilan."""
    items = read_json(bucket, key)
    if not isinstance(items, list):
        raise ValueError("le fichier brut doit contenir une liste JSON d'avis")

    existing = read_json(bucket, REVIEWS_KEY, default=[])
    if not isinstance(existing, list):
        raise ValueError(f"{REVIEWS_KEY} est corrompu : une liste JSON est attendue")

    timestamp = now_iso()
    merged, stats = merge_reviews(existing, items, timestamp)
    if stats["new_reviews"]:
        write_json(bucket, REVIEWS_KEY, merged)
    write_json(bucket, SUMMARY_KEY, compute_summary(merged, key, timestamp))
    return {"file": key, **stats}


def lambda_handler(event, context):
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])

        # Sécurité si le déclencheur est mal filtré : ne jamais traiter processed/.
        if not key.startswith(RAW_PREFIX) or not key.endswith(".json"):
            logger.warning("Fichier ignoré (hors raw/*.json) : %s", key)
            continue

        try:
            result = process_file(bucket, key)
        except Exception as exc:
            # Échec global : journalisé en ERROR puis relancé pour que l'exécution
            # apparaisse en échec dans Lambda et CloudWatch.
            logger.error(json.dumps({"file": key, "status": "FAILED", "error": str(exc)}, ensure_ascii=False))
            raise
        # Ligne de bilan : une ligne JSON par fichier (format de docs/cloudwatch.md).
        print(json.dumps(result, ensure_ascii=False))
        results.append(result)
    return {"processed": results}
