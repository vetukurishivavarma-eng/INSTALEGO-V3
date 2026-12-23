# InstaLego progress checkpoint — 2026-12-24 (IST)

## Deployment
- Render web service: instalego-client-demo, Free plan, Singapore.
- Public workspace: https://instalego-client-demo.onrender.com/upload
- Application commit deployed and verified live: `bae08967c3f784d0bde06efbc3a355a20d3cd47f`.
- Git branch: `codex/land-title-fixture-eval`; draft pull request #1 targets main. Main was not merged.
- Render manual deployment enabled (auto-deploy off).
- Environment configuration: `GEMINI_MODEL=gemini-flash-lite-latest`, `INSTALEGO_BENCHMARK=0`, `INSTALEGO_BENCHMARK_DISCOVER=0`. Required secret names: `GEMINI_API_KEY` and `INSTALEGO_ACCESS_CODE`. Keep values in Render only; never commit or log them.

## Implemented
- Eleven fictional title-review scenarios, evidence references and deterministic discrepancy engine.
- Browser-side PDF text extraction, image/scanned-page OCR using PDF.js and Tesseract.js, and English/Telugu language support.
- Bounded multi-file workspace, editable structured observations and consent-gated Gemini extraction.
- Title-review draft generation from verified observations.
- Live OCR tested on a fictional English scan and draft generated; Telugu language selected successfully on an English sample, not yet validated on Telugu scans.
- Nine automated tests passed locally.

## Live synthetic AI benchmark (2026-12-24)
All requests used fictional prepared text, not real documents. No actual client files were submitted.
- Gemini 2.5 Flash: provider HTTP 404 on first request.
- Gemini 3.1 Flash-Lite: no usable result within approximately 50 seconds.
- Gemini Flash-Lite Latest: three successful requests, 16/16 expected fields with accurate page references, 3/3 document classifications, 4/4 EC rows; no unsupported or literal-rejected values recorded.
- Sale deed: 7/7 fields, 7.17 seconds.
- Telugu gift deed: 6/6 fields, 2.20 seconds.
- EC: 3/3 fields, 4/4 rows, 1.55 seconds.
- Mean model request latency: 3.64 seconds, excluding OCR, rate-limit waits and cold starts.
- The opt-in benchmark is disabled on the live service; no recurring inference calls are scheduled.

## Next steps
1. Validate real-world OCR on varied synthetic or appropriately authorized non-confidential Telugu/English scans, degraded images and complex layouts.
2. Expand the benchmark to diverse ownership chains, missing documents, mortgage releases and EC tables; measure precision, recall and false-negative rates, not just field matches.
3. Confirm provider quota, free-tier eligibility and data-handling requirements before client use. Use a free project with billing disabled; do not send confidential legal records to a free tier permitting training.
4. Add production authentication, access controls, rate limits, storage/retention policies and auditability as needed.
5. Have a qualified property advocate review originals, registry records and any final legal opinion. The demo is not a clear-title certificate.

## Restart
Run `python -m unittest client_demo.test_live_review -v` and `python -m client_demo.server` from the repo root. Render build and start commands are documented in README.md and render.yaml.
