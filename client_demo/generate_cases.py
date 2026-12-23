"""Regenerate the demo's small input-only dataset from the synthetic fixtures."""
import json
from dataclasses import asdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from tests.fixtures.land_chain import OWNER, PERIOD, SURVEY, scenarios

def main():
    payload = {"claimant": OWNER, "period": PERIOD, "survey": SURVEY,
               "cases": {s.key: {"deeds": [asdict(t) for t in s.deeds],
                                "ledger": [asdict(t) for t in s.ledger],
                                "unreadable": s.unreadable} for s in scenarios()}}
    (Path(__file__).with_name("cases.json")).write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
