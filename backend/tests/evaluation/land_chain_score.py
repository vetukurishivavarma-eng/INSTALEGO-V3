"""Score observations independently of the fixture renderer; never send truth to an LLM."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import re
import unicodedata


def normal(value, field):
    value = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    if field in {"date", "registration_date", "period_from", "period_to"}:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                pass
    if field == "property_value":
        amount = re.fullmatch(r"(?:rs\.?|inr|₹)?\s*([0-9,]+)(?:\.00)?\s*(?:/-)?", value)
        if amount:
            return amount.group(1).replace(",", "")
    if field == "extent":
        match = re.fullmatch(r"(\d+)\s*(?:square yards?|sq\.?\s*(?:yds?\.?|yards?))", value)
        if match:
            return match.group(1) + " square yards"
    if field in {"document_number", "registration_number", "survey_number"}:
        return re.sub(r"\s+", "", value)
    return " ".join(value.split())


def score(truth, observations, findings, scenario):
    counts = Counter()
    details = []
    for name, expected in truth.items():
        actual = observations.get(name, {})
        flagged = actual.get("flagged", False)
        if expected.get("unreadable"):
            counts["unreadable_total"] += 1
            counts["unreadable_flagged"] += int(flagged)
            if not flagged:
                details.append(f"{name}: unreadable copy was not flagged")
            counts["silent_wrong"] += int(bool(actual.get("fields")) and not flagged)
            continue
        required_type = {"Sale": "SALE_DEED", "EC": "ENCUMBRANCE_CERTIFICATE"}.get(expected["kind"])
        if required_type:
            counts["type_total"] += 1
            counts["type_correct"] += int(actual.get("type") == required_type)
        for field, (value, page) in expected["fields"].items():
            rows = actual.get("fields", {}).get(field, [])
            counts["field_total"] += 1
            values = {normal(row.get("value"), field) for row in rows} - {"", "not_found", "uncertain"}
            if not values:
                counts["missing"] += 1
                details.append(f"{name}: missing {field}")
            elif values == {normal(value, field)}:
                counts["correct"] += 1
                counts["page_total"] += 1
                counts["page_correct"] += int(all(row.get("page") == page for row in rows))
            else:
                counts["wrong"] += 1
                counts["silent_wrong"] += int(not flagged)
                details.append(f"{name}: wrong or conflicting {field}: {sorted(values)}")
        if "rows" in expected:
            ledger = actual.get("ledger") or {}
            observed = ledger.get("transactions") or []
            # Multiset comparison: repeated rows cannot hide missing ones.
            columns = ("document_number", "date", "nature", "executant", "claimant", "extent")
            def key(row):
                return tuple(normal(row.get(col), col) for col in columns)
            want, got = Counter(map(key, expected["rows"])), Counter(map(key, observed))
            counts["ec_expected"] += sum(want.values())
            counts["ec_correct"] += sum((want & got).values())
            counts["ec_missing"] += sum((want - got).values())
            counts["ec_unexpected"] += sum((got - want).values())
            counts["silent_wrong"] += sum((got - want).values()) if not flagged else 0
            for col, val in zip(("period_from", "period_to"), expected["period"]):
                counts["field_total"] += 1
                observed_value = normal(ledger.get(col), col)
                if not observed_value:
                    counts["missing"] += 1
                elif observed_value == normal(val, col):
                    counts["correct"] += 1
                else:
                    counts["wrong"] += 1
                    counts["silent_wrong"] += int(not flagged)

    land_types = {"OWNERSHIP_CHAIN_BREAK", "PROPERTY_IDENTITY_MISMATCH",
                  "DEED_NOT_IN_ENCUMBRANCE_RECORD", "PROPERTY_ENCUMBERED",
                  "PROPERTY_NOT_IN_APPLICANT_NAME", "CHAIN_DATES_AMBIGUOUS",
                  "ENCUMBRANCE_PERIOD_SHORT", "PROPERTY_TAX_STALE", "UNREADABLE_DOCUMENT"}
    # Findings outside land scope (e.g. bank_a income proof) do not determine
    # legal benchmark success. Preserve complete raw analysis separately.
    actual_types = {f.get("type") for f in findings} & land_types
    expected_types = set(scenario.v3_types)
    missed = sorted(expected_types - actual_types)
    unexpected = sorted(actual_types - expected_types)
    # No unsupported check can pass just because no finding was produced.
    passed = (not missed and not unexpected and not scenario.unsupported
              and counts["field_total"] == counts["correct"]
              and counts["type_total"] == counts["type_correct"]
              and counts["ec_expected"] == counts["ec_correct"]
              and counts["ec_unexpected"] == 0 and counts["silent_wrong"] == 0
              and counts["unreadable_total"] == counts["unreadable_flagged"]
              and counts["page_total"] == counts["page_correct"])
    return {"passed": passed, "counts": dict(counts), "missed_findings": missed,
            "unexpected_findings": unexpected, "unsupported_checks": list(scenario.unsupported),
            "details": details}
