import os
import tempfile
import unittest
from datetime import date

from quote_agent.draft import build_draft
from quote_agent.leadtime import (
    RESOLVED,
    UNRESOLVED,
    CalendarError,
    WorkCalendar,
    add_working_days,
    calendar_from_config,
    describe_calendar,
    parse_holiday,
    parse_holidays,
    parse_lead_time,
    parse_working_weekdays,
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


class TestWorkingCalendar(unittest.TestCase):
    """Weekly offs and holidays come from config, not from the code."""

    def test_default_is_monday_to_friday(self):
        self.assertEqual(parse_working_weekdays(None), {0, 1, 2, 3, 4})

    def test_six_day_week(self):
        cal = WorkCalendar(weekdays=parse_working_weekdays("Mon-Sat"))
        self.assertEqual(cal.weekdays, {0, 1, 2, 3, 4, 5})
        # Fri 11 Dec + 6 working days = Fri 18 Dec (only Sunday off)
        self.assertEqual(cal.add_working_days(date(2026, 12, 11), 6), date(2026, 12, 18))

    def test_names_abbreviations_and_numbers(self):
        for form in (["Monday", "Tuesday"], ["Mon", "Tue"], [0, 1], "Monday-Tuesday"):
            with self.subTest(form=form):
                self.assertEqual(parse_working_weekdays(form), {0, 1})

    def test_wrapped_range(self):
        self.assertEqual(parse_working_weekdays("Sat-Mon"), {5, 6, 0})

    def test_weekend_only_working_week(self):
        self.assertEqual(parse_working_weekdays(["Saturday", "Sunday"]), {5, 6})

    def test_all_seven_days_is_allowed_if_stated(self):
        self.assertEqual(len(parse_working_weekdays([0, 1, 2, 3, 4, 5, 6])), 7)

    def test_empty_list_is_refused_not_defaulted(self):
        with self.assertRaises(CalendarError):
            parse_working_weekdays([])

    def test_bad_weekday_is_refused(self):
        with self.assertRaises(CalendarError) as ctx:
            parse_working_weekdays(["Funday"])
        self.assertIn("unrecognised weekday", str(ctx.exception))

    def test_holiday_iso(self):
        self.assertEqual(parse_holidays(["2026-12-25"]), {date(2026, 12, 25)})

    def test_holiday_day_month_expands_to_both_years(self):
        self.assertEqual(parse_holiday("26 January"), [date(2026, 1, 26), date(2027, 1, 26)])

    def test_holiday_other_formats(self):
        self.assertEqual(parse_holidays(["25-12-2026"]), {date(2026, 12, 25)})
        self.assertEqual(parse_holidays(["25/12/2026"]), {date(2026, 12, 25)})

    def test_unreadable_holiday_is_refused(self):
        with self.assertRaises(CalendarError):
            parse_holidays(["Diwali"])

    def test_holiday_shifts_the_date(self):
        cal = WorkCalendar(holidays=parse_holidays(["2026-12-14"]))
        # Fri 11 Dec + 1 working day is normally Mon 14 Dec, but that is a holiday
        self.assertEqual(cal.add_working_days(date(2026, 12, 11), 1), date(2026, 12, 15))

    def test_working_lead_time_uses_the_configured_week(self):
        p = parse_lead_time("10 working days")
        self.assertEqual(p.earliest_date(TODAY, WorkCalendar()), date(2026, 12, 25))
        six_day = WorkCalendar(weekdays=parse_working_weekdays("Mon-Sat"))
        self.assertEqual(p.earliest_date(TODAY, six_day), date(2026, 12, 23))

    def test_calendar_from_config_section(self):
        cal = calendar_from_config({"calendar": {"working_weekdays": ["Mon-Sat"],
                                                 "holidays": ["2026-12-14"]}})
        self.assertEqual(cal.weekdays, {0, 1, 2, 3, 4, 5})
        self.assertIn(date(2026, 12, 14), cal.holidays)

    def test_missing_section_uses_defaults(self):
        self.assertEqual(calendar_from_config({}).weekdays, {0, 1, 2, 3, 4})

    def test_calendar_day_lead_time_ignores_the_calendar(self):
        p = parse_lead_time("2 weeks")
        holiday = WorkCalendar(holidays=parse_holidays(["2026-12-25"]))
        self.assertEqual(p.earliest_date(TODAY, holiday), date(2026, 12, 25))


class TestDescribe(unittest.TestCase):
    """What `calendar --config` prints must be a true description of the calendar."""

    def test_default_says_weekends_off_and_no_holidays(self):
        lines = "\n".join(describe_calendar(WorkCalendar()))
        self.assertIn("Weekly offs:  Saturday, Sunday", lines)
        self.assertIn("Holidays:     none configured", lines)

    def test_six_day_week_lists_only_sunday_off(self):
        cal = WorkCalendar(weekdays=parse_working_weekdays("Mon-Sat"))
        lines = "\n".join(describe_calendar(cal))
        self.assertIn("Weekly offs:  Sunday", lines)
        self.assertNotIn("Saturday", lines.split("Holidays")[0].split("Weekly offs")[1])

    def test_holidays_grouped_by_year_with_full_dates(self):
        cal = WorkCalendar(holidays=parse_holidays(["2026-12-25", "2027-01-26"]))
        lines = "\n".join(describe_calendar(cal))
        self.assertIn("2026: 25 Dec (Friday)", lines)
        self.assertIn("2027: 26 Jan (Tuesday)", lines)

    def test_missing_year_is_reported_as_a_gap(self):
        cal = WorkCalendar(holidays=parse_holidays(["2026-12-25"]))
        lines = "\n".join(describe_calendar(cal, years=(2026, 2027)))
        self.assertIn("no holiday dates configured for 2027", lines)

    def test_no_gap_when_both_years_covered(self):
        cal = WorkCalendar(holidays=parse_holidays(["2026-12-25", "2027-01-26"]))
        lines = "\n".join(describe_calendar(cal, years=(2026, 2027)))
        self.assertNotIn("Coverage gap", lines)

    def test_every_day_working(self):
        cal = WorkCalendar(weekdays=parse_working_weekdays([0, 1, 2, 3, 4, 5, 6]))
        self.assertIn("every day is a working day", "\n".join(describe_calendar(cal)))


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
        return build_draft(text, sheet, self.cfg, today=date(2026, 12, 11),
                           existing_customer=True, credit_verified=True)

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

    def draft_with_calendar(self, lead, calendar):
        import json
        cfg = dict(CFG, calendar=calendar)
        with open(self.cfg, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)
        return self.draft(lead, required="20/12/2026")

    def test_config_holiday_is_used_by_the_draft(self):
        # 10 working days from Fri 11 Dec lands on 25 Dec; if 25 Dec is a
        # holiday it moves to the 28th.
        d = self.draft_with_calendar(
            "10 working days",
            {"working_weekdays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
             "holidays": ["2026-12-25"]})
        self.assertTrue(any("2026-12-28" in w for w in d["D_internal_notes"]["warnings"]))

    def test_config_six_day_week_is_used_by_the_draft(self):
        d = self.draft_with_calendar(
            "10 working days", {"working_weekdays": ["Mon-Sat"], "holidays": []})
        self.assertTrue(any("2026-12-23" in w for w in d["D_internal_notes"]["warnings"]))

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
