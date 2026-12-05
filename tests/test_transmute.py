import unittest

from models.transmute import Base50Transmuter, TableTransmuter, Transmuter, get_transmuter


class TestTableTransmuter(unittest.TestCase):
    def setUp(self):
        self.t = TableTransmuter()

    def test_top_band(self):
        self.assertEqual(self.t.transmute(100), 1.00)
        self.assertEqual(self.t.transmute(97), 1.00)

    def test_middle_bands(self):
        self.assertEqual(self.t.transmute(96.99), 1.25)
        self.assertEqual(self.t.transmute(85), 2.00)
        self.assertEqual(self.t.transmute(80), 2.50)

    def test_passing_boundary(self):
        self.assertEqual(self.t.transmute(75), 3.00)
        self.assertEqual(self.t.transmute(74.99), 5.00)
        self.assertEqual(self.t.transmute(0), 5.00)

    def test_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            self.t.transmute(100.5)
        with self.assertRaises(ValueError):
            self.t.transmute(-1)
        with self.assertRaises(ValueError):
            self.t.transmute(None)

    def test_remarks(self):
        self.assertEqual(self.t.remarks(3.00), "PASSED")
        self.assertEqual(self.t.remarks(5.00), "FAILED")

    def test_custom_table_is_sorted(self):
        t = TableTransmuter(table=((60, 3.0), (90, 1.0)))
        self.assertEqual(t.table[0], (90, 1.0))
        self.assertEqual(t.transmute(65), 3.0)


class TestBase50Transmuter(unittest.TestCase):
    def setUp(self):
        self.t = Base50Transmuter()

    def test_overrides_transmute(self):
        # 50% raw -> 75 adjusted -> 3.00, while the table version fails it.
        self.assertEqual(self.t.transmute(50), 3.00)
        self.assertEqual(TableTransmuter().transmute(50), 5.00)

    def test_inherits_remarks(self):
        self.assertEqual(self.t.remarks(self.t.transmute(100)), "PASSED")
        self.assertEqual(self.t.transmute(100), 1.00)

    def test_below_half_fails(self):
        self.assertEqual(self.t.transmute(49), 5.00)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            self.t.transmute(101)


class TestFactory(unittest.TestCase):
    def test_polymorphic_lookup(self):
        for name in ("table", "base50"):
            transmuter = get_transmuter(name)
            self.assertIsInstance(transmuter, Transmuter)
            self.assertEqual(transmuter.name, name)

    def test_unknown_name(self):
        with self.assertRaises(ValueError):
            get_transmuter("curve")

    def test_base_class_is_abstract(self):
        with self.assertRaises(NotImplementedError):
            Transmuter().transmute(90)


if __name__ == "__main__":
    unittest.main()
