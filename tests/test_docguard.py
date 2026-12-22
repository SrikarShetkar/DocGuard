import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import fitz
from fastapi.testclient import TestClient
from docguard import DocGuardExtractor
from docguard.api import app
from docguard.dataset import generate_dataset
from docguard.document import read_document, DocumentError
from docguard.evaluate import evaluate
from docguard.schema import SchemaError

def schema(**props): return {"type":"object","properties":props}
def extract(text,spec,model=None): return DocGuardExtractor(model).extract(text.encode(),spec,filename="test.txt")
S=schema(total={"type":"number"},vendor={"type":"string"},paid={"type":"boolean"},invoice_date={"type":"string","format":"date"})
class Fake:
    def __init__(self,proposal): self.proposal=proposal
    def propose(self,doc,fields): return self.proposal
class TestCore(unittest.TestCase):
    def test_exact_and_missing(self):
        r=extract("Total: 1,250.50\nVendor: Cedar\nPaid: No",S)
        self.assertEqual(r["total"]["value"],1250.5); self.assertTrue(r["total"]["verified"])
        self.assertEqual(r["total"]["source"]["text"],"Total: 1,250.50")
        self.assertEqual(r["vendor"]["value"],"Cedar"); self.assertIs(r["paid"]["value"],False)
        self.assertIsNone(r["invoice_date"]["value"]); self.assertEqual(r["invoice_date"]["reason_code"],"evidence_absent")
    def test_conflict(self):
        r=extract("Total: 50\nTotal: 75",S)["total"];self.assertIsNone(r["value"]);self.assertEqual(r["reason_code"],"ambiguous_evidence")
    def test_explicit_null(self):
        self.assertEqual(extract("Vendor: Not provided",S)["vendor"]["reason_code"],"invalid_or_missing_value")
    def test_not_substring(self):
        self.assertIsNone(extract("Previous total: 50\nSubtotal: 25",S)["total"]["value"])
    def test_invalid_numeric(self):
        for val in ("1,2","$10","10 USD","approx. 10","NaN","1e9","10.123456789123456789"):
            with self.subTest(val=val):self.assertIsNone(extract("Total: "+val,S)["total"]["value"])
    def test_invalid_date(self):
        self.assertIsNone(extract("Invoice date: 2025-02-30",S)["invoice_date"]["value"])
    def test_alias(self):
        sp=schema(vendor={"type":"string","aliases":["Supplier"]})
        self.assertEqual(extract("Supplier: Cedar",sp)["vendor"]["value"],"Cedar")
    def test_repeated_same(self):
        self.assertTrue(extract("Total: 50\nTotal: 50.00",S)["total"]["verified"])
    def test_invalid_and_valid(self):
        self.assertEqual(extract("Total: 50\nTotal: N/A",S)["total"]["reason_code"],"ambiguous_evidence")
    def test_schema_errors(self):
        for s in ([],schema(items={"type":"array"}),schema(x={"type":"string","pattern":"x"}),schema(x={"type":"object"})):
            with self.subTest(s=s),self.assertRaises(SchemaError):extract("X: abc",s)
    def test_400_fields(self):
        s=schema(**{f"field_{i}":{"type":"integer"} for i in range(400)})
        r=extract("Field 399: 123",s)
        self.assertEqual(len(r),400);self.assertEqual(r["field_399"]["value"],123)
    def test_bad_file(self):
        with self.assertRaises(DocumentError):read_document(b"not pdf",filename="x.pdf")
    def test_model_wrong(self):
        proposals={"total":{"value":100.0,"page":1,"line":1,"quote":"Total: 50"}}
        self.assertEqual(extract("Total: 50",S,Fake(proposals))["total"]["reason_code"],"verification_failed")
    def test_model_wrong_quote(self):
        proposals={"total":{"value":50.0,"page":1,"line":1,"quote":"Total: 500"}}
        self.assertIsNone(extract("Total: 50",S,Fake(proposals))["total"]["value"])
    def test_model_correct(self):
        proposals={"total":{"value":50.0,"page":1,"line":1,"quote":"Total: 50"}}
        self.assertTrue(extract("Total: 50",S,Fake(proposals))["total"]["verified"])
    def test_model_abstain(self):
        self.assertEqual(extract("Total: 50",S,Fake({}))["total"]["reason_code"],"model_abstained")
    def test_model_cannot_override_conflict(self):
        proposals={"total":{"value":50.0,"page":1,"line":1,"quote":"Total: 50"}}
        self.assertEqual(extract("Total: 50\nTotal: 60",S,Fake(proposals))["total"]["reason_code"],"ambiguous_evidence")
    def test_pdf_coordinates(self):
        with fitz.open() as doc:
            page=doc.new_page();page.insert_text((50,80),"Vendor: Cedar");data=doc.tobytes()
        r=DocGuardExtractor().extract(data,S)["vendor"]
        self.assertTrue(r["verified"]);self.assertEqual(r["source"]["page"],1);self.assertEqual(len(r["source"]["bbox"]),4)
    def test_incomplete_pdf(self):
        with fitz.open() as doc:
            page=doc.new_page();page.insert_text((50,80),"Vendor: Cedar");doc.new_page();data=doc.tobytes()
        self.assertEqual(DocGuardExtractor().extract(data,S)["vendor"]["reason_code"],"incomplete_document")
    def test_empty_txt(self):
        self.assertEqual(extract(" ",S)["total"]["reason_code"],"unreadable_document")
    def test_pdf_ocr(self):
        import shutil
        if not shutil.which("tesseract"):self.skipTest("Tesseract unavailable")
        with fitz.open() as text_doc:
            p=text_doc.new_page(width=450,height=200);p.insert_text((30,70),"Vendor: Cedar",fontsize=24)
            pix=p.get_pixmap(matrix=fitz.Matrix(2,2))
            with fitz.open() as scan:
                target=scan.new_page(width=450,height=200);target.insert_image(target.rect,pixmap=pix);data=scan.tobytes()
        r=DocGuardExtractor(ocr=True).extract(data,S)["vendor"]
        self.assertTrue(r["verified"]);self.assertEqual(r["source"]["method"],"ocr");self.assertEqual(r["value"],"Cedar")
class TestAPI(unittest.TestCase):
    def setUp(self):self.client=TestClient(app)
    def test_home(self):self.assertEqual(self.client.get("/").status_code,200)
    def test_health(self):self.assertEqual(self.client.get("/api/health").json()["status"],"ok")
    def test_sample_and_run(self):
        sample=self.client.get("/api/sample").json()
        r=self.client.post("/api/extract",files={"document":(sample["filename"],sample["text"],"text/plain")},data={"schema":json.dumps(sample["schema"])})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()["summary"]["verified"],5);self.assertEqual(r.json()["summary"]["refused"],1)
    def test_hosted_capabilities_and_limits(self):
        with patch.dict("os.environ", {"DOCGUARD_HOSTED":"1"}):
            caps=self.client.get("/api/health").json()
            self.assertTrue(caps["hosted"]);self.assertFalse(caps["ocr_available"]);self.assertEqual(caps["max_upload_bytes"],4*1024*1024)
            r=self.client.post("/api/extract",files={"document":("x.txt","Vendor: Cedar")},data={"schema":json.dumps(S),"ocr":"true"});self.assertEqual(r.status_code,422)
            r=self.client.post("/api/extract",files={"document":("x.txt",b"a"*(4*1024*1024+1))},data={"schema":json.dumps(S)});self.assertEqual(r.status_code,413)
            r=self.client.post("/api/extract",files={"document":("x.txt","Vendor: Cedar")},data={"schema":json.dumps(S)});self.assertEqual(r.status_code,200);self.assertEqual(r.headers["cache-control"],"no-store")
    def test_pdf_only_automatic(self):
        sample=self.client.get("/api/sample/pdf")
        self.assertEqual(sample.status_code,200)
        self.assertEqual(sample.content[:5],b"%PDF-")
        r=self.client.post("/api/extract",files={"document":("sample.pdf",sample.content,"application/pdf")})
        self.assertEqual(r.status_code,200)
        report=r.json()
        self.assertEqual(report["schema_mode"],"automatic")
        self.assertEqual(report["summary"]["verified"],6)
        self.assertEqual(report["fields"]["invoice_id"]["value"],"INV-2027-001")
        self.assertEqual(report["fields"]["invoice_id"]["source"]["method"],"pdf_text")
        self.assertIsNotNone(report["fields"]["invoice_id"]["source"]["bbox"])
        self.assertNotIn("tax_id",report["fields"])
        self.assertIn("prior_tax_id",report["fields"])
    def test_template_refuses_absent_target(self):
        sample=self.client.get("/api/sample/pdf")
        r=self.client.post("/api/extract",files={"document":("sample.pdf",sample.content)},data={"template":"invoice"})
        self.assertEqual(r.status_code,200)
        fields=r.json()["fields"]
        self.assertIsNone(fields["tax_id"]["value"])
        self.assertEqual(fields["total"]["value"],1250.5)
        self.assertEqual(r.json()["summary"]["verified"],5)
        self.assertEqual(r.json()["summary"]["refused"],1)
    def test_plain_field_names_without_json(self):
        r=self.client.post("/api/extract",files={"document":("x.txt","ID: 00021\nVendor: Cedar")},data={"field_labels":"ID\nMissing field"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["fields"]["id"]["value"],"00021")
        self.assertIsNone(r.json()["fields"]["missing_field"]["value"])
    def test_automatic_conflicts(self):
        r=self.client.post("/api/extract",files={"document":("x.txt","Total: 50\nTotal: 60\nTax ID: N/A")})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["fields"]["total"]["reason_code"],"ambiguous_evidence")
        self.assertIsNone(r.json()["fields"]["tax_id"]["value"])
    def test_unstructured_pdf_still_returns_text(self):
        with fitz.open() as doc:
            p=doc.new_page();p.insert_text((50,80),"This report contains narrative text without named fields.");pdf=doc.tobytes()
        r=self.client.post("/api/extract",files={"document":("unstructured.pdf",pdf)})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["fields"],{})
        self.assertTrue(r.json()["source_lines"])
        self.assertTrue(r.json()["warnings"])
    def test_scan_reports_unreadable_without_ocr(self):
        with fitz.open() as doc:
            doc.new_page();pdf=doc.tobytes()
        r=self.client.post("/api/extract",files={"document":("scan.pdf",pdf)})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["fields"],{})
        self.assertTrue(any("no readable text" in w.lower() for w in r.json()["warnings"]))
    def test_conflicting_mode_inputs_rejected(self):
        r=self.client.post("/api/extract",files={"document":("x.txt","Vendor: Cedar")},data={"schema":json.dumps(S),"template":"invoice"})
        self.assertEqual(r.status_code,422)
    def test_bad_schema(self):
        r=self.client.post("/api/extract",files={"document":("x.txt","hello")},data={"schema":"{"});self.assertEqual(r.status_code,422)
    def test_bad_document(self):
        r=self.client.post("/api/extract",files={"document":("x.exe","hello")},data={"schema":json.dumps(S)});self.assertEqual(r.status_code,422)
class TestData(unittest.TestCase):
    def test_generator_evaluator(self):
        with tempfile.TemporaryDirectory() as root:
            generate_dataset(root,20,44)
            rows=[json.loads(x) for x in (Path(root)/"manifest.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows),20)
            self.assertEqual(len({r["id"] for r in rows}),20)
            result=evaluate(Path(root)/"manifest.jsonl","all")
            self.assertEqual(result["fields"],120);self.assertEqual(result["field_accuracy"],1.0);self.assertEqual(result["errors"],0)
            self.assertEqual(result["refusal_accuracy"],1.0)
    def test_refusal_metric_does_not_reward_errors(self):
        with tempfile.TemporaryDirectory() as root:
            generate_dataset(root,10)
            class Broken:
                def extract(self,*args):raise ValueError("failure")
            result=evaluate(Path(root)/"manifest.jsonl","all",Broken())
            self.assertEqual(result["field_accuracy"],0);self.assertEqual(result["refusal_accuracy"],0);self.assertEqual(result["errors"],10)
if __name__=="__main__":unittest.main()
