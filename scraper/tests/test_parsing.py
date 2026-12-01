import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402

LISTING = """
<ol><li><article class="product_pod">
  <p class="star-rating Three"></p>
  <h3><a href="a-light-in-the-attic_1000/index.html" title="A Light in the Attic">A Light in ...</a></h3>
  <p class="price_color">£51.77</p>
  <p class="instock availability"> In stock </p>
</article></li></ol>
"""

DETAIL = """
<div id="product_description" class="sub-header"><h2>Product Description</h2></div>
<p>Une   description
du livre.</p>
"""


class ParsingTest(unittest.TestCase):
    def test_parse_listing(self):
        reviews = main.parse_listing(LISTING, "2026-12-01T10:00:00+00:00")
        self.assertEqual(len(reviews), 1)
        r = reviews[0]
        self.assertEqual(r["product"], "A Light in the Attic")
        self.assertEqual(r["rating"], 3)
        self.assertEqual(r["date"], "2026-12-01")
        self.assertTrue(r["url"].endswith("a-light-in-the-attic_1000/index.html"))

    def test_review_id_stable(self):
        a = main.parse_listing(LISTING, "2026-12-01T10:00:00+00:00")[0]
        b = main.parse_listing(LISTING, "2026-12-02T10:00:00+00:00")[0]
        self.assertEqual(a["review_id"], b["review_id"])

    def test_parse_detail(self):
        self.assertEqual(main.parse_detail(DETAIL), "Une description du livre.")

    def test_parse_detail_sans_description(self):
        self.assertEqual(main.parse_detail("<html></html>"), "")


if __name__ == "__main__":
    unittest.main()
