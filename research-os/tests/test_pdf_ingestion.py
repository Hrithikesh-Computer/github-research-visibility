import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).parents[1] / "engine"
sys.path.insert(0, str(ENGINE_DIR))
SPEC = importlib.util.spec_from_file_location("research_engine", ENGINE_DIR / "research_engine.py")
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)
PDF_SPEC = importlib.util.spec_from_file_location("pdf_ingestion", ENGINE_DIR / "pdf_ingestion.py")
pdf = importlib.util.module_from_spec(PDF_SPEC)
PDF_SPEC.loader.exec_module(pdf)


class PDFIngestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import pymupdf
        except ImportError:
            raise unittest.SkipTest("Install research-os/requirements-research.txt for PDF tests")
        cls.pymupdf = pymupdf

    def make_pdf(self, pages):
        doc = self.pymupdf.open()
        for text in pages:
            page = doc.new_page()
            page.insert_text((72, 72), text)
        data = doc.tobytes()
        doc.close()
        return data

    def test_extract_pages_preserves_page_numbers_and_hashes(self):
        raw = self.make_pdf([
            "We propose a retrieval system that improves answer quality under fixed compute.",
            "We demonstrate that the method reduces retrieval cost on the test set.",
        ])
        info, pages = pdf.extract_pdf_pages(raw)
        self.assertEqual(info["page_count"], 2)
        self.assertEqual([x["page_number"] for x in pages], [1, 2])
        for row in pages:
            self.assertEqual(row["text_sha256"], hashlib.sha256(row["text"].encode()).hexdigest())

    def test_ingestion_writes_pdf_pages_and_claims_with_page_locators(self):
        raw = self.make_pdf([
            "We propose a retrieval system that improves answer quality under fixed compute.",
            "We demonstrate that the method reduces retrieval cost on the test set.",
        ])
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            result = pdf.ingest_pdf_bytes({
                "title": "Test Paper", "url": "https://arxiv.org/abs/1234.5678",
                "pdf_url": "https://arxiv.org/pdf/1234.5678.pdf",
                "arxiv_id": "1234.5678", "source_type": "paper",
            }, raw, "R-pdf-test", store)
            self.assertEqual(result["page_count"], 2)
            pages = engine.readl(store / "pages.jsonl")
            claims = engine.readl(store / "claims.jsonl")
            self.assertEqual(len(pages), 2)
            self.assertTrue(any(x["evidence"]["source_locator"].startswith("pdf-page-1:") for x in claims))
            self.assertTrue(all(x["review_status"] == "needs_review" for x in claims))
            self.assertTrue((store / result["pdf_path"]).is_file())

    def test_pdf_snapshot_tampering_blocks_acceptance(self):
        raw = self.make_pdf([
            "We propose a retrieval system that improves answer quality under fixed compute."
        ])
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            pdf.ingest_pdf_bytes({
                "title": "Test Paper", "url": "https://arxiv.org/abs/1234.5678",
                "arxiv_id": "1234.5678",
            }, raw, "R-pdf-test", store)
            claim = engine.readl(store / "claims.jsonl")[0]
            source = engine.readl(store / "sources.jsonl")[0]
            page = engine.readl(store / "pages.jsonl")[0]
            claim.update({
                "review_status": "supported", "reviewer": "reviewer",
                "reviewed_at": "2026-12-18T00:00:00Z", "review_notes": "Reviewed against source.",
            })
            engine.writel(store / "claims.jsonl", [claim])
            pdf_path = store / source["snapshot_path"]
            pdf_path.write_bytes(b"%PDF-1.7 tampered")
            result = engine.validate_pdf_evidence(
                claim, store, {source["source_id"]: source},
                {(page["source_id"], page["document_sha256"], page["page_number"]): page},
            )
            self.assertTrue(any(x["code"] == "pdf_checksum_mismatch" for x in result))

    def test_download_rejects_non_https_and_unapproved_hosts(self):
        with self.assertRaises(pdf.PDFIngestionError):
            pdf.download_pdf("http://arxiv.org/pdf/1234.5678.pdf")
        with self.assertRaises(pdf.PDFIngestionError):
            pdf.download_pdf("https://example.com/paper.pdf")

    def test_invalid_pdf_signature_rejected(self):
        with self.assertRaises(pdf.PDFIngestionError):
            pdf.extract_pdf_pages(b"not a pdf")


if __name__ == "__main__":
    unittest.main()
