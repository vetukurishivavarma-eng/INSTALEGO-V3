import unittest

from scripts.run_land_ocr_baseline import present


class LandOCRBaselineTest(unittest.TestCase):
    def test_exact_critical_values(self):
        self.assertTrue(present("142/2B", "Survey number: 142/2b."))
        self.assertFalse(present("142/2B", "Survey number: 142/2D"))
        self.assertFalse(present("101/1996", "2101/1996"))
        self.assertFalse(present("101/1996", "101/19960"))
        self.assertFalse(present("101/1996", "101/1996/2"))

    def test_names_and_telugu(self):
        self.assertTrue(present("Kiran Varma", "Kiran\nVarma"))
        self.assertFalse(present("Kiran Varma", "Kiran Varmaiah"))
        self.assertTrue(present("కిరణ్ వర్మ", "కిరణ్ వర్మ"))


if __name__ == "__main__":
    unittest.main()
