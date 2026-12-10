"""Tests de la Lambda sans AWS : un faux client S3 garde les fichiers en mémoire.

Lancer depuis le dossier lambda/ :
    python -m unittest discover -s tests -v
"""
import io
import json
import sys
import unittest
from pathlib import Path

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lambda_function as lf  # noqa: E402

BUCKET = "consumer-reviews-s3"


class FakeS3:
    def __init__(self, deny_missing=False):
        self.files = {}
        self.deny_missing = deny_missing  # simule l'absence de s3:ListBucket

    def get_object(self, Bucket, Key):
        if Key not in self.files:
            code = "AccessDenied" if self.deny_missing else "NoSuchKey"
            raise ClientError({"Error": {"Code": code, "Message": code}}, "GetObject")
        return {"Body": io.BytesIO(self.files[Key])}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.files[Key] = Body

    def put_json(self, key, data):
        self.files[key] = json.dumps(data).encode("utf-8")

    def get_json(self, key):
        return json.loads(self.files[key])


def review(review_id, rating=3, **extra):
    data = {
        "review_id": review_id,
        "source": "books.toscrape.com",
        "product": f"Livre {review_id}",
        "rating": rating,
        "title": f"Livre {review_id}",
        "text": "Un   texte\navec des  espaces ",
        "date": "2026-12-01",
        "url": f"https://books.toscrape.com/{review_id}.html",
        "scraped_at": "2026-12-01T20:48:36+00:00",
    }
    data.update(extra)
    return data


def s3_event(key):
    return {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": key}}}]}


class LambdaTest(unittest.TestCase):
    def setUp(self):
        self.s3 = FakeS3()
        lf._s3 = self.s3
        self.batch = [review("a", 5), review("b", 4), review("c", 1)]

    def run_file(self, key, data):
        self.s3.put_json(key, data)
        return lf.lambda_handler(s3_event(key), None)["processed"][0]

    def test_premier_depot(self):
        result = self.run_file("raw/r1.json", self.batch)
        self.assertEqual(result, {"file": "raw/r1.json", "reviews_read": 3,
                                  "new_reviews": 3, "duplicates": 0, "errors": 0})
        summary = self.s3.get_json(lf.SUMMARY_KEY)
        self.assertEqual(summary["total_unique_reviews"], 3)
        self.assertEqual(summary["average_rating"], 3.33)
        self.assertEqual(summary["rating_distribution"], {"1": 1, "2": 0, "3": 0, "4": 1, "5": 1})
        stored = self.s3.get_json(lf.REVIEWS_KEY)
        self.assertEqual(stored[0]["text"], "Un texte avec des espaces")
        self.assertIn("processed_at", stored[0])

    def test_meme_fichier_sous_un_autre_nom(self):
        self.run_file("raw/r1.json", self.batch)
        before = self.s3.get_json(lf.SUMMARY_KEY)
        result = self.run_file("raw/copie.json", self.batch)
        self.assertEqual(result["new_reviews"], 0)
        self.assertEqual(result["duplicates"], 3)
        after = self.s3.get_json(lf.SUMMARY_KEY)
        for field in ("total_unique_reviews", "average_rating", "rating_distribution"):
            self.assertEqual(before[field], after[field])
        self.assertEqual(after["last_processed_file"], "raw/copie.json")

    def test_meme_evenement_livre_deux_fois(self):
        self.run_file("raw/r1.json", self.batch)
        lf.lambda_handler(s3_event("raw/r1.json"), None)
        self.assertEqual(len(self.s3.get_json(lf.REVIEWS_KEY)), 3)

    def test_nouvelle_collecte_partielle(self):
        self.run_file("raw/r1.json", self.batch)
        result = self.run_file("raw/r2.json", [review("c", 1), review("d", 2)])
        self.assertEqual((result["new_reviews"], result["duplicates"]), (1, 1))
        self.assertEqual(self.s3.get_json(lf.SUMMARY_KEY)["total_unique_reviews"], 4)

    def test_doublon_dans_le_meme_fichier(self):
        result = self.run_file("raw/r1.json", [review("a"), review("a")])
        self.assertEqual((result["new_reviews"], result["duplicates"]), (1, 1))

    def test_note_null_gardee_mais_hors_moyenne(self):
        result = self.run_file("raw/r1.json", [review("a", 4), review("b", None)])
        self.assertEqual((result["new_reviews"], result["errors"]), (2, 0))
        summary = self.s3.get_json(lf.SUMMARY_KEY)
        self.assertEqual(summary["average_rating"], 4.0)
        self.assertEqual(summary["reviews_without_rating"], 1)

    def test_avis_invalides_comptes_en_erreur(self):
        items = [review("a"), review("b", 7), review("", 3), "pas un objet", review("c", True)]
        result = self.run_file("raw/r1.json", items)
        self.assertEqual((result["reviews_read"], result["new_reviews"], result["errors"]), (5, 1, 4))

    def test_fichier_illisible_fait_echouer_sans_rien_ecrire(self):
        self.s3.files["raw/casse.json"] = b"{pas du json"
        with self.assertLogs(level="ERROR"):
            with self.assertRaises(json.JSONDecodeError):
                lf.lambda_handler(s3_event("raw/casse.json"), None)
        self.assertNotIn(lf.SUMMARY_KEY, self.s3.files)

    def test_fichier_qui_nest_pas_une_liste(self):
        with self.assertLogs(level="ERROR"):
            with self.assertRaises(ValueError):
                self.run_file("raw/objet.json", {"review_id": "a"})

    def test_fichier_hors_raw_ignore(self):
        self.s3.put_json("processed/summary.json", {})
        out = lf.lambda_handler(s3_event("processed/summary.json"), None)
        self.assertEqual(out["processed"], [])

    def test_cle_encodee_dans_l_evenement(self):
        self.s3.put_json("raw/ma copie.json", self.batch)
        out = lf.lambda_handler(s3_event("raw/ma+copie.json"), None)
        self.assertEqual(out["processed"][0]["file"], "raw/ma copie.json")

    def test_message_clair_sans_listbucket(self):
        self.s3 = FakeS3(deny_missing=True)
        lf._s3 = self.s3
        self.s3.put_json("raw/r1.json", self.batch)
        with self.assertLogs(level="ERROR"):
            with self.assertRaisesRegex(RuntimeError, "ListBucket"):
                lf.lambda_handler(s3_event("raw/r1.json"), None)


if __name__ == "__main__":
    unittest.main()
