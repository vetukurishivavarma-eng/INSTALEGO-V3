"""Measure page-local OCR value recoverability on synthetic land scans.

No model endpoint, no network, no registry data. This is NOT extraction or
title-opinion accuracy: a value may be readable without being correctly assigned
to its field or EC row. Run from backend/ with Tesseract and fixture dependencies.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import unicodedata

import fitz

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from tests.fixtures.land_chain import build, scenarios, TELUGU
from tests.fixtures.degrade import DEGRADATIONS


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def present(expected, text):
    # Do not strip punctuation, swap OCR-confusable characters or accept
    # a substring within another registration/survey number.
    pattern = r"(?<!\w)" + re.escape(normalized(expected)) + r"(?!\w)"
    if re.fullmatch(r"[0-9a-zA-Z/.-]+", expected):
        pattern = r"(?<![\w/.-])" + re.escape(normalized(expected)) + r"(?![\w/-])"
    return bool(re.search(pattern, normalized(text)))


def targets(scenario, truth):
    for index, t in enumerate(scenario.deeds, 1):
        name = f"IMG_{4400+index}.pdf"
        if truth[name]["unreadable"]:
            continue
        values = {"party_one": (t.seller, 1), "party_two": (t.buyer, 1),
                  "survey": (t.survey, 2), "extent": (t.extent + " square yards", 2),
                  "registration": (t.number, 3), "date": (t.date, 3)}
        if t.prior:
            values["prior_registration"] = (t.prior, 1)
        if t.amount:
            values["amount"] = (t.amount, 1)
        for field, (value, page) in values.items():
            yield (name, page, field, value, "english")
        for party in (t.seller, t.buyer):
            yield (name, 1, "party_telugu", TELUGU[party], "telugu")
    name = "IMG_4499.pdf"
    for index, row in enumerate(scenario.ledger):
        page = index // 3 + 1
        for field, value in row.ledger_row().items():
            if field == "extent":
                value = row.extent + " sq yd"  # exactly as printed in EC table
            yield (name, page, "ec_" + field, value, "english")


def ocr_page(task):
    name, page, image, language, psm = task
    started = time.monotonic()
    process = subprocess.run(
        ["tesseract", str(image), "stdout", "-l", language, "--psm", str(psm)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=90,
    )
    if process.returncode:
        raise RuntimeError(f"{name} page {page}: {process.stderr.strip()}")
    return (name, page), process.stdout, round(time.monotonic() - started, 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--conditions", nargs="+", default=["clean", "bad_photocopy", "phone_photo"],
                        choices=tuple(DEGRADATIONS))
    parser.add_argument("--language", default="eng", help="use eng+tel after installing Telugu traineddata")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--psm", type=int, default=3)
    parser.add_argument("--dpi", type=int, default=180, choices=range(100, 301))
    parser.add_argument("--out", type=Path, default=BACKEND/"var"/"land-ocr-baseline")
    args = parser.parse_args()
    if not shutil.which("tesseract"):
        parser.error("Tesseract not installed")
    installed = subprocess.check_output(["tesseract", "--list-langs"], text=True).splitlines()[1:]
    missing = set(args.language.split("+")) - set(installed)
    if missing:
        parser.error("requested language packs not installed: " + ", ".join(sorted(missing)))
    scenario = next(s for s in scenarios() if s.key == "consistent")
    report = {"engine": subprocess.check_output(["tesseract", "--version"], text=True).splitlines()[0],
              "language": args.language, "dpi": args.dpi, "psm": args.psm,
              "scenario": scenario.key, "metric": "expected literal present on correct OCR page; not field/row extraction accuracy",
              "conditions": {}}
    args.out.mkdir(parents=True, exist_ok=True)
    for condition in dict.fromkeys(args.conditions):
        start = time.monotonic()
        directory = args.out/condition
        truth = build(scenario, directory/"uploads", condition)
        images = directory/"pages"
        images.mkdir(parents=True, exist_ok=True)
        tasks = []
        for name in truth:
            with fitz.open(directory/"uploads"/name) as pdf:
                for number, page in enumerate(pdf, 1):
                    image = images/f"{Path(name).stem}-{number}.png"
                    page.get_pixmap(dpi=args.dpi, alpha=False).save(image)
                    tasks.append((name, number, image, args.language, args.psm))
        print(f"{condition}: OCR {len(tasks)} pages", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(ocr_page, tasks))
        texts = {key: text for key, text, _ in results}
        checks = []
        counts = Counter()
        for name, page, field, value, language in targets(scenario, truth):
            ok = present(value, texts[(name, page)])
            counts[(language, "total")] += 1
            counts[(language, "hit")] += int(ok)
            counts[(field, "total")] += 1
            counts[(field, "hit")] += int(ok)
            checks.append({"file": name, "page": page, "field": field, "expected": value,
                           "language": language, "present": ok})
        groups = {item: {"hits": counts[(item, "hit")], "total": counts[(item, "total")]}
                  for item in sorted({key[0] for key in counts})}
        summary = {"pages": len(tasks), "wall_seconds": round(time.monotonic()-start, 2),
                   "ocr_process_elapsed_seconds_sum": round(sum(s for _, _, s in results), 2),
                   "metrics": groups, "checks": checks}
        report["conditions"][condition] = summary
        (directory/"ocr_text.json").write_text(json.dumps(
            {f"{name}:{page}": value for (name,page), value in texts.items()},
            ensure_ascii=False, indent=2), encoding="utf-8")
        (args.out/"results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(condition, "English", groups["english"], "Telugu", groups["telugu"], flush=True)


if __name__ == "__main__":
    main()
