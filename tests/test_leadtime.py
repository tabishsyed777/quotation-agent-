import os
import tempfile
import unittest
from datetime import date

from quote_agent.draft import build_draft
from quote_agent.leadtime import (
    RESOLVED,
    UNRESOLVED,
    add_working_days,
    parse_lead_time,
    worst_lead_time,
)

SHEET_HEADER = ("sku,name,aliases,specification,unit,unit_price,tax_rate,moq,stock,lead_time\n"
                "L-1,Widget,widget,Standard,pcs,100.00,18,1,1000,{lead}\n")
CFG = {
    "company": {"name": "Test Co", "role": "trader", "quote_prefix": "TST"},
    "currency": "INR",
    "discount": {"basis": "line_value", "slabs": [{"min_value": 0, "max_value": None, "percent": 0}]},
    "freight": {"mode": "flat", "flat_amount": 0},
    "tax": {"mode": "per_sku", "apply_to_freight": False},
    "payment_terms": {"standard": "30% advance", "credit_check_required": False},
    "validity_days": 15,
    "approval": {"above_amount": 10000000, "approver": "Sales Manager"},
    "rounding": {"mode": "nearest", "to": 0.01},
    "moq_policy": "escalate",
}
DUMMY = ("Company: Dummy Customer Pvt Ltd\nEmail: purchase@dummy.example\n"
         "Delivery address: Nagpur\nRequired by: 30/12/2026\n")
TODAY = date(2026, 12, 11)


class TestParsing(unittest.TestCase):
    """The five forms the review asked for, plus the neighbours."""

    def test_two_weeks(self):
        p = parse_lead_time("2 weeks")
        self.assertEqual(p.status, RESOLVED)
        self.assertEqual(p.days, 14)

    def test_two_to_three_weeks_uses_longer_end(self):
        p = parse_lead_time("2-3 weeks")
        self.assertEqual(p.status, RESOLVED)
        self.assertEqual(p.days, 21)

    def test_one_month(self):
        p = parse_lead_time("1 month")
        self.assertEqual(p.status, RESOLVED)
        # a month is taken as its longest, so a date is never promised early
        self.assertEqual(p.days, 31)

    def test_ten_working_days(self):
        p = parse_lead_time("10 working days")
        self.assertEqual(p.status, RESOLVED)
        self.assertIsNone(p.days)
        self.assertEqual(p.working_days, 10)

    def test_blank_is_unresolved_not_zero(self):
        p = parse_lead_time("")
        self.assertEqual(p.status, UNRESOLVED)
        self.assertIsNone(p.days)
        self.assertIsNone(p.earliest_date(TODAY))
        self.assertIn("no lead time", p.note)

    def test_days_range(self):
        self.assertEqual(parse_lead_time("3-5 days").days, 5)
        self.assertEqual(parse_lead_time("7-10 days").days, 10)

    def test_single_day(self):
        self.assertEqual(parse_lead_time("3 days").days, 3)

    def test_business_days_synonym(self):
        p = parse_lead_time("3 to 5 business days")
        self.assertEqual(p.status, RESOLVED)
        self.assertEqual(p.working_days, 5)

    def test_decorated_text(self):
        for text in ("approx. 3-5 days", "approximately 2 weeks", "within 1 month",
                     "3-5 days (subject to stock)", "Lead time: 2-3 weeks"):
            with self.subTest(text=text):
                self.assertEqual(parse_lead_time(text).status, RESOLVED)

    def test_unclear_text_is_unresolved(self):
        for text in ("ships soon", "as per availability", "5-3 days", "TBD", "2 fortnights"):
            with self.subTest(text=text):
                p = parse_lead_time(text)
                self.assertEqual(p.status, UNRESOLVED)
                self.assertIsNone(p.days)
                self.assertIsNone(p.earliest_date(TODAY))


class TestArithmetic(unittest.TestCase):
    def test_earliest_date_calendar(self):
        self.assertEqual(parse_lead_time("2 weeks").earliest_date(TODAY), date(2026, 12, 25))

    def test_earliest_date_working_days_skips_weekend(self):
        # 11 Dec 2026 is a Friday; 10 working days later is Fri 25 Dec
        self.assertEqual(add_working_days(date(2026, 12, 11), 10), date(2026, 12, 25))

    def test_working_days_skip_holidays(self):
        self.assertEqual(add_working_days(date(2026, 12, 11), 1, {date(2026, 12, 14)}),
                         date(2026, 12, 15))

    def test_earliest_date_for_month(self):
        self.assertEqual(parse_lead_time("1 month").earliest_date(TODAY), date(2027, 1, 11))


class TestWorstOfSeveral(unittest.TestCase):
    def test_takes_the_longest(self):
        self.assertEqual(worst_lead_time(["2-3 days", "2-3 weeks"]).days, 21)

    def test_one_blank_line_makes_the_whole_order_unresolved(self):
        p = worst_lead_time(["2 weeks", ""])
        self.assertEqual(p.status, UNRESOLVED)

    def test_working_and_calendar_are_comparable(self):
        # 10 working days spans two weekends, so it is longer than 12 calendar days
        p = worst_lead_time(["10 working days", "12 days"])
        self.assertEqual(p.working_days, 10)

    def test_no_lead_times(self):
        self.assertEqual(worst_lead_time([]).status, UNRESOLVED)


class TestInDraft(unittest.TestCase):
    """The behaviour that matters: no date promised when the lead time is unclear."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.cfg = os.path.join(self.dir, "cfg.json")
        import json
        with open(self.cfg, "w", encoding="utf-8") as fh:
            json.dump(CFG, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def draft(self, lead, required="30/12/2026"):
        sheet = os.path.join(self.dir, "s.csv")
        with open(sheet, "w", encoding="utf-8") as fh:
            fh.write(SHEET_HEADER.format(lead=lead))
        text = (f"Company: Dummy Customer Pvt Ltd\nEmail: purchase@dummy.example\n"
                f"Delivery address: Nagpur\nRequired by: {required}\n5 pcs Widget\n")
        return build_draft(text, sheet, self.cfg, existing_customer=True, credit_verified=True)

    def test_blank_lead_time_flags_and_asks(self):
        d = self.draft("")
        types = [f["type"] for f in d["D_internal_notes"]["clarification_findings"]]
        self.assertIn("lead_time_unclear", types)
        self.assertTrue(any("Lead time is unclear" in w for w in d["D_internal_notes"]["warnings"]))

    def test_unclear_text_does_not_produce_a_date(self):
        d = self.draft("ships soon")
        self.assertTrue(any("Lead time is unclear" in w for w in d["D_internal_notes"]["warnings"]))
        # ...and we do not invent a feasible date either way
        self.assertFalse(any("earlier than the lead time allows" in w
                             for w in d["D_internal_notes"]["warnings"]))

    def test_two_weeks_against_a_14_day_target_flags(self):
        d = self.draft("2 weeks", required="20/12/2026")   # 9 days away
        self.assertTrue(any("earlier than the lead time allows" in w
                            for w in d["D_internal_notes"]["warnings"]))

    def test_two_weeks_against_a_generous_target_is_quiet(self):
        d = self.draft("2 weeks", required="30/12/2026")
        self.assertFalse(any("lead time allows" in w for w in d["D_internal_notes"]["warnings"]))

    def test_working_days_flag_correctly(self):
        d = self.draft("10 working days", required="20/12/2026")
        self.assertTrue(any("2026-12-25" in w and "lead time allows" in w
                            for w in d["D_internal_notes"]["warnings"]))

    def test_month_flag_correctly(self):
        d = self.draft("1 month", required="20/12/2026")
        self.assertTrue(any("2027-01-11" in w for w in d["D_internal_notes"]["warnings"]))


if __name__ == "__main__":
    unittest.main()
