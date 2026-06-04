import tempfile
import unittest
import base64
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ambitio.feedback import EditMemory, apply_rules
from ambitio.extract import extract_image_text, extract_pdf_text_from_bytes, find_tesseract_executable
from ambitio.pipeline import draft_from_payload, ingest_documents, ingest_text_documents, run_draft


class PipelineTests(unittest.TestCase):
    def test_ingest_and_draft_text_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            input_dir = base / "input"
            output_dir = base / "processed"
            input_dir.mkdir()
            (input_dir / "doc1.txt").write_text(
                "Notice of Demand\n\nDate: 12-03-2025\n\nTenant failed to pay rent for January and February.\n\nPayment promised by 20th.",
                encoding="utf-8",
            )
            ingest_documents(input_dir, output_dir)
            draft = run_draft(output_dir / "index.json", "Summarize the notice and payment status.")
            self.assertIn("## Supported facts", draft.markdown)
            self.assertIn("## Evidence log", draft.markdown)
            self.assertIn("[doc1:", draft.markdown)

    def test_edit_memory_applies_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            memory = EditMemory(base / "memory.jsonl")
            memory.add_edit(
                "memo style",
                "This memo is provisional.",
                "This memo is provisional and should be reviewed.",
            )
            memory.save()
            loaded = EditMemory(base / "memory.jsonl")
            updated = apply_rules("This memo is provisional.", loaded.rules)
            self.assertIn("should be reviewed", updated)

    def test_in_memory_documents_support_drafting(self):
        payload = ingest_text_documents(
            [
                {
                    "document_id": "memo_1",
                    "name": "memo_1",
                    "text": "NOTICE\n\nThe tenant has failed to pay rent. The outstanding amount is 72,000 INR.",
                    "source_path": "<ui:1>",
                },
                {
                    "document_id": "memo_2",
                    "name": "memo_2",
                    "text": "CASE NOTES\n\nA short internal memo is requested.",
                    "source_path": "<ui:2>",
                },
            ]
        )
        draft = draft_from_payload(payload, "Summarize the notice and payment status.")
        self.assertIn("## Supported facts", draft.markdown)
        self.assertIn("72,000 INR", draft.markdown)

    def test_base64_ingestion_path(self):
        content = base64.b64encode(b"NOTICE\n\nOutstanding amount noted in the file: 72,000 INR.").decode("ascii")
        payload = ingest_text_documents(
            [
                {
                    "document_id": "scan_1",
                    "name": "scan_1",
                    "content_base64": content,
                    "file_type": "txt",
                    "source_path": "<upload:1>",
                }
            ]
        )
        self.assertEqual(len(payload["documents"]), 1)
        self.assertIn("72,000 INR", payload["documents"][0]["raw_text"])

    def test_scanned_pdf_without_ocr_emits_warning(self):
        payload = ingest_text_documents(
            [
                {
                    "document_id": "scan_2",
                    "name": "scan_2",
                    "content_base64": base64.b64encode(b"").decode("ascii"),
                    "file_type": "pdf",
                    "source_path": "<upload:2>",
                }
            ]
        )
        document = payload["documents"][0]
        self.assertEqual(document["raw_text"], "")
        self.assertTrue(any("OCR backend" in warning for warning in document["warnings"]))

    def test_local_ocr_can_read_simple_image_and_pdf(self):
        if not find_tesseract_executable():
            self.skipTest("tesseract is not installed")

        font_candidates = [
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\segoeui.ttf"),
            Path(r"C:\Windows\Fonts\calibri.ttf"),
        ]
        font_path = next((path for path in font_candidates if path.exists()), None)
        if font_path is None:
            self.skipTest("no usable Windows font found")

        font = ImageFont.truetype(str(font_path), 48)
        image = Image.new("RGB", (1400, 400), "white")
        draw = ImageDraw.Draw(image)
        draw.text((60, 120), "NOTICE 72000 INR", fill="black", font=font)

        image_buffer = io.BytesIO()
        image.save(image_buffer, format="PNG")
        image_text = extract_image_text(image_buffer.getvalue())
        self.assertIn("NOTICE", image_text.upper())

        pdf_buffer = io.BytesIO()
        image.save(pdf_buffer, format="PDF")
        pdf_text = extract_pdf_text_from_bytes(pdf_buffer.getvalue(), source_name="generated.pdf")
        self.assertIn("NOTICE", pdf_text.upper())


if __name__ == "__main__":
    unittest.main()
