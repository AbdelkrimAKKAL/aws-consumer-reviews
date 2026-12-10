"""Lecture des résultats de la Lambda (Membre 4).

Source : s3://<S3_BUCKET>/processed/ ou, si LOCAL_DATA_DIR est défini, un dossier
local contenant les mêmes fichiers (démo et tests sans AWS).
"""
import json
import os
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

SUMMARY = "summary.json"
REVIEWS = "reviews.json"
# Sans s3:ListBucket, S3 répond AccessDenied quand un fichier n'existe pas :
# on ne peut pas distinguer « absent » de « interdit ».
MISSING_OR_DENIED = {"NoSuchKey", "404", "AccessDenied", "403"}


class NoData(Exception):
    """Résultats absents (ou lecture refusée)."""


class DataError(Exception):
    """Résultats illisibles ou S3 injoignable."""


def read_json(name: str):
    """Lit processed/<name> et retourne son contenu JSON."""
    local = os.getenv("LOCAL_DATA_DIR")
    try:
        if local:
            raw = (Path(local) / name).read_bytes()
        else:
            s3 = boto3.client(
                "s3",
                region_name=os.getenv("AWS_REGION", "eu-north-1"),
                config=Config(connect_timeout=5, read_timeout=10),
            )
            bucket = os.getenv("S3_BUCKET", "consumer-reviews-s3")
            raw = s3.get_object(Bucket=bucket, Key=f"processed/{name}")["Body"].read()
        return json.loads(raw)
    except FileNotFoundError as exc:
        raise NoData(f"{name} introuvable") from exc
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in MISSING_OR_DENIED:
            raise NoData(f"processed/{name} : {code}") from exc
        raise DataError(f"processed/{name} : {code}") from exc
    except (BotoCoreError, OSError) as exc:
        raise DataError(str(exc)) from exc
    except ValueError as exc:
        raise DataError(f"{name} n'est pas un JSON valide") from exc


def distribution(summary: dict) -> dict[int, int]:
    """Nombre d'avis pour chaque note de 1 à 5 (0 si la note est absente)."""
    counts = summary.get("rating_distribution") or {}
    return {n: int(counts.get(str(n), 0)) for n in range(1, 6)}


def satisfaction(summary: dict) -> float | None:
    """Part (en %) des avis notés 4 ou 5 parmi les avis notés."""
    counts = distribution(summary)
    total = sum(counts.values())
    return 100 * (counts[4] + counts[5]) / total if total else None
