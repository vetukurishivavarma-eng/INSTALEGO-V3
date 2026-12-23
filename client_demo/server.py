"""Public, read-only client demonstration using only fictitious evidence.

No uploads, user accounts, persistent data, external inference, or API keys.
The actual title opinion engine is invoked for each selected synthetic case.
"""
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.parse import parse_qs, urlsplit

from backend.app.services.title_opinion import build_title_opinion
from client_demo.live_review import review, gemini, MAX_BODY, ai_configured

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
CASES = {
    "consistent": ("Complete ownership chain", "Sale, gift, mortgage and release records are internally consistent."),
    "missing_gift": ("Missing gift deed", "The registry lists a gift but the link instrument is absent."),
    "missing_release": ("Missing mortgage release", "The EC lists a release but supporting deed evidence is missing."),
    "survey_mismatch": ("Survey number mismatch", "The latest deed refers to a different survey number."),
    "seller_mismatch": ("Seller identity mismatch", "The latest seller differs from the documented owner."),
    "extent_mismatch": ("Land extent mismatch", "The latest deed describes a different parcel area."),
    "ec_missing_transaction": ("Missing EC transaction", "A supplied sale deed is absent from the certificate."),
    "competing_deeds": ("Competing sale deeds", "Two sale instruments create a conflicting chain."),
    "unreadable_link": ("Unreadable link document", "A supplied document cannot be reliably read."),
    "combined": ("Multiple discrepancies", "Several independent document issues require review."),
    "outstanding_mortgage": ("Outstanding mortgage", "No matching mortgage discharge is available."),
}
assert set(CASES) == set(DATA["cases"])

def opinion(key):
    item = DATA["cases"][key]
    docs, obs = [], []
    def document(name, kind, readable=True):
        d = NS(document_id=name, filename=name, document_type=kind, page_count=3,
               status="EXTRACTED", is_readable=readable, classification_confidence=.99,
               quality_flags=[])
        docs.append(d)
        return d
    def field(d, name, value, page):
        if value:
            obs.append(NS(document_id=d.document_id, canonical_field=name, value=value,
                          page=page, confidence=.99, snippet=value))
    kinds = {"Sale":"SALE_DEED", "Gift":"GIFT_DEED", "Mortgage":"MORTGAGE_DEED", "Release":"MORTGAGE_RELEASE"}
    for t in item["deeds"]:
        d = document(t["number"], kinds[t["nature"]], t["number"] != item["unreadable"])
        for name, value, page in (("survey_number", t["survey"], 2),
                                  ("property_extent", t["extent"] + " square yards", 2),
                                  ("registration_number", t["number"], 3),
                                  ("registration_date", t["date"], 3)):
            field(d, name, value, page)
        if t["nature"] in ("Sale", "Gift"):
            field(d,"seller_name",t["seller"],1); field(d,"buyer_name",t["buyer"],1)
            field(d,"prior_registration_number",t["prior"],1)
        elif t["nature"] == "Mortgage":
            field(d,"mortgagor_name",t["seller"],1); field(d,"mortgagee_name",t["buyer"],1)
        else:
            field(d,"mortgagor_name",t["buyer"],1); field(d,"mortgagee_name",t["seller"],1)
            field(d,"released_mortgage_number",t["prior"],1)
    ec = document("EC","ENCUMBRANCE_CERTIFICATE")
    field(ec,"survey_number",DATA["survey"],1)
    rows = [{"document_number":t["number"],"date":t["date"],"nature":t["nature"],
             "executant":t["seller"],"claimant":t["buyer"],"extent":t["extent"]+" square yards",
             "page":i//3+1,"serial":str(i+1)} for i,t in enumerate(item["ledger"])]
    ledgers = [NS(document_id="EC", document_name="EC", period_from=DATA["period"][0],
                  period_to=DATA["period"][1], transactions=rows)]
    return build_title_opinion(docs, obs, ledgers, claimant=DATA["claimant"],
                              as_of=date.fromisoformat(DATA["period"][1]))

def esc(x):
    return escape(str(x if x is not None else "Not available"), quote=True)

def evidence(refs):
    if not refs:
        return "<p>No specific source reference supplied.</p>"
    return "<ul class='evidence'>" + "".join(
        f"<li><strong>{esc(r['document_name'])} · Page {esc(r['page'])}</strong><span>{esc(r['field'].replace('_',' ').title())}: {esc(r['value'])}</span></li>"
        for r in refs) + "</ul>"

def timeline(rows):
    return "".join(
        f"<details class='transaction'><summary><span class='year'>{esc(r['date'][:4])}</span>"
        f"<span class='tx-main'><strong>{esc(r['kind'].title())} · {esc(r['number'])}</strong>"
        f"<span>{esc(r['from'])} → {esc(r['to'])}</span></span><span class='date'>{esc(r['date'])}</span></summary>"
        f"{evidence(r['evidence'])}</details>" for r in rows
    ) or "<p>No readable instrument records.</p>"

def page(key, report):
    title, description = CASES[key]
    findings = report["findings"]
    options = "".join(f"<option value='{esc(k)}'{' selected' if k==key else ''}>{esc(v[0])}</option>" for k,v in CASES.items())
    finding_html = "".join(
        f"<details class='finding'><summary><span class='severity {('high' if f['severity']=='HIGH' else 'review')}'>{esc(f['severity'])}</span>"
        f"<span><strong>{esc(f['code'].replace('_',' ').title())}</strong><small>{esc(f['message'])}</small></span></summary>{evidence(f['evidence'])}</details>"
        for f in findings) or "<div class='empty'><strong>No internal conflicts observed</strong><p>The supplied fictional evidence is consistent. An advocate must still verify the title.</p></div>"
    docs = "".join(f"<li><span>{esc(d['name'])}</span><span>{esc(d['type'].replace('_',' ').title())}</span></li>" for d in report["documents"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>InstaLego | Client demonstration</title><link rel="stylesheet" href="/style.css"></head><body>
<header><div class="brand"><span class="logo">IL</span><span>InstaLego <small>Property title review</small></span></div><div class="actions"><span class="demo-label">SYNTHETIC DEMO</span><a class="download" href="/upload">Upload documents</a></div></header>
<main><section class="intro"><div><p class="eyebrow">TITLE REVIEW WORKSPACE</p><h1>Understand the complete<br>chain of ownership.</h1><p class="muted">Review linked instruments, compare registry records and prepare an evidence-backed draft for legal review.</p></div><div class="notice"><strong>Demonstration mode</strong><p>All documents and parties are fictional. The rules run live on prepared observations; To read your own documents, open Upload documents. Do not use for real property decisions.</p></div></section>
<section class="case-select"><form action="/" method="get"><label for="case">Example scenario</label><div class="form-row"><select name="case" id="case">{options}</select><button type="submit">Run title review</button></div></form><p>{esc(description)}</p></section>
<div class="case-header"><div><p class="eyebrow">SELECTED CASE</p><h2>{esc(title)}</h2><p class="muted">Claimant: {esc(report['claimant'])} · Review as of {esc(report['as_of'])}</p></div><a class="download" href="/draft?case={esc(key)}">Download draft <span aria-hidden="true">↓</span></a></div>
<section class="stats"><div><p>Supplied documents</p><strong>{len(report['documents'])}</strong></div><div><p>Registered transactions</p><strong>{len(report['registered_timeline'])}</strong></div><div><p>Findings</p><strong>{len(findings)}</strong></div><div><p>Review status</p><strong class="status">Advocate review required</strong></div></section>
<div class="columns"><section class="panel"><h3>Ownership &amp; instrument history</h3><p class="muted">Expand an instrument to inspect the extracted evidence.</p>{timeline(report['instrument_timeline'])}</section><section class="panel"><h3>Issues for review</h3><p class="muted">Deterministic checks against the supplied instruments and EC.</p>{finding_html}</section></div>
<div class="columns"><section class="panel"><h3>Encumbrance certificate history</h3>{timeline(report['registered_timeline'])}</section><section class="panel"><h3>Document register</h3><ul class="register">{docs}</ul><h3>Next steps</h3><ul class="steps">{''.join(f'<li>{esc(x)}</li>' for x in report['next_steps'])}</ul></section></div>
<section class="panel limitations"><h3>Scope and limitations</h3><ul>{''.join(f'<li>{esc(x)}</li>' for x in report['limitations'])}</ul></section>
</main><footer>InstaLego · Fictional demonstration · Not a legal opinion or clear-title certificate</footer></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def response(self, body, content_type, status=200, attachment=None, upload=False):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        policy="default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        if upload:
            policy += "; script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval'; connect-src 'self' https://cdn.jsdelivr.net https://tessdata.projectnaptha.com; worker-src 'self' blob: https://cdn.jsdelivr.net; img-src 'self' blob: data:; font-src 'self'; object-src 'none'"
        self.send_header("Content-Security-Policy",policy)
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cache-Control","no-store")
        if attachment:
            self.send_header("Content-Disposition",f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/health":
            return self.response(b'{"status":"ok","mode":"synthetic_demo"}',"application/json")
        if url.path == "/upload":
            return self.response((HERE/"upload.html").read_bytes(),"text/html; charset=utf-8",upload=True)
        if url.path == "/upload.js":
            return self.response((HERE/"upload.js").read_bytes(),"text/javascript; charset=utf-8")
        if url.path == "/api/extraction-config":
            return self.response(json.dumps({"cloud_ai_configured":ai_configured()}).encode(),"application/json")
        if url.path == "/style.css":
            return self.response((HERE/"style.css").read_bytes(),"text/css; charset=utf-8")
        if url.path not in ("/","/draft","/api/opinion"):
            return self.response(b"Not found","text/plain",404)
        key = parse_qs(url.query).get("case",["consistent"])[0]
        if key not in CASES:
            return self.response(b"Unknown synthetic case","text/plain",400)
        report = opinion(key)
        if url.path == "/draft":
            body = "FICTIONAL DEMONSTRATION — NO LIVE OCR OR AI\n\n" + report["draft_text"]
            return self.response(body.encode(),"text/plain; charset=utf-8",attachment=f"instalego-{key}-draft.txt")
        if url.path == "/api/opinion":
            return self.response(json.dumps({"demo":True,"report":report},ensure_ascii=False).encode(),"application/json; charset=utf-8")
        return self.response(page(key,report).encode(),"text/html; charset=utf-8")
    def do_POST(self):
        path=urlsplit(self.path).path
        if path not in ("/api/verified-opinion","/api/cloud-extraction"):
            return self.response(b"Not supported","text/plain",405)
        if self.headers.get_content_type() != "application/json":
            return self.response(b"JSON required","text/plain",415)
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_BODY:
                return self.response(b"Invalid request size","text/plain",413)
            payload=json.loads(self.rfile.read(n))
            status,result=(200,review(payload)) if path=="/api/verified-opinion" else gemini(payload)
            return self.response(json.dumps(result,ensure_ascii=False).encode(),"application/json; charset=utf-8",status)
        except (ValueError,TypeError,KeyError,AttributeError):
            return self.response(b'{"error":"Invalid evidence or source page"}',"application/json",400)

if __name__ == "__main__":
    if os.environ.get("INSTALEGO_BENCHMARK") == "1":
        from threading import Thread
        from client_demo.live_benchmark import run
        Thread(target=run, daemon=True, name="synthetic-benchmark").start()
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))),Handler).serve_forever()
