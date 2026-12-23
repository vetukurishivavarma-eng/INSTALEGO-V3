"""Deterministic title-document review. No model calls or legal conclusions.

Uses already extracted evidence, never fixture ground truth. It deliberately
requires review even if the supplied evidence is internally consistent.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import re
import unicodedata

VERSION = "title-opinion-v1"
KINDS = {"SALE_DEED": "sale", "GIFT_DEED": "gift",
         "MORTGAGE_DEED": "mortgage", "MORTGAGE_RELEASE": "release"}
EC = "ENCUMBRANCE_CERTIFICATE"
MOVES = {"sale", "gift"}
LIMITATIONS = [
    "Draft for advocate review; not a certificate of clear or marketable title.",
    "No independent registry search, authenticity, litigation, possession, succession, land-use or statutory restriction check was performed.",
    "Registration numbers are compared only within the supplied parcel/case; independently verify the registrar office and certified copies.",
    "Only sale, gift, mortgage and mortgage discharge are interpreted. Other transfer types and partial interests require review.",
]


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def identifier(value):
    return re.sub(r"\s+", "", norm(value))


def day(value):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(value), fmt).date()
        except (ValueError, TypeError):
            pass
    return None


def extent(value):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(square yards?|sq\.?\s*(?:yds?\.?|yards?)|square feet|sq\.?\s*ft\.?)", norm(value).replace(",", ""))
    if not match:
        return None
    amount, unit = match.groups()
    result = Decimal(amount)
    if result <= 0:
        return None
    return result if ("yard" in unit or "yd" in unit) else result / 9


def nature(value):
    val = norm(value)
    # Only recognized, unambiguous categories; no generic 'deed' fallback.
    if val in {"sale", "sale deed", "conveyance", "registered sale deed"}:
        return "sale"
    if val in {"gift", "gift deed", "registered gift deed"}:
        return "gift"
    if val in {"mortgage", "mortgage deed", "registered mortgage deed"}:
        return "mortgage"
    if val in {"release", "release of mortgage", "mortgage release", "mortgage discharge", "discharge of mortgage"}:
        return "release"
    return None


def build_title_opinion(documents, observations, ledgers, claimant="", as_of=None):
    """Build a JSON-safe review draft from the RuleContext view objects."""
    as_of = as_of or date.today()
    docs = {d.document_id: d for d in documents}
    grouped = defaultdict(list)
    for item in observations:
        grouped[(item.document_id, item.canonical_field)].append(item)
    issues = []
    dedup = set()
    timeline = []
    inventory = []
    surveys = []
    extents = []
    deeds = defaultdict(list)
    ec_rows = defaultdict(list)
    ec_periods = []

    def cite(doc, field="", value="", page=0, snippet="", serial=""):
        return {"document_id": doc.document_id, "document_name": doc.filename,
                "page": page or None, "field": field, "value": value,
                "snippet": snippet, "ec_row": serial or None}

    def issue(code, message, refs=(), severity="REVIEW"):
        evidence = list(refs)
        key = (code, message, tuple((r["document_id"], r["field"], r["value"]) for r in evidence))
        if key not in dedup:
            dedup.add(key)
            issues.append({"code": code, "severity": severity, "message": message, "evidence": evidence})

    def field(doc, name, required=True):
        rows = grouped[(doc.document_id, name)]
        good = [r for r in rows if norm(r.value) not in {"", "not_found", "uncertain"}
                and r.confidence >= .70 and 1 <= r.page <= doc.page_count]
        refs = [cite(doc, name, r.value, r.page, r.snippet) for r in rows]
        if len({norm(r.value) for r in rows if norm(r.value) not in {"", "not_found", "uncertain"}}) > 1:
            issue("CONFLICTING_EXTRACTION", f"{doc.filename}: conflicting {name} values.", refs)
            return "", None
        if not good:
            if required:
                issue("MISSING_EVIDENCE", f"{doc.filename}: {name} not reliably read.", refs or [cite(doc, name)])
            return "", None
        r = good[0]
        return r.value, cite(doc, name, r.value, r.page, r.snippet)

    for doc in documents:
        kind = KINDS.get(doc.document_type)
        inventory.append({"document_id": doc.document_id, "name": doc.filename,
                          "type": doc.document_type, "status": doc.status, "readable": doc.is_readable})
        if (doc.status != "EXTRACTED" or not doc.is_readable or doc.classification_confidence < .70
                or doc.quality_flags):
            issue("DOCUMENT_REVIEW", f"{doc.filename}: processing, classification or scan quality needs review.", [cite(doc)])
            continue
        if not kind and doc.document_type != EC:
            if doc.document_type in {"UNKNOWN", "OTHER", "PROPERTY_DOCUMENT", "LEGAL_DOCUMENT"}:
                issue("UNSUPPORTED_DOCUMENT", f"{doc.filename}: instrument type is not established or supported.", [cite(doc)])
            continue
        if doc.page_count > (4 if doc.document_type == EC else 3):
            issue("PAGE_COVERAGE_REVIEW", f"{doc.filename}: exceeds the vision page cap; verify all pages were read.", [cite(doc)])
        survey, survey_ref = field(doc, "survey_number")
        if survey_ref:
            surveys.append((identifier(survey), survey_ref))
        if doc.document_type == EC:
            continue
        area, area_ref = field(doc, "property_extent")
        if area_ref:
            parsed = extent(area)
            if parsed is None:
                issue("EXTENT_UNCOMPARABLE", f"{doc.filename}: extent unit or value requires review.", [area_ref])
            else:
                extents.append((parsed, area_ref))
        number, number_ref = field(doc, "registration_number")
        registered, date_ref = field(doc, "registration_date")
        when = day(registered)
        if registered and (not when or when > as_of):
            issue("REGISTRATION_DATE_REVIEW", f"{doc.filename}: registration date invalid or future.", [date_ref])
            when = None
        if kind in MOVES:
            sender, sender_ref = field(doc, "seller_name")
            receiver, receiver_ref = field(doc, "buyer_name")
        else:
            sender, sender_ref = field(doc, "mortgagor_name")
            receiver, receiver_ref = field(doc, "mortgagee_name")
            if kind == "release":
                sender, receiver, sender_ref, receiver_ref = receiver, sender, receiver_ref, sender_ref
        if kind == "release":
            prior, prior_ref = field(doc, "released_mortgage_number")
        else:
            prior, prior_ref = field(doc, "prior_registration_number", required=False)
        evidence = [r for r in (number_ref, date_ref, sender_ref, receiver_ref, survey_ref, area_ref, prior_ref) if r]
        entry = {"kind": kind, "number": number, "date": when.isoformat() if when else "",
                 "from": sender, "to": receiver, "prior": prior, "evidence": evidence}
        timeline.append(entry)
        if number:
            deeds[identifier(number)].append(entry)

    if not deeds:
        issue("NO_INSTRUMENTS", "No sufficiently identified title instruments were supplied.")
    for key, entries in deeds.items():
        if len(entries) > 1:
            issue("DUPLICATE_INSTRUMENT", f"Multiple documents claim instrument {key}; compare certified copies.",
                  [r for e in entries for r in e["evidence"]])

    eligible_ec = {d.document_id for d in documents if d.document_type == EC and d.status == "EXTRACTED"
                   and d.is_readable and d.classification_confidence >= .70 and not d.quality_flags}
    for ledger in ledgers:
        if ledger.document_id not in eligible_ec:
            continue
        doc = docs[ledger.document_id]
        start, end = day(ledger.period_from), day(ledger.period_to)
        if not start or not end or start > end or end > as_of:
            issue("EC_PERIOD_REVIEW", f"{doc.filename}: EC coverage dates invalid or unavailable.", [cite(doc)])
            continue
        ec_periods.append((start, end, doc))
        if end < as_of:
            issue("EC_CURRENTNESS", f"{doc.filename}: registry search ends {end.isoformat()}; verify through transaction date.", [cite(doc)])
        if not ledger.transactions:
            issue("EC_ROWS_UNAVAILABLE", f"{doc.filename}: no transaction rows read; verify the certificate itself.", [cite(doc)])
        for row in ledger.transactions:
            no = str(row.get("document_number") or "")
            when = day(row.get("date"))
            kind = nature(row.get("nature"))
            page = row.get("page")
            page = page if isinstance(page, int) and 1 <= page <= doc.page_count else 0
            ref = cite(doc, "ec_transaction", no, page, str(row.get("nature") or ""), str(row.get("serial") or ""))
            if not no or not when or not start <= when <= end or not kind:
                issue("EC_ROW_REVIEW", f"{doc.filename}: unrecognised or incomplete EC transaction.", [ref])
                continue
            if not page:
                issue("EC_CITATION_MISSING", f"{doc.filename}: EC row {no} lacks a page citation.", [ref])
            if not row.get("executant") or not row.get("claimant"):
                issue("EC_ROW_REVIEW", f"{doc.filename}: parties missing from EC row {no}.", [ref])
            area = extent(row.get("extent"))
            if area is None:
                issue("EXTENT_UNCOMPARABLE", f"{doc.filename}: extent for EC row {no} requires review.", [ref])
            else:
                extents.append((area, ref))
            ec_rows[identifier(no)].append({"kind": kind, "number": no, "date": when.isoformat(),
                                             "from": row.get("executant") or "", "to": row.get("claimant") or "",
                                             "prior": row.get("related_document_number") or "", "evidence": [ref]})
    if not ec_periods:
        issue("EC_UNAVAILABLE", "No readable EC with a valid search period; registry cross-check unavailable.")
    if not ec_rows:
        issue("EC_TRANSACTIONS_UNAVAILABLE", "No usable EC transactions exist to cross-check the supplied instruments.")
    for values, code in ((surveys, "PROPERTY_IDENTITY_MISMATCH"), (extents, "EXTENT_MISMATCH")):
        if len({v for v, _ in values}) > 1:
            issue(code, "Supplied parcel identifiers or extents disagree; verify the precise schedule.",
                  [r for _, r in values], "HIGH")

    matched = {}
    for key, rows in ec_rows.items():
        # Across certificates duplicate registry entries can be legitimate, but the
        # substantive data must agree. Preserve citations without choosing a winner.
        signatures = {(r["kind"], r["date"], norm(r["from"]), norm(r["to"]), identifier(r["prior"])) for r in rows}
        if len(signatures) > 1:
            issue("EC_ROW_CONFLICT", f"Conflicting EC entries for {key}.", [r for e in rows for r in e["evidence"]])
            continue
        row = rows[0]
        if key not in deeds:
            code = "MISSING_RELEASE_DOCUMENT" if row["kind"] == "release" else "MISSING_LINK_DOCUMENT"
            issue(code, f"EC records {row['kind']} {row['number']}, but the instrument is not supplied or identified.",
                  row["evidence"])
            continue
        if len(deeds[key]) != 1:
            continue
        deed = deeds[key][0]
        if (row["kind"], row["date"], norm(row["from"]), norm(row["to"])) != (
                deed["kind"], deed["date"], norm(deed["from"]), norm(deed["to"])):
            issue("DEED_NOT_IN_ENCUMBRANCE_RECORD", f"Instrument {key} conflicts with the corresponding registry entry.",
                  deed["evidence"] + row["evidence"], "HIGH")
        else:
            matched[key] = row

    for key, entries in deeds.items():
        for e in entries:
            if e["date"] and key not in ec_rows:
                d = day(e["date"])
                if any(start <= d <= end for start, end, _ in ec_periods):
                    issue("DEED_NOT_IN_ENCUMBRANCE_RECORD", f"Instrument {key} not found in supplied EC coverage.",
                          e["evidence"], "HIGH")
                else:
                    issue("EC_COVERAGE_GAP", f"Instrument {key} lies outside readable EC coverage.", e["evidence"])
            if e["kind"] in MOVES and e["prior"] and identifier(e["prior"]) not in deeds:
                issue("MISSING_LINK_DOCUMENT", f"Referenced prior instrument {e['prior']} not identified among supplied documents.",
                      e["evidence"])

    # EC establishes recorded chronology; deed copies independently corroborate it.
    registry_transfers = [rs[0] for rs in ec_rows.values() if rs[0]["kind"] in MOVES]
    deed_transfers = [e for e in timeline if e["kind"] in MOVES and e["date"]]
    for source, chain in (("EC", registry_transfers), ("deeds", deed_transfers)):
        chain.sort(key=lambda e: (e["date"], e["number"]))
        for previous, current in zip(chain, chain[1:]):
            if previous["date"] == current["date"]:
                issue("CHAIN_ORDER_UNCERTAIN", f"{source}: same-date transfers need verified order.", previous["evidence"] + current["evidence"])
            elif norm(previous["to"]) != norm(current["from"]):
                # A complete registry can show why a deed copy is absent: do not call the title defective.
                if source == "deeds" and identifier(previous["number"]) in matched and identifier(current["number"]) in matched:
                    between = [r for r in registry_transfers if previous["date"] < r["date"] < current["date"]]
                    if between:
                        continue
                issue("OWNERSHIP_CHAIN_BREAK", f"{source}: transfer parties do not link between {previous['number']} and {current['number']}.",
                      previous["evidence"] + current["evidence"], "HIGH")
        if claimant and chain and norm(chain[-1]["to"]) != norm(claimant):
            issue("CLAIMANT_NOT_LAST_TRANSFEREE", f"{source}: latest recorded recipient does not match the named claimant.",
                  chain[-1]["evidence"], "HIGH")
    if not registry_transfers or len(deed_transfers) < 2:
        issue("INSUFFICIENT_CHAIN", "Insufficient independently supplied transfer instruments or EC history.")

    for key, entries in deeds.items():
        if len(entries) != 1 or entries[0]["kind"] != "mortgage":
            continue
        mortgage = entries[0]
        valid = []
        for release in timeline:
            if release["kind"] != "release" or identifier(release["prior"]) != key:
                continue
            row = matched.get(identifier(release["number"]))
            if row and (not row["prior"] or identifier(row["prior"]) == key) and mortgage["date"] and release["date"] > mortgage["date"] and (
                    norm(release["from"]), norm(release["to"])) == (norm(mortgage["to"]), norm(mortgage["from"])):
                valid.append(release)
        if not valid:
            registry_release = any(r["kind"] == "release" for rows in ec_rows.values() for r in rows)
            code = "MORTGAGE_RELEASE_UNVERIFIED" if registry_release else "PROPERTY_ENCUMBERED"
            issue(code, f"Mortgage {key}: no independently matched discharge instrument; verify outstanding status.",
                  mortgage["evidence"], "HIGH")
    for key, rows in ec_rows.items():
        if rows[0]["kind"] == "mortgage" and key not in deeds:
            issue("MORTGAGE_RELEASE_UNVERIFIED", f"EC mortgage {key} has no verified instrument/discharge chain.", rows[0]["evidence"], "HIGH")

    timeline.sort(key=lambda e: (e["date"] or "9999", e["number"]))
    result = {"version": VERSION, "status": "ADVOCATE_REVIEW_REQUIRED",
            "assessment": "ISSUES_TO_RESOLVE" if issues else "NO_INTERNAL_CONFLICT_OBSERVED",
            "claimant": claimant, "as_of": as_of.isoformat(), "documents": inventory,
            "instrument_timeline": timeline,
            "registered_timeline": sorted((r for rows in ec_rows.values() for r in rows), key=lambda e: (e["date"], e["number"])),
            "findings": issues, "limitations": LIMITATIONS,
            "next_steps": ["Obtain certified copies of all link instruments and current EC.",
                           "Resolve every missing, conflicting or unreadable item against originals.",
                           "Have a qualified local property advocate verify applicable law and issue the final opinion."]}

    lines = ["DRAFT TITLE-DOCUMENT REVIEW — FOR ADVOCATE REVIEW", "",
             f"Named claimant: {claimant or 'Not supplied'}", f"As of: {as_of.isoformat()}",
             f"Assessment: {result['assessment']}", "", "SUPPLIED INSTRUMENT HISTORY"]
    for item in timeline:
        lines.append(f"{item['date'] or 'Date unknown'} | {item['kind']} | {item['number'] or 'No registration number'} | {item['from']} → {item['to']}")
        lines.extend(f"  Source: {ref['document_name']}, page {ref['page'] or 'unavailable'} — {ref['field']}: {ref['value']}" for ref in item["evidence"])
    lines.extend(["", "REGISTERED HISTORY (extracted EC rows)"])
    for item in result["registered_timeline"]:
        lines.append(f"{item['date']} | {item['kind']} | {item['number']} | {item['from']} → {item['to']}")
        lines.extend(f"  Source: {ref['document_name']}, page {ref['page'] or 'unavailable'}, row {ref['ec_row'] or 'unavailable'}" for ref in item["evidence"])
    lines.extend(["", "ISSUES FOR REVIEW"])
    if not issues:
        lines.append("No internal conflict observed in the supplied, supported evidence. This is not clear title.")
    for item in issues:
        lines.append(f"[{item['severity']}] {item['code']}: {item['message']}")
        lines.extend(f"  Source: {ref['document_name']}, page {ref['page'] or 'unavailable'} — {ref['field']}: {ref['value']}" for ref in item["evidence"])
    lines.extend(["", "LIMITATIONS", *LIMITATIONS, "", "NEXT STEPS", *result["next_steps"]])
    result["draft_text"] = "\n".join(lines)
    return result
