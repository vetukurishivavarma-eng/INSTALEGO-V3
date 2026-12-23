"""Opt-in, three-request synthetic benchmark. Runs only from server start.
Never logs credentials, raw model payloads, or client records.
"""
import json
import os
import time
import unicodedata
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from client_demo.live_review import gemini

CASES = [
    {
        "id": "sale_with_distractors",
        "type": "SALE_DEED",
        "pages": [
            "FICTIONAL Deed of sale. The first party, Madhav Reddy, son of Narasimha Reddy, sells to second party, Kiran Varma, son of Rajendra Varma. Executed 18/08/2026. Prior registration number: 2184/2014. Advance Rs. 5,00,000; balance Rs. 43,50,000.",
            "Schedule of property. Survey number: 142/2B. Extent: 240 square yards. East Plot 28; west 30-foot road.",
            "Registration particulars. Registered instrument No. 6842/2026 on 2026-08-21. Synthetic sample only."
        ],
        "expected": {"seller_name":("Madhav Reddy",1),"buyer_name":("Kiran Varma",1),
                     "prior_registration_number":("2184/2014",1),"survey_number":("142/2B",2),
                     "property_extent":("240 square yards",2),"registration_number":("6842/2026",3),
                     "registration_date":("2026-08-21",3)},
        "absent": ["mortgagor_name","mortgagee_name","released_mortgage_number","ec_period_from","ec_period_to"]
    },
    {
        "id":"telugu_gift_missing_prior",
        "type":"GIFT_DEED",
        "pages":[
            "FICTIONAL Gift deed / బహుమతి దస్తావేజు. దాత: రమేష్ రావు. గ్రహీత: లక్ష్మి రావు. ఈ ఆస్తిని బహుమతిగా ఇస్తున్నారు. Prior registration not supplied.",
            "ఆస్తి వివరాలు. Survey number: 142/2B. Extent: 240 square yards. Registration No. 875/2004. Registration date: 2004-09-08."
        ],
        "expected":{"seller_name":("రమేష్ రావు",1),"buyer_name":("లక్ష్మి రావు",1),"survey_number":("142/2B",2),
                    "property_extent":("240 square yards",2),"registration_number":("875/2004",2),
                    "registration_date":("2004-09-08",2)},
        "absent":["prior_registration_number","released_mortgage_number","mortgagor_name","mortgagee_name"]
    },
    {
        "id":"encumbrance_ledger",
        "type":"ENCUMBRANCE_CERTIFICATE",
        "pages":[
            "FICTIONAL Encumbrance certificate. Survey number: 142/2B. Search period: 1996-01-01 to 2026-12-23.\n"
            "Serial | Registration | Date | Nature | Executant | Claimant | Extent\n"
            "1 | 101/1996 | 1996-02-12 | Sale | Anand Rao | Ramesh Rao | 240 square yards\n"
            "2 | 875/2004 | 2004-09-08 | Gift | Ramesh Rao | Lakshmi Rao | 240 square yards",
            "Encumbrance certificate (continued).\n"
            "3 | 451/2018 | 2018-03-10 | Mortgage | Lakshmi Rao | Example Bank | 240 square yards\n"
            "4 | 190/2022 | 2022-02-15 | Release | Example Bank | Lakshmi Rao | 240 square yards | Related mortgage 451/2018."
        ],
        "expected":{"survey_number":("142/2B",1),"ec_period_from":("1996-01-01",1),"ec_period_to":("2026-12-23",1)},
        "absent":["seller_name","buyer_name","mortgagor_name","mortgagee_name","registration_number","registration_date"],
        "rows":[
            ("101/1996","1996-02-12","Sale","Anand Rao","Ramesh Rao","240 square yards",1),
            ("875/2004","2004-09-08","Gift","Ramesh Rao","Lakshmi Rao","240 square yards",1),
            ("451/2018","2018-03-10","Mortgage","Lakshmi Rao","Example Bank","240 square yards",2),
            ("190/2022","2022-02-15","Release","Example Bank","Lakshmi Rao","240 square yards",2)]
    }
]
ROW_KEYS=("document_number","date","nature","executant","claimant","extent","page")

def norm(s):
    return " ".join(unicodedata.normalize("NFKC",str(s or "")).casefold().split())

def literal(pages,value,page):
    return type(page) is int and 1<=page<=len(pages) and bool(norm(value)) and norm(value) in norm(pages[page-1])

def evaluate(case,extract):
    fields=extract.get("fields",{})
    if not isinstance(fields,dict): fields={}
    accepted={k:v for k,v in fields.items() if isinstance(v,dict) and literal(case["pages"],v.get("value"),v.get("page"))}
    good=[]; misses=[]; wrong=[]; rejected=[]
    for k,(v,p) in case["expected"].items():
        item=accepted.get(k)
        if item and norm(item.get("value"))==norm(v) and item.get("page")==p:good.append(k)
        elif item:wrong.append(k)
        else:misses.append(k)
    for k,v in fields.items():
        if k not in accepted and isinstance(v,dict) and norm(v.get("value")):rejected.append(k)
    invented=[k for k in case["absent"] if isinstance(fields.get(k),dict) and norm(fields[k].get("value"))]
    rows=extract.get("transactions",[])
    if not isinstance(rows,list):rows=[]
    row_good=0
    expected_rows=case.get("rows",[])
    for target in expected_rows:
        if any(isinstance(row,dict) and all(norm(row.get(k))==norm(v) for k,v in zip(ROW_KEYS,target)) for row in rows):
            row_good+=1
    return {"type_correct":extract.get("type")==case["type"],"fields_correct":len(good),
            "fields_expected":len(case["expected"]),"missing_fields":misses,"wrong_fields":wrong,
            "unsupported_fields":invented,"literal_rejected_fields":rejected,
            "ec_rows_returned":len(rows),"ec_rows_correct":row_good,"ec_rows_expected":len(expected_rows)}

def available_models():
    req=Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
                headers={"x-goog-api-key":os.environ.get("GEMINI_API_KEY","")})
    with urlopen(req,timeout=20) as res:
        data=json.loads(res.read(400_000))
    return [m["name"].removeprefix("models/") for m in data.get("models",[])
            if "generateContent" in m.get("supportedGenerationMethods",[]) and m.get("name")]

def run():
    try:
        print("INSTALEGO_BENCHMARK start cases=3 synthetic_only",flush=True)
        if os.environ.get("INSTALEGO_BENCHMARK_DISCOVER") == "1":
            try:
                names=available_models()
            except HTTPError as e:
                print("INSTALEGO_BENCHMARK model_discovery HTTP "+str(e.code),flush=True)
                print("INSTALEGO_BENCHMARK finished",flush=True)
                return
            print("INSTALEGO_BENCHMARK model_catalog "+json.dumps(names),flush=True)
            # Discovery only. Availability is not evidence of free-tier eligibility.
            print("INSTALEGO_BENCHMARK finished",flush=True)
            return
        for n,case in enumerate(CASES):
            if n:time.sleep(4.3)
            start=time.monotonic()
            status,result=gemini({"consent":True,"access_code":os.environ.get("INSTALEGO_ACCESS_CODE",""),"pages":case["pages"]})
            data={"case":case["id"],"http_status":status,"seconds":round(time.monotonic()-start,2)}
            if status==200:
                data.update({"model":result["model"],**evaluate(case,result["extraction"])})
            else:
                # The adapter only returns sanitized provider error messages.
                data["error"]=result.get("error","Extraction failed")
            print("INSTALEGO_BENCHMARK "+json.dumps(data,ensure_ascii=False),flush=True)
            if status!=200:break
        print("INSTALEGO_BENCHMARK finished",flush=True)
    except Exception as e:
        print("INSTALEGO_BENCHMARK failed "+type(e).__name__,flush=True)
