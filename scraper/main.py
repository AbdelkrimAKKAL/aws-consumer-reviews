"""Collecte d'avis par scraping et dépôt du fichier brut sous raw/ dans S3.

Usage :
    python main.py --pages 3                # collecte + écriture locale (output/)
    python main.py --pages 3 --upload       # + dépôt dans S3 (S3_BUCKET requis)
    python main.py --from-file output/x.json --upload --key raw/copie.json
                                            # redépose un fichier existant (démo doublons)

Variables d'environnement (.env) : S3_BUCKET, AWS_REGION (optionnel).
Sur EC2, les droits viennent du rôle IAM : pas de clés dans le code.

Format du fichier brut (JSON, liste d'objets) :
    review_id, source, product, rating (1-5), title, text, date, url, scraped_at
`review_id` est stable (hash de la source + url) : une même page recollectée
donne le même identifiant, ce qui permet à Lambda de dédupliquer entre collectes.
"""
import argparse
import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

SOURCE = "books.toscrape.com"
BASE_URL = "https://books.toscrape.com/catalogue/"
LISTING_URL = BASE_URL + "page-{page}.html"
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
HEADERS = {"User-Agent": "ESGI-student-project/1.0 (cours AWS)"}
OUTPUT_DIR = Path(__file__).parent / "output"

log = logging.getLogger("scraper")


def make_review_id(url: str) -> str:
    return hashlib.sha256(f"{SOURCE}|{url}".encode()).hexdigest()[:16]


def parse_listing(html: str, scraped_at: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    reviews = []
    for article in soup.select("article.product_pod"):
        link = article.h3.a
        url = urljoin(BASE_URL, link["href"])
        rating_cls = next(
            (c for c in article.select_one("p.star-rating")["class"] if c in RATINGS), None
        )
        price = article.select_one("p.price_color").get_text(strip=True)
        stock = article.select_one("p.availability").get_text(strip=True)
        title = link.get("title", link.get_text(strip=True))
        reviews.append(
            {
                "review_id": make_review_id(url),
                "source": SOURCE,
                "product": title,
                "rating": RATINGS.get(rating_cls),
                "title": title,
                "text": f"Prix {re.sub(r'[^0-9.£]', '', price)} - {stock}",
                "date": scraped_at[:10],
                "url": url,
                "scraped_at": scraped_at,
            }
        )
    return reviews


def parse_detail(html: str) -> str:
    """Retourne la description du livre (texte de l'avis), ou une chaîne vide."""
    soup = BeautifulSoup(html, "html.parser")
    desc = soup.select_one("#product_description ~ p")
    return " ".join(desc.get_text().split()) if desc else ""


def fetch_description(session: requests.Session, url: str) -> str:
    for attempt in range(3):
        try:
            resp = session.get(url, timeout=15)
            resp.raise_for_status()
            return parse_detail(resp.text)
        except requests.RequestException as exc:
            log.warning("Détail %s, essai %d/3 : %s", url, attempt + 1, exc)
            time.sleep(1 + attempt)
    return ""


def scrape(pages: int, delay: float = 0.3) -> list[dict]:
    scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    session = requests.Session()
    session.headers.update(HEADERS)
    reviews: list[dict] = []
    for page in range(1, pages + 1):
        url = LISTING_URL.format(page=page)
        resp = session.get(url, timeout=15)
        if resp.status_code == 404:
            log.info("Page %d introuvable, fin de la collecte", page)
            break
        resp.raise_for_status()
        found = parse_listing(resp.text, scraped_at)
        for review in found:
            description = fetch_description(session, review["url"])
            if description:
                review["text"] = description
            time.sleep(delay)
        log.info("Page %d : %d avis", page, len(found))
        reviews.extend(found)
        time.sleep(delay)
    return reviews


def save_local(reviews: list[dict]) -> Path:
    OUTPUT_DIR.mkdir(exist_ok=True)
    name = f"reviews_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.json"
    path = OUTPUT_DIR / name
    path.write_text(json.dumps(reviews, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def upload_to_s3(path: Path, key: str | None = None) -> str:
    import boto3  # import tardif : inutile pour un test purement local

    bucket = os.environ.get("S3_BUCKET")
    if not bucket:
        raise SystemExit("S3_BUCKET n'est pas défini (fichier .env ou variable d'environnement)")
    key = key or f"raw/{path.name}"
    if not key.startswith("raw/"):
        raise SystemExit("La clé doit commencer par raw/ pour déclencher Lambda")
    boto3.client("s3", region_name=os.environ.get("AWS_REGION")).upload_file(
        str(path), bucket, key, ExtraArgs={"ContentType": "application/json"}
    )
    return f"s3://{bucket}/{key}"


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--pages", type=int, default=3, help="nombre de pages à collecter")
    parser.add_argument("--upload", action="store_true", help="déposer le fichier dans S3 sous raw/")
    parser.add_argument("--from-file", type=Path, help="redéposer un fichier existant sans scraper")
    parser.add_argument("--key", help="clé S3 (défaut : raw/<nom du fichier>)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.from_file:
        path = args.from_file
    else:
        reviews = scrape(args.pages)
        path = save_local(reviews)
        log.info("%d avis écrits dans %s", len(reviews), path)

    if args.upload:
        log.info("Déposé : %s", upload_to_s3(path, args.key))


if __name__ == "__main__":
    main()
