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
