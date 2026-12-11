import unittest

from quote_agent.units import compare_units, parse_unit


class TestParse(unittest.TestCase):
    def test_piece(self):
        u = parse_unit("pcs")
        self.assertEqual(u.family, "piece")

    def test_pack_of(self):
        u = parse_unit("box of 25")
        self.assertEqual(u.family, "box")
        self.assertEqual(u.pack_size, 25)

    def test_thousand_pcs(self):
        u = parse_unit("1000 pcs")
        self.assertEqual(u.family, "piece")
        self.assertEqual(u.pack_size, 1000)

    def test_size_attribute_is_not_a_pack_size(self):
        u = parse_unit("pair - size 9")
        self.assertEqual(u.family, "pair")
        self.assertIsNone(u.pack_size)

    def test_dozen_pack_keeps_multiplier(self):
        u = parse_unit("12 pcs pack")
        self.assertEqual(u.pack_size, 12)
        self.assertEqual(u.container, "pack")


class TestCompare(unittest.TestCase):
    def test_same(self):
        self.assertEqual(compare_units("pieces", "piece")[0], "same")

    def test_different_family(self):
        verdict, note = compare_units("kg", "piece")
        self.assertEqual(verdict, "different")
        self.assertIn("kg", note.lower())
        self.assertIn("piece", note.lower())

    def test_box_vs_box_is_same(self):
        self.assertEqual(compare_units("boxes", "box")[0], "same")

    def test_single_piece_vs_box_of_25_is_different_family(self):
        # A box is a different selling basis from a piece — we refuse to guess
        # the pack size, so it is reported as a hard mismatch.
        self.assertEqual(compare_units("pieces", "box of 25")[0], "different")

    def test_box_of_10_vs_box_of_25_is_pack_basis(self):
        self.assertEqual(compare_units("box of 10", "box of 25")[0], "pack_basis")

    def test_pieces_vs_thousand_pcs(self):
        self.assertEqual(compare_units("pieces", "1000 pcs")[0], "pack_basis")
        self.assertEqual(compare_units("1000 pcs", "1000 pcs")[0], "same")

    def test_pack_basis_thousand(self):
        self.assertEqual(compare_units("pcs", "1000 pcs")[0], "pack_basis")

    def test_unknown(self):
        self.assertEqual(compare_units("", "piece")[0], "unknown")


if __name__ == "__main__":
    unittest.main()
