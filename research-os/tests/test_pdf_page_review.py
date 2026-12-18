import hashlib
import tempfile
import unittest
from pathlib import Path

from research_os.engine.pdf_page_review import PDFPageReviewError, render_review_pages

SOURCE_ID = "src-0123456789abcdef01234567"


class PDFPageReviewTests(unittest.TestCase):
    def test_rejects_missing_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(PDFPageReviewError, "does not exist"):
                render_review_pages(Path(tmp) / "missing.pdf", tmp, SOURCE_ID, "a" * 64, [1])

    def test_rejects_checksum_mismatch_before_pdf_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4 test")
            with self.assertRaisesRegex(PDFPageReviewError, "checksum"):
                render_review_pages(pdf, tmp, SOURCE_ID, hashlib.sha256(b"other").hexdigest(), [1])

    def test_rejects_invalid_page_and_duplicate_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4 test")
            digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
            with self.assertRaises(PDFPageReviewError):
                render_review_pages(pdf, tmp, SOURCE_ID, digest, [0])
            with self.assertRaises(PDFPageReviewError):
                render_review_pages(pdf, tmp, SOURCE_ID, digest, [1, 1])

    def test_rejects_excessive_dpi(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "sample.pdf"
            pdf.write_bytes(b"%PDF-1.4 test")
            digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
            with self.assertRaises(PDFPageReviewError):
                render_review_pages(pdf, tmp, SOURCE_ID, digest, [1], dpi=900)


if __name__ == "__main__":
    unittest.main()
