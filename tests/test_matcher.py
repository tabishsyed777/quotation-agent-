import unittest
from decimal import Decimal

from quote_agent.matcher import EXACT, NOT_FOUND, POSSIBLE, match_item
from quote_agent.price_sheet import SheetItem


def item(sku, name, aliases=(), spec="", unit="piece"):
    return SheetItem(
        sku=sku, name=name, aliases=list(aliases), specification=spec, unit=unit,
        unit_price=Decimal("10"), tax_rate=Decimal("18"), moq=Decimal("1"),
        stock=Decimal("100"), lead_time="3-5 days",
    )


SHEET = [
    item("A-401", "Hex Bolt M10x40 Zinc", ["M10 bolt"], "Grade 8.8 zinc plated", "1000 pcs"),
    item("A-402", "Hex Bolt M12x50 Zinc", ["M12 bolt"], "Grade 8.8 zinc plated", "1000 pcs"),
    item("A-403", "Hex Bolt M12x60 Stainless", ["M12 SS bolt"], "A4-70 stainless steel", "1000 pcs"),
    item("B-110", "Cutting Wheel 4 inch", ["cutting disc 100mm"], "100 x 1.2 x 16 mm", "box of 25"),
    item("B-111", "Cutting Wheel 4 inch Premium", ["premium cut off"], "100 x 1.6 x 16 mm", "box of 25"),
]


class TestMatching(unittest.TestCase):
    def test_sku_code_is_exact(self):
        m = match_item("A-402", SHEET)
        self.assertEqual(m.status, EXACT)
        self.assertEqual(m.sku, "A-402")

    def test_full_name_exact(self):
        m = match_item("Hex Bolt M10x40 Zinc", SHEET)
        self.assertEqual(m.status, EXACT)
        self.assertEqual(m.sku, "A-401")

    def test_alias_exact(self):
        m = match_item("need 5 boxes of cutting disc 100mm", SHEET)
        self.assertEqual(m.status, EXACT)
        self.assertEqual(m.sku, "B-110")

    def test_generic_word_is_ambiguous(self):
        m = match_item("hex bolt", SHEET)
        self.assertEqual(m.status, POSSIBLE)
        self.assertIsNone(m.sku)
        self.assertGreaterEqual(len(m.candidates), 2)

    def test_incomplete_spec_is_possible(self):
        m = match_item("Cutting Wheel 4 inch", SHEET)
        # Sheet has both a standard and a premium 4" wheel with different thickness
        self.assertIn(m.status, {EXACT, POSSIBLE})
        if m.status == EXACT:
            self.assertEqual(m.sku, "B-110")

    def test_specific_alias_is_trusted(self):
        # "M12 bolt" is listed as an alias for A-402 and nothing else, so the
        # customer has named the product even without repeating "zinc".
        m = match_item("M12 bolt", SHEET)
        self.assertEqual(m.status, EXACT)
        self.assertEqual(m.sku, "A-402")

    def test_generic_word_with_missing_attribute_is_possible(self):
        m = match_item("measure 12 hex bolts please", SHEET)
        self.assertEqual(m.status, POSSIBLE)
        self.assertIsNone(m.sku)

    def test_unknown_product(self):
        m = match_item("welding rod 3.15mm", SHEET)
        self.assertEqual(m.status, NOT_FOUND)

    def test_typo_still_found(self):
        m = match_item("cuting wheel 4 inch", SHEET)
        self.assertIn(m.status, {EXACT, POSSIBLE})

    def test_thickness_disambiguates(self):
        m = match_item("Cutting Wheel 4 inch Premium", SHEET)
        self.assertEqual(m.status, EXACT)
        self.assertEqual(m.sku, "B-111")


if __name__ == "__main__":
    unittest.main()
