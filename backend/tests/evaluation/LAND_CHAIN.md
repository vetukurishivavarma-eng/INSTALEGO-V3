# InstaLego title-chain benchmark

This is synthetic evidence for testing V3, not a legal opinion and not actual
registry data. All parties, bank, property and references are invented. No real
official seal or signatures appear. The review period is an evaluation choice,
not a legal requirement.

## Usage (from backend/)

Install the existing requirements, plus system Noto Sans Telugu and Pillow
libraqm support. On Linux, Noto font packages commonly supply the font; on
Windows set LAND_TELUGU_FONT to the installed Telugu TTF. The renderer fails
rather than silently drawing missing Telugu glyphs.

    python scripts/run_land_chain_eval.py --cases consistent
    python scripts/run_land_chain_eval.py
    python scripts/run_land_chain_eval.py --cases consistent --condition bad_photocopy --out var/land-copy
    python scripts/run_land_chain_eval.py --cases consistent --condition stamped --out var/land-stamp

The default does not import the application, use a database, or call a model.
Every case writes PDFs into its uploads directory and a separate ground_truth
JSON beside that directory. Only the PDFs are submitted to the application.
Always select the uploads directory when manually testing. Random-looking
filenames prevent classification via file names.

    python -m unittest discover -s tests/unit -p test_land_chain_fixture.py -v
    python scripts/run_land_chain_eval.py --mock --cases consistent --out var/land-mock

Mock mode exercises the real V3 case API and storage but **cannot measure
vision accuracy**. Expect benchmark failures: these files have no text layer.

When a real vision endpoint is configured and preflighted, opt in explicitly:

    python scripts/check_endpoint.py
    python scripts/run_land_chain_eval.py --live --cases consistent --out var/land-live
    python scripts/run_land_chain_eval.py --live --cases survey_mismatch --out var/land-live-survey

Start with one case, inspect extraction tokens, output and actual provider
usage, then decide whether to run the remaining cases/conditions. No live
requests are made by default. There is no provider-level monetary cap; even
one case may need retries or OCR calls for multiple pages. Set a provider-side
budget/quota before opting in. Do not treat token counts from recorded
extractions as a full cost bill (classification, OCR, reasoning and QA may
also consume tokens). The runner uses a fresh temporary SQLite database and
local storage per run and records the raw case analysis and observations in
results.json. A nonzero exit in mock/live means a failure or capability gap,
not necessarily a crash.

## History

1996 sale Anand Rao → Ramesh Rao; 2004 gift Ramesh Rao → Lakshmi Rao;
2014 sale Lakshmi Rao → Madhav Reddy; 2018 mortgage to Example Bank;
2022 discharge of the mortgage; 2026 sale Madhav Reddy → Kiran Varma.
The EC lists registered transactions for the period 1996-01-01 to 2026-12-23.
The original/root acquisition is assumed for fixture purposes only.

## Cases

| Case | Expected behavior |
|---|---|
| consistent | No adverse title finding in supplied evidence |
| missing_gift | Ask for the gift deed; EC still records it |
| missing_release | Ask for release instrument; EC still records its release |
| survey_mismatch | Flag 142/2B vs 142/2D |
| seller_mismatch | Flag different transferor / deed not in ledger |
| extent_mismatch | Flag 240 vs 204 square yards |
| ec_missing_transaction | Flag the final deed missing from EC |
| competing_deeds | Identify a later competing conveyance |
| unreadable_link | Refuse unreadable evidence and request a clearer copy |
| combined | Identify all independently expected gaps |
| outstanding_mortgage | Flag an actual outstanding charge, unlike missing release evidence |

The benchmark intentionally exposes V3 limitations. Its sale-only deed chain
can produce a false break when a valid gift links two sales. The missing-gift
and missing-release document checks and extent consistency have no matching
V3 findings and are recorded as unsupported, not silently passed. EC matching
is exact per row (including duplicate/extra rows); this may penalize harmless
wording variations beyond the small normalizations used. EC row page evidence
is not scored because V3's ledger schema has no row-level page citation.
Sale field values and page citations are checked independently. Only land
finding types are scored; unrelated bank-required document flags remain
visible in the raw analysis and do not decide the benchmark. A clean result
means no observed issue in supplied synthetic documents, never clear title,
authentication, possession, litigation clearance or a final advocate opinion.

Run the existing extraction sweep separately for broader document conditions;
this suite focuses on multi-document title evidence. Generated scans and
reports are not checked into Git.
