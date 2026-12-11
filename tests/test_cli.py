import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = [sys.executable, "-m", "quote_agent.cli"]


def run(*args):
    return subprocess.run(CLI + list(args), cwd=ROOT, capture_output=True, text=True)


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
