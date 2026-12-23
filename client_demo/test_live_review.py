import json
import os
from unittest import TestCase
from unittest.mock import patch
from client_demo.live_review import review,gemini
from client_demo.test_server import DemoTest
from urllib.request import Request,urlopen
from urllib.error import HTTPError

def sample():
    return {"claimant":"Fictional Buyer","documents":[{"name":"sample.pdf","type":"SALE_DEED","page_count":1,"readable":True,"fields":{
        "survey_number":{"value":"142/2B","page":1},"property_extent":{"value":"240 square yards","page":1},
        "registration_number":{"value":"123/2025","page":1},"registration_date":{"value":"2025-01-01","page":1},
        "seller_name":{"value":"Fictional Seller","page":1},"buyer_name":{"value":"Fictional Buyer","page":1}},"transactions":[]}]}

class ReviewTest(TestCase):
    def test_report(self):
        report=review(sample())
        self.assertEqual(report["status"],"ADVOCATE_REVIEW_REQUIRED")
        self.assertEqual(report["instrument_timeline"][0]["number"],"123/2025")
    def test_invalid_page(self):
        data=sample();data["documents"][0]["fields"]["seller_name"]["page"]=2
        with self.assertRaises(ValueError):review(data)
    def test_consent(self):
        with self.assertRaises(ValueError):gemini({"consent":False})
    def test_missing_key(self):
        with patch.dict(os.environ,{"GEMINI_API_KEY":"","INSTALEGO_ACCESS_CODE":""}):
            self.assertEqual(gemini({"consent":True})[0],503)
    def test_wrong_code(self):
        with patch.dict(os.environ,{"GEMINI_API_KEY":"test","INSTALEGO_ACCESS_CODE":"test-code"}):
            self.assertEqual(gemini({"consent":True,"access_code":"wrong"})[0],403)
