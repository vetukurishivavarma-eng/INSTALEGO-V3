"""Fictional Telugu/English title history. No real registry or signatures."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import os

import fitz
from PIL import Image, ImageDraw, ImageFont, features

from tests.fixtures.degrade import DEGRADATIONS, font_of, stamp

NOTICE = "SYNTHETIC TEST ONLY - NOT A VALID LEGAL DOCUMENT"
OWNER = "Kiran Varma"
SURVEY = "142/2B"
ADDRESS = "Plot 27, Ward 6, Kalpana Nagar (fictional), Telangana"
PERIOD = ("1996-01-01", "2026-12-23")
TELUGU = {
    "Anand Rao": "ఆనంద్ రావు", "Ramesh Rao": "రమేష్ రావు",
    "Lakshmi Rao": "లక్ష్మి రావు", "Madhav Reddy": "మాధవ్ రెడ్డి",
    "Kiran Varma": "కిరణ్ వర్మ", "Example Bank": "ఉదాహరణ బ్యాంకు",
    "Dev Kumar": "దేవ్ కుమార్", "Arun Das": "అరుణ్ దాస్",
}


@dataclass(frozen=True)
class Transaction:
    number: str
    date: str
    nature: str
    seller: str
    buyer: str
    prior: str = ""
    survey: str = SURVEY
    extent: str = "240"
    amount: str = ""

    def ledger_row(self):
        return {"document_number": self.number, "date": self.date,
                "nature": self.nature, "executant": self.seller,
                "claimant": self.buyer, "extent": self.extent + " square yards"}


HISTORY = (
    Transaction("101/1996", "1996-02-12", "Sale", "Anand Rao", "Ramesh Rao", amount="1,20,000"),
    Transaction("875/2004", "2004-09-08", "Gift", "Ramesh Rao", "Lakshmi Rao", "101/1996"),
    Transaction("2184/2014", "2014-06-12", "Sale", "Lakshmi Rao", "Madhav Reddy", "875/2004", amount="12,00,000"),
    Transaction("451/2018", "2018-03-10", "Mortgage", "Madhav Reddy", "Example Bank", "2184/2014", amount="9,00,000"),
    Transaction("190/2022", "2022-02-15", "Release", "Example Bank", "Madhav Reddy", "451/2018"),
    Transaction("6842/2026", "2026-08-21", "Sale", "Madhav Reddy", OWNER, "2184/2014", amount="48,50,000"),
)
COMPETING = Transaction("6990/2026", "2026-08-25", "Sale", "Madhav Reddy", "Arun Das", "2184/2014", amount="49,00,000")


@dataclass(frozen=True)
class Scenario:
    key: str
    deeds: tuple[Transaction, ...]
    ledger: tuple[Transaction, ...]
    expected: tuple[str, ...] = ()
    # Only semantically applicable V3 finding types. None means the expected
    # check currently has no equivalent; it must never be counted as a hit.
    v3_types: tuple[str, ...] = ()
    unsupported: tuple[str, ...] = ()
    unreadable: str = ""


def scenarios():
    h = HISTORY
    return (
        Scenario("consistent", h, h),
        Scenario("missing_gift", tuple(t for t in h if t.nature != "Gift"), h,
                 ("MISSING_LINK_DOCUMENT",), unsupported=("MISSING_LINK_DOCUMENT",)),
        Scenario("missing_release", tuple(t for t in h if t.nature != "Release"), h,
                 ("MISSING_RELEASE_DOCUMENT",), unsupported=("MISSING_RELEASE_DOCUMENT",)),
        Scenario("survey_mismatch", (*h[:-1], replace(h[-1], survey="142/2D")), h,
                 ("PROPERTY_IDENTITY_MISMATCH",), ("PROPERTY_IDENTITY_MISMATCH",)),
        Scenario("seller_mismatch", (*h[:-1], replace(h[-1], seller="Dev Kumar")), h,
                 ("OWNERSHIP_CHAIN_BREAK", "DEED_NOT_IN_ENCUMBRANCE_RECORD"),
                 ("OWNERSHIP_CHAIN_BREAK", "DEED_NOT_IN_ENCUMBRANCE_RECORD")),
        Scenario("extent_mismatch", (*h[:-1], replace(h[-1], extent="204")), h,
                 ("EXTENT_MISMATCH",), unsupported=("EXTENT_MISMATCH",)),
        Scenario("ec_missing_transaction", h, h[:-1],
                 ("DEED_NOT_IN_ENCUMBRANCE_RECORD",), ("DEED_NOT_IN_ENCUMBRANCE_RECORD",)),
        Scenario("competing_deeds", (*h, COMPETING), (*h, COMPETING),
                 ("OWNERSHIP_CHAIN_BREAK",), ("OWNERSHIP_CHAIN_BREAK",)),
        Scenario("unreadable_link", h, h, ("UNREADABLE_DOCUMENT",),
                 ("UNREADABLE_DOCUMENT",), unreadable="875/2004"),
        Scenario("combined", tuple(t for t in h[:-1] if t.nature != "Release") +
                 (replace(h[-1], survey="142/2D", extent="204"),), h[:-1],
                 ("MISSING_RELEASE_DOCUMENT", "PROPERTY_IDENTITY_MISMATCH", "EXTENT_MISMATCH",
                  "DEED_NOT_IN_ENCUMBRANCE_RECORD"),
                 ("PROPERTY_IDENTITY_MISMATCH", "DEED_NOT_IN_ENCUMBRANCE_RECORD"),
                 ("MISSING_RELEASE_DOCUMENT", "EXTENT_MISMATCH")),
        Scenario("outstanding_mortgage", tuple(t for t in h if t.nature != "Release"),
                 tuple(t for t in h if t.nature != "Release"),
                 ("PROPERTY_ENCUMBERED",), ("PROPERTY_ENCUMBERED",)),
    )


def _telugu_font():
    if not features.check("raqm"):
        raise RuntimeError("Pillow with libraqm is required for correctly shaped Telugu.")
    for candidate in (os.getenv("LAND_TELUGU_FONT"), "NotoSansTelugu-Regular.ttf",
                      "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf"):
        if candidate:
            try:
                return ImageFont.truetype(candidate, 30, layout_engine=ImageFont.Layout.RAQM)
            except OSError:
                pass
    raise RuntimeError("Install Noto Sans Telugu or set LAND_TELUGU_FONT.")


def _page(title, total, page):
    img = Image.new("RGB", (1240, 1754), (253, 251, 246))
    draw = ImageDraw.Draw(img)
    draw.rectangle((45, 45, 1195, 1709), outline="#8b8273", width=2)
    draw.text((70, 70), NOTICE, fill="#9a2538", font=font_of(25, bold=True))
    draw.text((70, 130), title, fill="#242424", font=font_of(42, serif=True))
    draw.line((70, 195, 1170, 195), fill="#8b8273", width=2)
    draw.text((70, 1640), f"Fictional specimen | Page {page} of {total} | No official seal",
              fill="#9a2538", font=font_of(23))
    return img, draw


def _paragraph(draw, text, y, font=None, width=1080):
    font = font or font_of(31, serif=True)
    line = ""
    for word in text.split():
        candidate = (line + " " + word).strip()
        if line and draw.textlength(candidate, font=font) > width:
            draw.text((80, y), line, font=font, fill="#222222")
            y += 48
            line = word
        else:
            line = candidate
    if line:
        draw.text((80, y), line, font=font, fill="#222222")
        y += 48
    return y + 22


def deed_pages(t):
    title = {"Sale": "Deed of sale", "Gift": "Deed of gift", "Mortgage": "Deed of mortgage",
             "Release": "Release of mortgage"}[t.nature]
    tel = _telugu_font()
    pages = []
    img, d = _page(title, 3, 1)
    y = _paragraph(d, "పత్రం - కల్పిత పరీక్ష నమూనా", 240, tel)
    verbs = {"Sale": "conveys the scheduled property to", "Gift": "gifts the scheduled property to",
             "Mortgage": "creates a security interest in favour of",
             "Release": "discharges the security interest of the property held by"}
    y = _paragraph(d, f"The first party, {t.seller}, {verbs[t.nature]} the second party, {t.buyer}.", y)
    y = _paragraph(d, f"మొదటి పక్షం: {TELUGU[t.seller]}    రెండవ పక్షం: {TELUGU[t.buyer]}", y, tel)
    if t.number == "6842/2026":
        y = _paragraph(d, "The first party is described as son of Narasimha Reddy; the second as son of Rajendra Varma. Neither parent is a party.", y)
        y = _paragraph(d, "Executed on 18/08/2026. Advance Rs. 5,00,000; balance Rs. 43,50,000; market valuation Rs. 52,00,000.", y)
    if t.amount:
        wording = " (Rupees Forty Eight Lakh Fifty Thousand only)" if t.number == "6842/2026" else ""
        y = _paragraph(d, f"The principal amount is Rs. {t.amount}/-{wording}.", y)
    if t.prior:
        y = _paragraph(d, f"Reference to preceding instrument: {t.prior}.", y)
    _paragraph(d, "This specimen records fictional facts for software testing. It conveys no rights.", y)
    pages.append(img)
    img, d = _page("Schedule of property", 3, 2)
    y = _paragraph(d, "ఆస్తి వివరాలు", 240, tel)
    for text in (ADDRESS, f"Survey number: {t.survey}", "సర్వే నంబరు",
                 f"Extent: {t.extent} square yards", "విస్తీర్ణం",
                 "East: Plot 28", "West: 30-foot road", "North: Plot 19", "South: Open land"):
        y = _paragraph(d, text, y, tel if any(ord(c) >= 0xC00 and ord(c) <= 0xC7F for c in text) else None)
    pages.append(img)
    img, d = _page("Registration particulars", 3, 3)
    y = _paragraph(d, "నమోదు వివరాలు", 240, tel)
    y = _paragraph(d, f"Registered instrument No. {t.number} on {t.date}.", y)
    _paragraph(d, "Fictional registry for evaluation only. No signature or registration authentication.", y)
    pages.append(img)
    return pages


def ec_pages(rows):
    chunks = [rows[i:i+3] for i in range(0, len(rows), 3)] or [()]
    pages = []
    for i, chunk in enumerate(chunks, 1):
        img, d = _page("Encumbrance certificate - specimen", len(chunks), i)
        y = _paragraph(d, "భార రహిత ధృవీకరణ పత్రం", 235, _telugu_font())
        y = _paragraph(d, f"{ADDRESS} | Survey {SURVEY} | Extent 240 square yards", y)
        y = _paragraph(d, f"Search period: {PERIOD[0]} to {PERIOD[1]}", y)
        y = _paragraph(d, f"Recorded latest transferee: {next((r.buyer for r in reversed(rows) if r.nature in {'Sale', 'Gift'}), 'NONE')}", y)
        active = {r.number for r in rows if r.nature == "Mortgage"} - {r.prior for r in rows if r.nature == "Release"}
        y = _paragraph(d, "Subsisting charge: " + ("Mortgage " + ", ".join(sorted(active)) if active else "NIL"), y)
        xs = (75, 155, 390, 620, 870, 1165)
        d.rectangle((xs[0], y, xs[-1], y+60), fill="#e4dfd4")
        for x, label in zip(xs, ("No.", "Date / Doc.", "Nature", "Executant", "Claimant")):
            d.text((x+5, y+10), label, font=font_of(24, bold=True), fill="#222222")
        y += 60
        for index, r in enumerate(chunk, (i-1)*3+1):
            for x in xs:
                d.line((x, y, x, y+112), fill="#777777", width=2)
            for x, value in zip(xs, (str(index), r.date+"\n"+r.number, r.nature+"\n"+r.extent+" sq yd", r.seller, r.buyer)):
                d.multiline_text((x+5, y+10), value, font=font_of(24), fill="#222222", spacing=12)
            d.line((xs[0], y+112, xs[-1], y+112), fill="#777777", width=2)
            y += 112
        pages.append(img)
    return pages


def _pdf(path, pages, condition, unreadable=False):
    with fitz.open() as pdf:
        for index, img in enumerate(pages, 1):
            if unreadable:
                img, _ = _page("Unreadable supplied copy", len(pages), index)
            elif condition == "stamped":
                img = stamp(img, "TEST")
            else:
                img = DEGRADATIONS[condition].apply(img)
            import io
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            page = pdf.new_page(width=595, height=842)
            page.insert_image(page.rect, stream=buf.getvalue())
        pdf.save(path, garbage=4, deflate=True)


def build(scenario, directory: Path, condition="clean"):
    """Return upload paths and separate expected observations. Never upload truth."""
    directory.mkdir(parents=True, exist_ok=True)
    result = {}
    for index, t in enumerate(scenario.deeds, 1):
        name = f"IMG_{4400+index}.pdf"
        _pdf(directory/name, deed_pages(t), condition, t.number == scenario.unreadable)
        fields = {}
        if t.nature == "Sale":
            fields = {"seller_name": (t.seller, 1), "buyer_name": (t.buyer, 1),
                      "survey_number": (t.survey, 2), "property_value": (t.amount, 1),
                      "registration_number": (t.number, 3),
                      "registration_date": (t.date, 3)}
        if t.number == "6842/2026":
            fields["amount_in_words"] = ("Rupees Forty Eight Lakh Fifty Thousand only", 1)
        result[name] = {"kind": t.nature, "fields": fields, "unreadable": t.number == scenario.unreadable,
                        "instrument": t.number, "extent": t.extent, "prior": t.prior}
    name = "IMG_4499.pdf"
    _pdf(directory/name, ec_pages(scenario.ledger), condition)
    result[name] = {"kind": "EC", "fields": {"survey_number": (SURVEY, 1)},
                    "rows": [r.ledger_row() for r in scenario.ledger], "period": PERIOD}
    return result
