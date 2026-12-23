"""Run with python -m unittest client_demo.test_server -v."""
import json
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen, Request
import unittest
from client_demo.server import CASES, Handler, opinion

class DemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.thread = Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
    def test_health(self):
        with urlopen(self.url+"/health") as res:
            self.assertEqual(json.load(res)["mode"],"synthetic_demo")
    def test_all_cases(self):
        for key in CASES:
            with self.subTest(case=key):
                with urlopen(self.url+"/api/opinion?case="+key) as res:
                    result=json.load(res)
                    self.assertTrue(result["demo"])
                    self.assertEqual(result["report"]["status"],"ADVOCATE_REVIEW_REQUIRED")
                    self.assertEqual(bool(result["report"]["findings"]),key!="consistent")
                with urlopen(self.url+"/?case="+key) as res:
                    self.assertIn(b"SYNTHETIC DEMO",res.read())
    def test_download(self):
        with urlopen(self.url+"/draft?case=survey_mismatch") as res:
            self.assertIn("attachment",res.headers["Content-Disposition"])
            body=res.read()
            self.assertIn(b"FICTIONAL DEMONSTRATION",body)
            self.assertIn(b"PROPERTY_IDENTITY_MISMATCH",body)
    def test_invalid_case_and_post(self):
        for request, status in ((self.url+"/?case=invalid",400),
                                (Request(self.url+"/",data=b"private",method="POST"),405)):
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            self.assertEqual(error.exception.code,status)

if __name__=="__main__":
    unittest.main()
