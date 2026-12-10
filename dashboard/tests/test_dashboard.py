"""Tests du dashboard, sans AWS. Lancement : python -m unittest discover -s tests -v"""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st
from botocore.exceptions import ClientError, NoCredentialsError
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import data  # noqa: E402

EMPTY = {
    "total_unique_reviews": 0,
    "average_rating": None,
    "rating_distribution": {str(n): 0 for n in range(1, 6)},
    "reviews_without_rating": 0,
    "last_processed_file": None,
    "last_updated": None,
}


class DataTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("LOCAL_DATA_DIR", None)
        os.environ["S3_BUCKET"] = "seau"

    def read(self, **behaviour):
        with mock.patch("data.boto3.client") as client:
            client.return_value.get_object.configure_mock(**behaviour)
            try:
                return data.read_json(data.SUMMARY)
            finally:
                self.call = client.return_value.get_object.call_args

    def test_lit_le_bon_fichier(self):
        self.assertEqual(self.read(return_value={"Body": io.BytesIO(b'{"a": 1}')}), {"a": 1})
        self.assertEqual(self.call.kwargs, {"Bucket": "seau", "Key": "processed/summary.json"})

    def test_absent_ou_interdit(self):
        for code in ("NoSuchKey", "AccessDenied"):
            with self.subTest(code), self.assertRaises(data.NoData):
                self.read(side_effect=ClientError({"Error": {"Code": code}}, "GetObject"))

    def test_autres_erreurs(self):
        for exc in (ClientError({"Error": {"Code": "NoSuchBucket"}}, "GetObject"), NoCredentialsError()):
            with self.subTest(str(exc)), self.assertRaises(data.DataError):
                self.read(side_effect=exc)

    def test_json_invalide(self):
        with self.assertRaises(data.DataError):
            self.read(return_value={"Body": io.BytesIO(b"{")})

    def test_satisfaction(self):
        self.assertEqual(data.satisfaction({"rating_distribution": {"1": 1, "4": 1, "5": 2}}), 75)
        self.assertIsNone(data.satisfaction(EMPTY))


class AppTestCase(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        patcher = mock.patch.dict(os.environ, LOCAL_DATA_DIR=folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, summary, reviews):
        (self.dir / "summary.json").write_text(json.dumps(summary))
        (self.dir / "reviews.json").write_text(json.dumps(reviews))

    def write_samples(self):
        for name in ("summary.json", "reviews.json"):
            (self.dir / name).write_bytes((ROOT / "samples" / name).read_bytes())

    def run_app(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def metrics(self, app):
        return [m.value for m in app.metric]

    def test_indicateurs(self):
        self.write_samples()
        self.assertEqual(self.metrics(self.run_app()), ["12", "3,73 / 5", "64 %"])

    def test_aucune_donnee(self):
        app = self.run_app()
        self.assertIn("Aucune donnée", app.info[0].value)
        self.assertFalse(app.metric)

    def test_resultats_vides(self):
        self.write(EMPTY, [])
        self.assertEqual(self.metrics(self.run_app()), ["0", "Aucune note", "Aucune note"])

    def test_filtres(self):
        self.write_samples()
        app = self.run_app()
        app.text_input[0].set_value("soumission").run()
        self.assertEqual(len(app.dataframe[0].value), 2)
        app.text_input[0].set_value("(").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 0)
        app.text_input[0].set_value("")
        app.selectbox[0].set_value(5).run()
        self.assertEqual(len(app.dataframe[0].value), 4)

    def test_rafraichir(self):
        self.write_samples()
        app = self.run_app()
        summary = json.loads((self.dir / "summary.json").read_text())
        summary["total_unique_reviews"] = 99
        (self.dir / "summary.json").write_text(json.dumps(summary))
        app.run()
        self.assertEqual(app.metric[0].value, "12")  # encore en cache
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "99")


if __name__ == "__main__":
    unittest.main()
