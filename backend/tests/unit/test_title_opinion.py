"""Exercise deterministic title checks with synthetic observations, no AI or database."""
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from app.services.title_opinion import build_title_opinion, extent
from tests.fixtures.land_chain import OWNER, PERIOD, SURVEY, scenarios


def evidence(scenario):
    documents, observations = [], []
    def doc(name, kind, count=3, readable=True):
        d = NS(document_id=name, filename=name, document_type=kind, page_count=count,
               status="EXTRACTED", is_readable=readable, classification_confidence=.99,
               quality_flags=[])
        documents.append(d)
        return d
    def field(d, name, value, page):
        if value:
            observations.append(NS(document_id=d.document_id, canonical_field=name, value=value,
                                   page=page, confidence=.99, snippet=value))
    kinds = {"Sale": "SALE_DEED", "Gift": "GIFT_DEED", "Mortgage": "MORTGAGE_DEED",
             "Release": "MORTGAGE_RELEASE"}
    for t in scenario.deeds:
        d = doc(t.number, kinds[t.nature], readable=t.number != scenario.unreadable)
        field(d, "survey_number", t.survey, 2)
        field(d, "property_extent", t.extent+" square yards", 2)
        field(d, "registration_number", t.number, 3)
        field(d, "registration_date", t.date, 3)
        if t.nature in {"Sale", "Gift"}:
            field(d, "seller_name", t.seller, 1)
            field(d, "buyer_name", t.buyer, 1)
            field(d, "prior_registration_number", t.prior, 1)
        elif t.nature == "Mortgage":
            field(d, "mortgagor_name", t.seller, 1)
            field(d, "mortgagee_name", t.buyer, 1)
        else:
            field(d, "mortgagor_name", t.buyer, 1)
            field(d, "mortgagee_name", t.seller, 1)
            field(d, "released_mortgage_number", t.prior, 1)
    ec = doc("EC", "ENCUMBRANCE_CERTIFICATE", count=3)
    field(ec, "survey_number", SURVEY, 1)
    rows = [dict(t.ledger_row(), page=i//3+1, serial=str(i+1)) for i,t in enumerate(scenario.ledger)]
    ledgers = [NS(document_id=ec.document_id, document_name=ec.filename,
                  period_from=PERIOD[0], period_to=PERIOD[1], transactions=rows)]
    return documents, observations, ledgers


def draft(scenario):
    return build_title_opinion(*evidence(scenario), claimant=OWNER, as_of=date(2026, 12, 23))


class TitleOpinionTest(unittest.TestCase):
    def setUp(self):
        self.cases = {s.key: s for s in scenarios()}

    def test_consistent_requires_review_not_clear_title(self):
        report = draft(self.cases["consistent"])
        self.assertEqual(report["status"], "ADVOCATE_REVIEW_REQUIRED")
        self.assertEqual(report["assessment"], "NO_INTERNAL_CONFLICT_OBSERVED", report["findings"])
        self.assertEqual(len(report["instrument_timeline"]), 6)
        self.assertIn("DRAFT TITLE", report["draft_text"])

    def test_all_synthetic_scenarios(self):
        for key, case in self.cases.items():
            with self.subTest(key=key):
                report = draft(case)
                actual = {x["code"] for x in report["findings"]}
                expected = set(case.expected) - {"UNREADABLE_DOCUMENT"}
                if key == "unreadable_link":
                    expected.add("DOCUMENT_REVIEW")
                self.assertTrue(expected <= actual, (expected, actual))
                if key == "missing_gift":
                    self.assertNotIn("OWNERSHIP_CHAIN_BREAK", actual)
                if key == "missing_release":
                    self.assertNotIn("PROPERTY_ENCUMBERED", actual)
                for finding in report["findings"]:
                    if finding["code"] in {"PROPERTY_IDENTITY_MISMATCH", "EXTENT_MISMATCH"}:
                        self.assertTrue(all(r["page"] for r in finding["evidence"]))

    def test_low_confidence_and_missing_ec_page_not_clean(self):
        docs, observations, ledgers = evidence(self.cases["consistent"])
        observations[0].confidence = .1
        ledgers[0].transactions[0]["page"] = 0
        report = build_title_opinion(docs, observations, ledgers, OWNER, date(2026,12,23))
        codes = {i["code"] for i in report["findings"]}
        self.assertTrue({"MISSING_EVIDENCE", "EC_CITATION_MISSING"} <= codes)

    def test_missing_ledger(self):
        docs, observations, _ = evidence(self.cases["consistent"])
        report = build_title_opinion(docs, observations, [], OWNER, date(2026,12,23))
        self.assertIn("EC_UNAVAILABLE", {i["code"] for i in report["findings"]})

    def test_extent_units(self):
        self.assertEqual(extent("240 square yards"), extent("2160 square feet"))
        self.assertNotEqual(extent("240 sq yd"), extent("204 sq yd"))
        self.assertIsNone(extent("240"))
        self.assertIsNone(extent("0 square yards"))

    def test_conflicting_duplicate_extraction(self):
        docs, observations, ledgers = evidence(self.cases["consistent"])
        first = observations[0]
        observations.append(NS(**{**vars(first), "value": "142/2D"}))
        report = build_title_opinion(docs, observations, ledgers, OWNER, date(2026,12,23))
        self.assertIn("CONFLICTING_EXTRACTION", {i["code"] for i in report["findings"]})


if __name__ == "__main__":
    unittest.main()
