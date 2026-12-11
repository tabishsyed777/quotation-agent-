import unittest

from quote_agent.enquiry import _norm_date, extract_enquiry, validate_extraction


class TestExtraction(unittest.TestCase):
    def setUp(self):
        self.text = (
            "From: Rahul Deshmukh\n"
            "Email: rahul@example.in\n"
            "Phone: +91 98220 41132\n\n"
            "We need a quotation:\n"
            "1. Hex Bolt M10x40 Zinc - 8 boxes\n"
            "2. Cutting Wheel 4 inch - 10 boxes\n"
            "Delivery to: Plot 22, Bhosari MIDC, Pune\n"
            "Required by: 20/12/2026\n"
        )

    def test_contact(self):
        e = extract_enquiry(self.text)
        self.assertEqual(e.contact_email, "rahul@example.in")
        self.assertIn("9822041132", (e.contact_phone or "").replace(" ", ""))

    def test_items(self):
        e = extract_enquiry(self.text)
        self.assertEqual(len(e.items), 2)
        self.assertEqual(e.items[0].quantity, 8)
        self.assertEqual(e.items[0].unit.lower(), "boxes")
        self.assertIn("Hex Bolt", e.items[0].description)

    def test_location_and_date(self):
        e = extract_enquiry(self.text)
        self.assertIn("Bhosari", e.delivery_location)
        self.assertEqual(e.required_date, "2026-12-20")

    def test_missing_fields_are_null_not_guessed(self):
        e = extract_enquiry("Need 5 boxes of goggles.")
        self.assertIn("delivery_location", e.missing_fields)
        self.assertIn("required_date", e.missing_fields)
        self.assertIsNone(e.customer_name)


class TestDates(unittest.TestCase):
    def test_iso(self):
        self.assertEqual(_norm_date("2026-12-20"), "2026-12-20")

    def test_dmy(self):
        self.assertEqual(_norm_date("20/12/2026"), "2026-12-20")

    def test_ambiguous_rejected(self):
        self.assertIsNone(_norm_date("05/06/2026"))

    def test_textual(self):
        self.assertEqual(_norm_date("20 Dec 2026"), "2026-12-20")


class TestValidation(unittest.TestCase):
    def test_invented_quantity_flagged(self):
        data = {
            "raw_text": "need 5 boxes of goggles",
            "items": [{"description": "goggles", "quantity": 50, "unit": "boxes"}],
        }
        _, problems = validate_extraction(data)
        self.assertTrue(any("quantity" in p for p in problems))

    def test_grounded_values_pass(self):
        data = {
            "raw_text": "need 5 boxes of goggles",
            "items": [{"description": "goggles", "quantity": 5, "unit": "boxes"}],
        }
        _, problems = validate_extraction(data)
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
