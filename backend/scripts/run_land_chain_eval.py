"""Render and evaluate multi-document title cases using the existing V3 API.

Default is render-only (no model or DB). --mock exercises pipeline plumbing,
not OCR accuracy; --live uses the configured model and requires explicit cases.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlparse
from uuid import UUID

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from tests.fixtures.land_chain import OWNER, build, scenarios
from tests.fixtures.degrade import DEGRADATIONS
from tests.evaluation.land_chain_score import score


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    temporary.replace(path)


def configure(root, live):
    os.environ.update(ENVIRONMENT="test", LOG_LEVEL="WARNING",
                      DATABASE_URL=f"sqlite+pysqlite:///{(root/'land.db').as_posix()}",
                      STORAGE_BACKEND="local", STORAGE_LOCAL_ROOT=str(root/"documents"),
                      TASK_QUEUE_BACKEND="inline", AUTH_ENABLED="false", DEFAULT_BANK_ID="bank_a",
                      LLM_USE_MOCK="false" if live else "true")


def evaluate(client, directory, truth):
    from app.db import SessionLocal
    from app.models.document import Document
    from app.models.extraction import Extraction, FieldValue

    response = client.post("/api/cases", json={"bank_id": "bank_a", "applicant_name": OWNER})
    response.raise_for_status()
    case_id = response.json()["id"]
    response = client.post(f"/api/cases/{case_id}/documents",
                           files=[("files", (name, (directory/name).read_bytes(), "application/pdf"))
                                  for name in truth])
    response.raise_for_status()
    client.post(f"/api/cases/{case_id}/analyze").raise_for_status()
    response = client.get(f"/api/cases/{case_id}/analysis")
    response.raise_for_status()
    observed = {}
    runs = []
    with SessionLocal() as db:
        for doc in db.query(Document).filter(Document.case_id == UUID(case_id)).all():
            fields = {}
            for row in db.query(FieldValue).filter(FieldValue.document_id == doc.id).all():
                fields.setdefault(row.field_name, []).append(
                    {"value": row.original_value, "page": row.page_number,
                     "confidence": row.confidence, "source": row.source_text})
            extracts = db.query(Extraction).filter(Extraction.document_id == doc.id).all()
            ledger = next((e.payload for e in extracts if e.agent == "EncumbranceReaderAgent"), None)
            for e in extracts:
                runs.append({"file": doc.filename, "agent": e.agent, "model": e.model_name,
                             "prompt_version": e.prompt_version, "attempts": e.attempts,
                             "prompt_tokens": e.prompt_tokens, "completion_tokens": e.completion_tokens})
            observed[doc.filename] = {"type": str(doc.document_type), "fields": fields,
                                      "ledger": ledger, "flags": doc.quality_flags,
                                      "flagged": not doc.is_readable or str(doc.quality_status) in
                                      {"REVIEW_REQUIRED", "UNABLE_TO_VERIFY", "POTENTIAL_ISSUE"}}
    opinion = client.get(f"/api/cases/{case_id}/title-opinion")
    opinion.raise_for_status()
    return response.json(), observed, runs, opinion.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--cases", nargs="+", choices=[s.key for s in scenarios()])
    parser.add_argument("--condition", choices=DEGRADATIONS, default="clean")
    parser.add_argument("--out", type=Path, default=BACKEND/"var"/"land-chain")
    args = parser.parse_args()
    if args.live and not args.cases:
        parser.error("--live requires an explicit --cases list; begin with consistent")
    if args.live:
        endpoint = urlparse(os.environ.get("LLM_BASE_URL", ""))
        if endpoint.scheme not in {"http", "https"} or endpoint.hostname not in {"localhost", "127.0.0.1", "::1"} or not os.environ.get("LLM_MODEL"):
            parser.error("--live requires explicit local LLM_BASE_URL and LLM_MODEL; no remote provider calls permitted by this benchmark")
    selected = [s for s in scenarios() if not args.cases or s.key in args.cases]
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"mode": "live" if args.live else "mock" if args.mock else "render-only",
              "condition": args.condition, "cases": {},
              "note": "Synthetic evidence only; no legal opinion or registry verification."}
    report_path = args.out / "results.json"

    def execute(client=None):
        for scenario in selected:
            directory = args.out/scenario.key/args.condition/"uploads"
            truth = build(scenario, directory, args.condition)
            hashes = {name: hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in truth}
            write_json(directory.parent/"ground_truth.json", {
                "documents": truth, "expected_findings": scenario.expected,
                "unsupported_checks": scenario.unsupported, "sha256": hashes})
            entry = {"file_count": len(truth), "expected_findings": scenario.expected,
                     "unsupported_checks": scenario.unsupported, "sha256": hashes}
            if client is not None:
                try:
                    analysis, observed, runs, opinion = evaluate(client, directory, truth)
                    entry.update(score(truth, observed, analysis.get("discrepancies", []), scenario))
                    expected = {"DOCUMENT_REVIEW" if code == "UNREADABLE_DOCUMENT" else code for code in scenario.expected}
                    actual = {item["code"] for item in opinion["findings"]}
                    entry.update(analysis=analysis, extracted=observed, extraction_runs=runs,
                                 title_opinion=opinion, title_opinion_missing=sorted(expected-actual),
                                 title_opinion_extra=sorted(actual-expected),
                                 title_opinion_passed=not (expected-actual) and (bool(expected) or not actual)
                                 and opinion["status"] == "ADVOCATE_REVIEW_REQUIRED")
                except Exception as exc:
                    entry.update(passed=False, error=f"{type(exc).__name__}: {exc}")
            else:
                entry["rendered"] = True  # explicitly not a pipeline pass
            report["cases"][scenario.key] = entry
            write_json(report_path, report)
            print(scenario.key, entry.get("passed", "rendered"), flush=True)

    if args.mock or args.live:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(prefix="instalego-land-") as temp:
            configure(Path(temp), args.live)
            from fastapi.testclient import TestClient
            from app.config import settings
            from app.db import init_db
            from app.main import app
            from scripts.run_evaluation import prompt_versions
            from app.rules import load_rule_config
            report.update(model=settings.LLM_MODEL if args.live else "stub",
                          prompt_versions=prompt_versions(),
                          analysis_version=settings.ANALYSIS_VERSION,
                          rules_version=load_rule_config(settings.DEFAULT_BANK_ID).version)
            init_db()
            with TestClient(app) as client:
                execute(client)
    else:
        execute()
    if args.mock or args.live:
        from collections import Counter
        totals = Counter()
        tp = fp = fn = 0
        for key, item in report["cases"].items():
            totals.update(item.get("counts", {}))
            if "error" not in item:
                fn += len(item.get("missed_findings", []))
                fp += len(item.get("unexpected_findings", []))
                spec = next(s for s in selected if s.key == key)
                tp += len(spec.v3_types) - len(item.get("missed_findings", []))
        ratio = lambda a, b: round(a / b, 4) if b else None
        report["summary"] = {
            "counts": dict(totals),
            "case_passes": sum(item.get("passed") is True for item in report["cases"].values()),
            "case_errors": sum("error" in item for item in report["cases"].values()),
            "title_opinion_passes": sum(item.get("title_opinion_passed") is True for item in report["cases"].values()),
            "field_accuracy": ratio(totals["correct"], totals["field_total"]),
            "ec_row_recall": ratio(totals["ec_correct"], totals["ec_expected"]),
            "finding_precision_supported_only": ratio(tp, tp + fp),
            "finding_recall_supported_only": ratio(tp, tp + fn),
            "unsupported_count": sum(len(item.get("unsupported_checks", [])) for item in report["cases"].values()),
        }
        write_json(report_path, report)
    print(f"Results: {report_path}")
    return int(any(case.get("passed") is False or case.get("title_opinion_passed") is False for case in report["cases"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
