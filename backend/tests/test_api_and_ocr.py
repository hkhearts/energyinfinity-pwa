"""API, security validation, OCR extraction, and PDF report generation tests."""

import io
import unittest

from fastapi.testclient import TestClient
import fitz
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.services.bill_parser import parse_electricity_bill_text
from app.services.runtime_state import document_store

client = TestClient(app)


def _make_sample_png_bytes(text_lines: list[str] | None = None) -> bytes:
    img = Image.new("RGB", (1100, 720), color=(255, 255, 255))
    if text_lines:
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()
        y = 35
        for line in text_lines:
            draw.text((40, y), line, fill=(15, 23, 42), font=font)
            y += 42
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_sample_tangedco_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    lines = [
        "TANGEDCO (TNPDCL) ELECTRICITY BILL",
        "Consumer Name: Priya Sundaram",
        "Consumer No: 09-214-018-1042",
        "Service Address: 24 Anna Nagar East, Chennai",
        "Tariff Category: Domestic (LT-IA)",
        "Billing Period: Sep-Oct 2026",
        "Billing Days: 60",
        "Previous Reading: 14200",
        "Current Reading: 14920",
        "Units Consumed: 720 kWh",
        "Fixed Charges: Rs 0.00",
        "Energy Charges: Rs 3680.00",
        "Other Charges: Rs 120.00",
        "Total Bill Amount: Rs 3800.00",
        "Sanctioned Load: 4.0 kW",
    ]
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=12)
        y += 24
    return doc.tobytes()


class TestApiAndOcr(unittest.TestCase):
    def test_health_endpoint(self):
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_upload_rejects_unsupported_corrupted_and_malicious_files(self):
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("notes.txt", b"hello world", "text/plain")},
        )
        self.assertEqual(resp.status_code, 400)

        png_bytes = _make_sample_png_bytes()
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("fake.pdf", png_bytes, "application/pdf")},
        )
        self.assertEqual(resp.status_code, 400)

        resp = client.post(
            "/api/bill/upload",
            files={"file": ("broken.png", b"\x89PNG\r\n\x1a\nCORRUPT", "image/png")},
        )
        self.assertEqual(resp.status_code, 400)

        malicious_pdf = b"%PDF-1.4\n1 0 obj\n<< /JavaScript (app.alert(1)) >>\nendobj\n%%EOF"
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("malicious.pdf", malicious_pdf, "application/pdf")},
        )
        self.assertEqual(resp.status_code, 400)

    def test_upload_valid_image_formats(self):
        png_bytes = _make_sample_png_bytes()
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("bill.png", png_bytes, "image/png")},
        )
        self.assertEqual(resp.status_code, 200)
        document_store.delete(resp.json()["document_id"])

        img = Image.new("RGB", (400, 400), color=(240, 240, 240))
        jpg_buf = io.BytesIO()
        img.save(jpg_buf, format="JPEG")
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("bill.jpg", jpg_buf.getvalue(), "image/jpeg")},
        )
        self.assertEqual(resp.status_code, 200)
        document_store.delete(resp.json()["document_id"])

        webp_buf = io.BytesIO()
        img.save(webp_buf, format="WEBP")
        resp = client.post(
            "/api/bill/upload",
            files={"file": ("bill.webp", webp_buf.getvalue(), "image/webp")},
        )
        self.assertEqual(resp.status_code, 200)
        document_store.delete(resp.json()["document_id"])

    def test_image_ocr_on_rendered_tangedco_bill_png(self):
        # Render the TANGEDCO PDF as an image (no embedded PDF text) to exercise EasyOCR path
        pdf_bytes = _make_sample_tangedco_pdf_bytes()
        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            pix = doc.load_page(0).get_pixmap(dpi=200, alpha=False)
            png_bytes = pix.tobytes("png")

        up = client.post(
            "/api/bill/upload",
            files={"file": ("scanned_tangedco.png", png_bytes, "image/png")},
        )
        self.assertEqual(up.status_code, 200)
        doc_id = up.json()["document_id"]

        ocr = client.post("/api/bill/ocr", json={"document_id": doc_id})
        self.assertEqual(ocr.status_code, 200)
        ocr_json = ocr.json()
        self.assertIsNone(document_store.get(doc_id))
        self.assertIn(ocr_json["extraction_method"], ("rapidocr-image", "easyocr-image"))
        self.assertTrue(len(ocr_json["extracted_text"]) > 40)
        s = ocr_json["structured_data"]
        self.assertEqual(s["electricity_provider"], "TANGEDCO (TNPDCL)")
        self.assertEqual(s["units_consumed"], 720.0)
        self.assertEqual(s["total_bill_amount"], 3800.0)

    def test_rotated_two_column_tangedco_photo_ocr(self):
        doc = fitz.open()
        page = doc.new_page(width=620, height=440)
        left_col = [
            "TANGEDCO (TNPDCL)",
            "Consumer Name: Meenakshi Sundaram",
            "Service No: 09-312-004-7788",
            "Address: 18 Velachery Main Rd, Chennai",
            "Tariff Category: Domestic LT-IA",
            "Billing Period: Aug-Sep 2026",
            "Billing Days: 60",
        ]
        right_col = [
            "Previous Reading: 22100",
            "Current Reading: 22640",
            "Units Consumed: 540 kWh",
            "Fixed Charges: Rs 0.00",
            "Energy Charges: Rs 2410.00",
            "Total Bill Amount: Rs 2410.00",
            "Sanctioned Load: 3.5 kW",
        ]
        y = 50
        for l_txt, r_txt in zip(left_col, right_col):
            page.insert_text((36, y), l_txt, fontsize=11)
            page.insert_text((350, y), r_txt, fontsize=11)
            y += 28

        pix = doc[0].get_pixmap(dpi=160, alpha=False)
        rotated = Image.open(io.BytesIO(pix.tobytes("png"))).rotate(4.5, expand=True, fillcolor=(238, 238, 234))
        buf = io.BytesIO()
        rotated.save(buf, format="PNG")

        up = client.post(
            "/api/bill/upload",
            files={"file": ("tilted_bill.png", buf.getvalue(), "image/png")},
        )
        self.assertEqual(up.status_code, 200)
        ocr = client.post("/api/bill/ocr", json={"document_id": up.json()["document_id"]})
        self.assertEqual(ocr.status_code, 200)
        s = ocr.json()["structured_data"]
        self.assertEqual(s["electricity_provider"], "TANGEDCO (TNPDCL)")
        self.assertEqual(s["consumer_name"], "Meenakshi Sundaram")
        self.assertEqual(s["consumer_number"], "09-312-004-7788")
        self.assertEqual(s["units_consumed"], 540.0)
        self.assertEqual(s["total_bill_amount"], 2410.0)
        self.assertEqual(s["sanctioned_load"], 3.5)
        self.assertEqual(s["billing_days"], 60)

    def test_thermal_receipt_table_and_date_range_ocr(self):
        # Simulate a narrow thermal receipt with slab tables, HP+KW load, date range, and arrears
        doc = fitz.open()
        page = doc.new_page(width=280, height=760)
        lines = [
            "BESCOM ELECTRICITY BILL",
            "Account ID: 1100157649",
            "Name and Address",
            "TH PETROLEUM CORP (LTD)",
            "MALLESWARAM, BANGALORE",
            "Tariff : LT2A2-N",
            "Sanct. Load : 0.00HP+10.00KW",
            "Billing Period: 01/07/13-01/09/13",
            "Pres. Rdg. : 6500",
            "Prev. Rdg. : 2400",
            "Consumption : 4100",
            "Fixed Charges (Unit, Rate, Amount)",
            ("18.60", "25.00", "465.00"),
            ("2.07", "15.00", "31.00"),
            "Energy Charges (Unit, Rate, Amount)",
            ("62.000", "2.40", "148.80"),
            ("144.667", "3.40", "491.87"),
            "Rebates, TOD charges : -103.33",
            "Others : 600.00",
            "Tax : 1272.08",
            "Current Bill Amt. : 23769.42",
            "Arrears : 5000.00",
            "Net Amt. Due : 29269.00",
        ]
        y = 30
        for item in lines:
            if isinstance(item, tuple):
                page.insert_text((20, y), item[0], fontsize=10)
                page.insert_text((110, y), item[1], fontsize=10)
                page.insert_text((195, y), item[2], fontsize=10)
            else:
                page.insert_text((16, y), item, fontsize=10)
            y += 26

        pix = doc[0].get_pixmap(dpi=150, alpha=False)
        up = client.post(
            "/api/bill/upload",
            files={"file": ("thermal_receipt.png", pix.tobytes("png"), "image/png")},
        )
        self.assertEqual(up.status_code, 200)
        ocr = client.post("/api/bill/ocr", json={"document_id": up.json()["document_id"]})
        self.assertEqual(ocr.status_code, 200)
        s = ocr.json()["structured_data"]
        self.assertEqual(s["electricity_provider"], "BESCOM")
        self.assertEqual(s["consumer_number"], "1100157649")
        self.assertEqual(s["sanctioned_load"], 10.0)
        self.assertEqual(s["billing_days"], 62)
        self.assertEqual(s["previous_reading"], 2400.0)
        self.assertEqual(s["current_reading"], 6500.0)
        self.assertEqual(s["units_consumed"], 4100.0)
        self.assertAlmostEqual(s["fixed_charges"], 496.0, delta=0.5)
        self.assertAlmostEqual(s["energy_charges"], 640.67, delta=0.5)
        self.assertAlmostEqual(s["total_bill_amount"], 23769.42, delta=0.5)

    def test_end_to_end_pdf_ocr_validate_estimate_boq_and_report(self):
        pdf_bytes = _make_sample_tangedco_pdf_bytes()
        up = client.post(
            "/api/bill/upload",
            files={"file": ("tangedco_bill.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(up.status_code, 200)
        doc_id = up.json()["document_id"]
        self.assertIsNotNone(document_store.get(doc_id))

        ocr = client.post("/api/bill/ocr", json={"document_id": doc_id})
        self.assertEqual(ocr.status_code, 200)
        ocr_json = ocr.json()
        self.assertIsNone(document_store.get(doc_id))

        s = ocr_json["structured_data"]
        self.assertEqual(s["electricity_provider"], "TANGEDCO (TNPDCL)")
        self.assertEqual(s["consumer_name"], "Priya Sundaram")
        self.assertEqual(s["consumer_number"], "09-214-018-1042")
        self.assertEqual(s["units_consumed"], 720.0)
        self.assertEqual(s["total_bill_amount"], 3800.0)
        self.assertEqual(s["billing_days"], 60)
        self.assertEqual(s["sanctioned_load"], 4.0)

        val = client.post("/api/bill/validate", json={"bill_data": s, "user_confirmed": True})
        self.assertEqual(val.status_code, 200)
        val_json = val.json()
        self.assertEqual(val_json["consumption_metrics"]["monthly_units_kwh"], 360.0)

        est = client.post(
            "/api/solar/estimate",
            json={
                "bill_data": val_json["validated_data"],
                "consumption_metrics": val_json["consumption_metrics"],
                "system_type": "on_grid",
            },
        )
        self.assertEqual(est.status_code, 200)
        est_json = est.json()
        self.assertEqual(len(est_json["estimates"]), 5)
        rec_kw = est_json["recommended_capacity_kw"]
        self.assertIn(rec_kw, (1, 2, 3, 4, 5))

        boq = client.post(
            "/api/solar/boq",
            json={"capacity_kw": rec_kw, "panel_wattage_wp": 550, "system_type": "on_grid"},
        )
        self.assertEqual(boq.status_code, 200)
        self.assertEqual(boq.json()["selected_capacity_kw"], rec_kw)

        rep = client.post(
            "/api/report/generate",
            json={
                "bill_data": val_json["validated_data"],
                "estimate": est_json,
                "selected_capacity_kw": rec_kw,
            },
        )
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(rep.headers["content-type"], "application/pdf")
        self.assertTrue(rep.content.startswith(b"%PDF-"))

        with fitz.open(stream=rep.content, filetype="pdf") as generated_pdf:
            self.assertGreaterEqual(generated_pdf.page_count, 1)
            full_text = "\n".join(page.get_text("text") for page in generated_pdf)
            self.assertIn("SolarIQ", full_text)
            self.assertIn("Priya Sundaram", full_text)
            self.assertIn("Bill of Quantities", full_text)

    def test_low_confidence_and_missing_values_trigger_confirmation(self):
        structured, field_conf, overall_conf, needs_confirm, warnings = parse_electricity_bill_text(
            raw_text="blurry receipt text without readable units or amount",
            mean_ocr_confidence=0.40,
        )
        self.assertIsNone(structured.units_consumed)
        self.assertIsNone(structured.total_bill_amount)
        self.assertTrue(needs_confirm)
        self.assertLess(overall_conf, 0.5)
        self.assertEqual(field_conf["units_consumed"].status, "missing")
        self.assertGreaterEqual(len(warnings), 2)


if __name__ == "__main__":
    unittest.main()
