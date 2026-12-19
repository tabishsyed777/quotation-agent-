import csv
import json
import os
import tempfile
import unittest
from decimal import Decimal

from quote_agent import reconcile


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "data", "price_sheet.testplan.csv")
CFG = os.path.join(ROOT, "config", "business_rules.testplan.json")


class TestReconcile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        os.makedirs(os.path.join(base, "enquiries"))
        self.cases = os.path.join(base, "cases.csv")
        rows = [
            ("R-01", "500 pcs Hex Bolt M8", "3363.00", ""),
            ("R-02", "499 pcs Hex Bolt M8", "3532.92", ""),
            ("R-03", "100 pcs Hex Bolt M8", "6903.00", ""),  # wrong on purpose
        ]
        with open(self.cases, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["case_id", "customer", "enquiry_file", "manual_total",
                        "manual_quote_file", "manual_status", "notes"])
            for cid, body, manual, _ in rows:
                path = os.path.join(base, "enquiries", f"{cid}.txt")
                with open(path, "w", encoding="utf-8") as ef:
                    ef.write("Company: Dummy Customer Pvt Ltd\nEmail: purchase@dummy.example\n"
                             "Phone: +91 90000 00000\nDelivery address: Nagpur\n"
                             f"Required by: 30/12/2026\n{body}\n")
                w.writerow([cid, "Dummy Customer", f"enquiries/{cid}.txt", manual, "", "", ""])

    def tearDown(self):
        self.tmp.cleanup()

    def test_reports_each_difference_and_exits_nonzero(self):
        out = os.path.join(self.tmp.name, "report.json")
        code = reconcile.run(self.cases, SHEET, CFG, out, None)
        self.assertEqual(code, 1)
        with open(out, encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["cases"], 3)
        self.assertEqual(report["identical"], 2)
        self.assertEqual(report["differed"], 1)
        self.assertEqual(report["results"][2]["case_id"], "R-03")
        self.assertIn("total", report["results"][2]["differences"][0])

    def test_line_parser_reads_a_manual_quote(self):
        path = os.path.join(self.tmp.name, "manual.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("| SKU | Description | Qty | Rate | Amount |\n")
            fh.write("|---|---|---:|---:|---:|\n")
            fh.write("| M8-B | Hex Bolt M8 | 500 | 6.00 | 2,850.00 |\n")
        lines = reconcile.parse_manual_lines(path)
        self.assertEqual(lines, [{"sku": "M8-B", "qty": Decimal("500"), "rate": Decimal("6.00")}])

    def test_money_parsing(self):
        self.assertEqual(reconcile._money("₹1,23,456.78"), Decimal("123456.78"))
        self.assertIsNone(reconcile._money(""))



class TestDocumentedExample(unittest.TestCase):
    """The dummy example printed in reconciliation/README.md must actually work.

    A specification nobody has run is a guess. This keeps the README honest.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        os.makedirs(os.path.join(base, "enquiries"))
        os.makedirs(os.path.join(base, "manual"))
        with open(os.path.join(base, "enquiries", "R-DUMMY.txt"), "w", encoding="utf-8") as fh:
            fh.write("Company: Dummy Customer Pvt Ltd\nEmail: purchase@dummy.example\n"
                     "Phone: +91 90000 00000\nDelivery address: Plot 1, Test Industrial "
                     "Area, Nagpur 440001\nRequired by: 30/12/2026\n\n"
                     "1000 pcs Hex Bolt M8\n100 pcs Hex Nut M8\n")
        with open(os.path.join(base, "manual", "R-DUMMY.md"), "w", encoding="utf-8") as fh:
            fh.write("| SKU | Description | Qty | Unit | Rate | Amount |\n"
                     "|---|---|---:|---|---:|---:|\n"
                     "| M8-B | Hex Bolt M8 | 1000 | pcs | 6.00 | 5700.00 |\n"
                     "| M8-N | Hex Nut M8 | 100 | pcs | 1.50 | 150.00 |\n")
        self.cases = os.path.join(base, "cases.csv")
        with open(self.cases, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["case_id", "customer", "enquiry_file", "manual_total",
                        "manual_quote_file", "manual_status", "notes",
                        "sheet_file", "config_file", "quote_date"])
            w.writerow(["R-DUMMY", "Dummy Customer Pvt Ltd", "enquiries/R-DUMMY.txt",
                        "6903.00", "manual/R-DUMMY.md", "READY FOR REVIEW",
                        "Illustration only - not a real quote", "", "", "2026-12-11"])
        self.out = os.path.join(base, "report.json")
        self.base = base

    def tearDown(self):
        self.tmp.cleanup()

    def test_documented_example_reconciles_clean(self):
        code = reconcile.run(self.cases, SHEET, CFG, self.out, None)
        report = _read(self.out)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["cases"], 1)
        self.assertEqual(report["identical"], 1)
        self.assertEqual(report["results"][0]["agent_total"], "6903.00")
        self.assertEqual(report["results"][0]["quote_date"], "2026-12-11")

    def test_lines_were_actually_compared(self):
        reconcile.run(self.cases, SHEET, CFG, self.out, None)
        report = _read(self.out)
        self.assertEqual(report["results"][0]["differences"], [])
        lines = reconcile.parse_manual_lines(os.path.join(self.base, "manual", "R-DUMMY.md"))
        self.assertEqual({l["sku"] for l in lines}, {"M8-B", "M8-N"})

    def test_a_wrong_manual_rate_is_caught(self):
        with open(os.path.join(self.base, "manual", "R-DUMMY.md"), "w", encoding="utf-8") as fh:
            fh.write("| SKU | Qty | Rate |\n|---|---:|---:|\n"
                     "| M8-B | 1000 | 6.25 |\n| M8-N | 100 | 1.50 |\n")
        reconcile.run(self.cases, SHEET, CFG, self.out, None)
        report = _read(self.out)
        self.assertIn("M8-B rate", " ".join(report["results"][0]["differences"]))


class TestColumns(unittest.TestCase):
    def test_bad_quote_date_is_reported_not_ignored(self):
        with tempfile.TemporaryDirectory() as base:
            os.makedirs(os.path.join(base, "enquiries"))
            with open(os.path.join(base, "enquiries", "R-01.txt"), "w", encoding="utf-8") as fh:
                fh.write("Company: Dummy Customer Pvt Ltd\n100 pcs Hex Bolt M8\n")
            cases = os.path.join(base, "cases.csv")
            with open(cases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["case_id", "customer", "enquiry_file", "manual_total",
                            "manual_quote_file", "manual_status", "quote_date"])
                w.writerow(["R-01", "Dummy", "enquiries/R-01.txt", "566.40", "", "", "last Tuesday"])
            out = os.path.join(base, "r.json")
            code = reconcile.run(cases, SHEET, CFG, out, None)
            report = _read(out)
            self.assertEqual(code, 1)
            self.assertIn("bad quote_date", " ".join(report["results"][0]["differences"]))

    def test_per_case_sheet_override(self):
        with tempfile.TemporaryDirectory() as base:
            os.makedirs(os.path.join(base, "enquiries"))
            sheet = os.path.join(base, "old.csv")
            with open(sheet, "w", encoding="utf-8") as fh:
                fh.write("sku,name,aliases,specification,unit,unit_price,tax_rate,moq,stock,lead_time\n")
                fh.write('M8-B,Hex Bolt M8,"M8 bolt",M8 x 40,pcs,5.00,18,1,100000,3-5 days\n')
            with open(os.path.join(base, "enquiries", "R-01.txt"), "w", encoding="utf-8") as fh:
                fh.write("Company: Dummy Customer Pvt Ltd\nEmail: a@b.example\n"
                         "Phone: +91 90000 00000\nDelivery address: Nagpur\n"
                         "Required by: 30/12/2026\n100 pcs Hex Bolt M8\n")
            cases = os.path.join(base, "cases.csv")
            with open(cases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["case_id", "customer", "enquiry_file", "manual_total",
                            "sheet_file", "quote_date"])
                w.writerow(["R-01", "Dummy", "enquiries/R-01.txt", "590.00",
                            os.path.basename(sheet), "2026-12-11"])
            out = os.path.join(base, "r.json")
            reconcile.run(cases, SHEET, CFG, out, None)
            report = _read(out)
            self.assertEqual(report["results"][0]["sheet_file"], os.path.realpath(sheet))
            self.assertEqual(report["results"][0]["agent_total"], "590.00")


if __name__ == "__main__":
    unittest.main()
