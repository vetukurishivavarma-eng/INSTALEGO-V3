# InstaLego client demonstration (Render free tier)

This separate, lightweight web service invokes the actual title-opinion validation
engine on the 11 fictional benchmark cases. It uses prepared synthetic
observations, not live OCR or AI extraction. All user uploads and persistence
are intentionally disabled; no API keys or external calls are needed.
This is not the full production application or a final legal opinion.

Run locally from the repository root with Python 3.11+:

    python -m unittest client_demo.test_server -v
    python -m client_demo.server

Open http://localhost:8000. The port can be set with PORT.
The root render.yaml defines a single free Python web service. Select the branch
codex/land-title-fixture-eval in Render; use the root directory, build command
python -m compileall -q client_demo backend/app/services/title_opinion.py,
start command python -m client_demo.server, health check /health, and Free plan.
Do not select a paid instance, database or disk. The service may sleep on the
free tier. The root-level blueprint is for the synthetic demo only.

## Live reading workspace
Open /upload to select PDFs or images (8 files, 15 MB each, 30 total pages).
PDF.js extracts embedded text, Tesseract.js reads scans in English and/or Telugu,
using pinned CDN assets. Original files are processed in the browser and not
persisted by the service. The label reader is intentionally limited; review all
fields and EC rows before requesting a draft. Raw OCR is sent to Google only
when the operator enters an access code and explicitly authorizes cloud AI.

For optional Gemini cloud extraction, configure Render environment variables
GEMINI_API_KEY (a key from an authorized free-tier project with billing disabled),
INSTALEGO_ACCESS_CODE (strong random shared access code), and optionally
GEMINI_MODEL (default gemini-2.5-flash; check current model availability and quota).
Never put credentials in Git, logs or chat. Verify the provider's current free
tier data handling policy and only use synthetic or appropriately authorized
documents; do not use confidential records on a free tier that permits training.
The feature fails closed when unconfigured. No cloud inference is performed by
tests. The draft endpoint accepts only bounded, user-reviewed structured evidence,
does not store it, and invokes the existing deterministic title engine.
