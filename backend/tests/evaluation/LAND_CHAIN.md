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

## Phase 2: draft legal opinion and free-only benchmark

After analysis finishes, GET /api/cases/{case_id}/title-opinion returns a
separate evidence-backed review draft (JSON including readable draft_text).
It uses stored extractions, not a second generative model. It recognises sale,
gift, mortgage and mortgage-discharge documents, compares extent in square
yards/feet, cross-checks explicit registration numbers against EC rows, and
requires a matched release instrument before treating a mortgage discharge as
supported. Missing instruments are not automatically defective title. Every
result remains ADVOCATE_REVIEW_REQUIRED; no AI may issue a final legal opinion.
The existing bank analysis is retained. The runner reports title_opinion_passed
independently of the legacy bank score, which still describes the original
bank-check capability gaps. Extra title findings are listed for review; a case
with an expected finding can pass detection even if extra findings remain.

### Local open-weight model only

Recommended candidate: Qwen3-VL-8B-Instruct on suitable hardware; use a
quantized Qwen3-VL-4B candidate on memory-constrained hardware. Neither has been
benchmarked for Telugu property documents here. Install and serve a compatible
vision model locally (e.g. Ollama, vLLM) and configure the matching model ID in
the environment. Check actual runtime and memory before deploying. Example
for an Ollama installation with a supported vision tag (confirm the exact tag):

    LLM_BASE_URL=http://127.0.0.1:11434/v1 LLM_MODEL=qwen3-vl:4b python scripts/run_land_chain_eval.py --live --cases consistent --out var/land-local

For Windows PowerShell set the same variables with $env:LLM_BASE_URL and
$env:LLM_MODEL before running. The benchmark rejects non-loopback live endpoints
and requires explicit model configuration; this protects against accidental
remote paid API calls but cannot verify what a locally running proxy does.
No API key or paid model is needed for a genuinely local endpoint. GPU/CPU,
electricity and any cloud hosting costs are separate. Tesseract English+Telugu
language packs are recommended for local OCR; the existing OCR configuration
still needs verification before claiming Telugu OCR end-to-end.

    python -m unittest discover -s tests/unit -p test_title_opinion.py -v

This unit suite injects structured synthetic observations, not OCR results.
It tests the rule layer only. Real extraction accuracy, page citations,
integration and latency require a local model run.

## Zero-model OCR baseline

Before downloading a model or starting an inference server, measure how much
of the evidence is recoverable by OCR on its correct page:

    python scripts/run_land_ocr_baseline.py --language eng --conditions clean bad_photocopy phone_photo

Once both Tesseract language packs are available, repeat the same benchmark:

    python scripts/run_land_ocr_baseline.py --language eng+tel --conditions clean bad_photocopy phone_photo --out var/land-ocr-bilingual

The consistent fixture has 20 scanned pages, 81 English literal checks
(including row values) and 12 Telugu name checks. This metric measures literal
presence on a known correct page, not automatic field assignment, transaction
row association, confidence, or legal opinion accuracy. Repeated values on
one page can satisfy multiple checks. It is a baseline, not a replacement for
the end-to-end title-chain benchmark. The benchmark renderer and scoring
truth remain separate from the OCR process; no data leaves the local machine.

The model comparison must use the same conditions and report exact critical
fields, omissions, conflicting guesses, page citations, EC row matching, title
findings, wall time, and peak memory on the actual model host. Begin with the
consistent case before comparing additional cases. Do not select a winner
using OCR-only scores. Avoid routing sensitive production documents to any
free third-party provider without suitable privacy review and authorization.
