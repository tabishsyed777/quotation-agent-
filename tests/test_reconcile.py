import csv
import json
import os
import tempfile
import unittest
from decimal import Decimal

from quote_agent import reconcile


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


if __name__ == "__main__":
    unittest.main()
