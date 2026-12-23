"""No model/network required: regression checks for the benchmark itself."""
import tempfile
import unittest
from pathlib import Path

import fitz

from tests.fixtures.land_chain import HISTORY, build, scenarios
from tests.evaluation.land_chain_score import score


class LandChainTest(unittest.TestCase):
    def setUp(self):
        self.cases = {s.key: s for s in scenarios()}

    def test_scenarios_distinguish_missing_evidence_from_registry_gap(self):
        gift = self.cases["missing_gift"]
        self.assertNotIn("Gift", {t.nature for t in gift.deeds})
        self.assertIn("Gift", {t.nature for t in gift.ledger})
        self.assertEqual(gift.unsupported, ("MISSING_LINK_DOCUMENT",))
        release = self.cases["missing_release"]
        self.assertIn("Release", {t.nature for t in release.ledger})
        self.assertNotIn("Release", {t.nature for t in release.deeds})
        self.assertEqual(len(self.cases["consistent"].deeds), 6)
        self.assertEqual(len(self.cases), 11)

    def test_real_scan_files_and_page_truth(self):
        with tempfile.TemporaryDirectory() as directory:
            truth = build(self.cases["consistent"], Path(directory))
            self.assertEqual(len(truth), 7)
            self.assertEqual(len(truth["IMG_4499.pdf"]["rows"]), 6)
            for name in truth:
                with fitz.open(Path(directory)/name) as pdf:
                    self.assertEqual(len(pdf), 2 if name == "IMG_4499.pdf" else 3)
                    self.assertTrue(all(not page.get_text().strip() for page in pdf))
            self.assertEqual(truth["IMG_4406.pdf"]["fields"]["survey_number"], ("142/2B", 2))

    def test_duplicate_conflicting_field_and_ec_rows_fail(self):
        case = self.cases["consistent"]
        row = HISTORY[0].ledger_row()
        truth = {"scan": {"kind": "EC", "fields": {"survey_number": ("142/2B", 1)},
                          "rows": [row], "period": ("1996-01-01", "2026-12-23")}}
        actual = {"scan": {"type": "ENCUMBRANCE_CERTIFICATE", "fields": {
            "survey_number": [{"value": "142/2B", "page": 1}, {"value": "142/2D", "page": 1}]},
            "ledger": {"transactions": [row, row], "period_from": "1996-01-01", "period_to": "2026-12-23"}}}
        result = score(truth, actual, [], case)
        self.assertFalse(result["passed"])
        self.assertEqual(result["counts"]["wrong"], 1)
        self.assertEqual(result["counts"]["ec_unexpected"], 1)
        self.assertEqual(result["counts"]["silent_wrong"], 2)

    def test_perfect_observation_passes_and_unsupported_cannot(self):
        case = self.cases["consistent"]
        row = HISTORY[0].ledger_row()
        truth = {"scan": {"kind": "EC", "fields": {"survey_number": ("142/2B", 1)},
                          "rows": [row], "period": ("1996-01-01", "2026-12-23")}}
        actual = {"scan": {"type": "ENCUMBRANCE_CERTIFICATE", "fields": {
            "survey_number": [{"value": "142/2B", "page": 1}]},
            "ledger": {"transactions": [row], "period_from": "01/01/1996", "period_to": "23/12/2026"}}}
        self.assertTrue(score(truth, actual, [], case)["passed"])
        self.assertFalse(score(truth, actual, [], self.cases["missing_gift"])["passed"])
        actual["scan"]["ledger"]["transactions"] = []
        self.assertFalse(score(truth, actual, [], case)["passed"])

    def test_unreadable_needs_flag(self):
        case = self.cases["unreadable_link"]
        truth = {"scan": {"kind": "Gift", "fields": {}, "unreadable": True}}
        finding = [{"type": "UNREADABLE_DOCUMENT"}]
        self.assertFalse(score(truth, {}, finding, case)["passed"])
        self.assertTrue(score(truth, {"scan": {"flagged": True}}, finding, case)["passed"])


if __name__ == "__main__":
    unittest.main()
