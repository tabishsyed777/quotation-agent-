import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = [sys.executable, "-m", "quote_agent.cli"]


def run(*args):
    return subprocess.run(CLI + list(args), cwd=ROOT, capture_output=True, text=True)


class TestCalendarCommand(unittest.TestCase):
    def test_prints_calendar_and_exits_zero(self):
        import subprocess, sys, os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run(
            [sys.executable, "-m", "quote_agent.cli", "calendar",
             "--config", os.path.join(root, "config", "business_rules.testplan.json")],
            capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Weekly offs:", r.stdout)
        self.assertIn("Holidays:", r.stdout)

    def test_dates_grid_is_weekday_aligned(self):
        import subprocess, sys, os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run(
            [sys.executable, "-m", "quote_agent.cli", "calendar",
             "--config", os.path.join(root, "config", "business_rules.testplan.json"),
             "--dates", "2026"],
            capture_output=True, text=True, cwd=root)
        self.assertEqual(r.returncode, 0, r.stderr)
        jan = next(l for l in r.stdout.splitlines() if l.strip().startswith("Jan"))
        # 1 Jan 2026 is a Thursday. body[0] is the space after the month label,
        # each day occupies 2 characters, so Thursday (column 3) starts at 1+3*2.
        body = jan.split("Jan", 1)[1]
        self.assertEqual(body[1 + 3 * 2], "W")
        # and Saturday (column 5) is a weekly off, so it shows the off marker
        self.assertEqual(body[1 + 5 * 2], "·")


class TestCLI(unittest.TestCase):
    def test_validate_template_exits_nonzero(self):
        r = run("validate", "--config", "config/business_rules.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("template", r.stdout)

    def test_validate_example_ok(self):
        r = run("validate", "--config", "config/business_rules.example.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_validate_missing_file(self):
        r = run("validate", "--config", "nope.json")
        self.assertEqual(r.returncode, 2)

    def test_quote_writes_files_and_reports_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "q.md")
            r = run("quote", "--enquiry", "samples/enquiry_04_ready.txt",
                    "--existing-customer", "--credit-verified", "--out", out)
            self.assertTrue(os.path.exists(out))
            self.assertTrue(os.path.exists(out.replace(".md", ".json")))
            self.assertIn("READY FOR REVIEW", r.stderr)
            self.assertEqual(r.returncode, 0)

    def test_non_ready_exit_code_is_nonzero(self):
        r = run("quote", "--enquiry", "samples/enquiry_01_email.txt")
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stderr, "NEEDS CLARIFICATION|ESCALATE")


if __name__ == "__main__":
    unittest.main()
