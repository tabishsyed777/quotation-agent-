import unittest
from decimal import Decimal

from quote_agent import pricing


CFG = {
    "currency": "INR",
    "discount": {
        "basis": "order_value",
        "slabs": [
            {"min_value": 0, "max_value": 50000, "percent": 0},
            {"min_value": 50000, "max_value": 200000, "percent": 2},
            {"min_value": 200000, "max_value": None, "percent": 4},
        ],
    },
    "freight": {"mode": "free_above", "flat_amount": 2500, "free_above": 100000},
    "packing": {"mode": "included"},
    "tax": {"mode": "per_sku", "apply_to_freight": True, "apply_to_packing": True},
    "rounding": {"mode": "nearest", "to": 0.01, "apply_to": "line_and_total"},
}


class TestDiscountSlabs(unittest.TestCase):
    def test_slab_boundaries(self):
        d = CFG["discount"]
        self.assertEqual(pricing.slab_percent(Decimal("0"), CFG)[0], Decimal("0"))
        self.assertEqual(pricing.slab_percent(Decimal("49999.99"), CFG)[0], Decimal("0"))
        self.assertEqual(pricing.slab_percent(Decimal("50000"), CFG)[0], Decimal("2"))
        self.assertEqual(pricing.slab_percent(Decimal("199999"), CFG)[0], Decimal("2"))
        self.assertEqual(pricing.slab_percent(Decimal("200000"), CFG)[0], Decimal("4"))


class TestLine(unittest.TestCase):
    def test_line_math(self):
        r = pricing.compute_line(Decimal("20"), Decimal("9.40"), Decimal("18"), Decimal("2"),
                                 CFG["rounding"])
        self.assertEqual(r.gross, Decimal("188.00"))
        self.assertEqual(r.discount_amount, Decimal("3.76"))
        self.assertEqual(r.net, Decimal("184.24"))
        self.assertEqual(r.tax_amount, Decimal("33.16"))
        self.assertEqual(r.line_total, Decimal("217.40"))

    def test_no_float_drift(self):
        r = pricing.compute_line(Decimal("3"), Decimal("0.1"), Decimal("0"), Decimal("0"),
                                 {"mode": "none", "to": 0.01})
        self.assertEqual(r.gross, Decimal("0.30"))


class TestQuoteTotals(unittest.TestCase):
    def test_free_freight_and_tax(self):
        lines = [{"quantity": 100, "unit_price": 1200, "tax_rate": 18}]
        res = pricing.compute_quote(lines, CFG)
        # 120,000 -> 2% slab
        self.assertEqual(res["merchandise_gross"], Decimal("120000.00"))
        self.assertEqual(res["discount_percent"], Decimal("2"))
        self.assertEqual(res["discount_amount"], Decimal("2400.00"))
        self.assertEqual(res["merchandise_net"], Decimal("117600.00"))
        self.assertEqual(res["freight"], Decimal("0.00"))
        self.assertEqual(res["tax_merchandise"], Decimal("21168.00"))
        self.assertEqual(res["grand_total"], Decimal("138768.00"))

    def test_freight_charged_and_taxed(self):
        lines = [{"quantity": 1, "unit_price": 1000, "tax_rate": 18}]
        res = pricing.compute_quote(lines, CFG)
        self.assertEqual(res["freight"], Decimal("2500.00"))
        self.assertEqual(res["tax_freight"], Decimal("450.00"))
        # 1000 + 0 disc + 2500 freight = 3500 net, tax 180+450=630
        self.assertEqual(res["grand_total"], Decimal("4130.00"))

    def test_unresolved_freight_withholds_total(self):
        cfg = dict(CFG, freight={"mode": "per_kg", "per_kg_rate": 12})
        res = pricing.compute_quote([{"quantity": 1, "unit_price": 100, "tax_rate": 0}], cfg)
        self.assertIsNone(res["grand_total"])
        self.assertFalse(res["resolved"])

    def test_empty_lines_do_not_crash(self):
        res = pricing.compute_quote([], CFG)
        self.assertEqual(res["merchandise_net"], Decimal("0.00"))


if __name__ == "__main__":
    unittest.main()
