import unittest

from models.names import InvalidNameError, compose_names, tidy


class TestComposeNames(unittest.TestCase):
    def test_all_parts(self):
        n = compose_names("juan", "santos", "dela cruz", "Jr.")
        self.assertEqual(n["display"], "Juan Santos Dela Cruz Jr.")
        self.assertEqual(n["roster"], "Dela Cruz, Juan S. Jr.")

    def test_without_middle_and_suffix(self):
        n = compose_names("Ana", "", "Reyes")
        self.assertEqual(n["display"], "Ana Reyes")
        self.assertEqual(n["roster"], "Reyes, Ana")

    def test_tidy_keeps_mixed_case_and_hyphens(self):
        self.assertEqual(tidy("  mcArthur "), "mcArthur")
        self.assertEqual(tidy("SANTOS-REYES"), "Santos-Reyes")
        self.assertEqual(compose_names("Jose", "", "o'brien")["last"], "O'Brien")

    def test_enye_allowed(self):
        self.assertEqual(compose_names("Niño", "", "Peña")["display"], "Niño Peña")

    def test_required_and_invalid_parts(self):
        with self.assertRaises(InvalidNameError):
            compose_names("", "", "Cruz")
        with self.assertRaises(InvalidNameError):
            compose_names("Ana", "", "  ")
        with self.assertRaises(InvalidNameError):
            compose_names("Ana2", "", "Cruz")
        with self.assertRaises(InvalidNameError):
            compose_names("Ana", "", "Cruz", "Esq.")

    def test_length_boundary(self):
        compose_names("A" * 40, "", "Cruz")
        with self.assertRaises(InvalidNameError):
            compose_names("A" * 41, "", "Cruz")


if __name__ == "__main__":
    unittest.main()
