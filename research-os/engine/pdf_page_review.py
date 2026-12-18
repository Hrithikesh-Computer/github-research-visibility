"""Render selected source PDF pages for human benchmark-candidate review.

Rendered pages are review aids, not machine-verified benchmark evidence.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

MAX_REVIEW_PAGES = 40
DEFAULT_DPI = 144
MIN_DPI = 72
MAX_DPI = 240


class PDFPageReviewError(ValueError):
    pass


def _validate_source(source_id: str, pdf_sha256: str) -> None:
    if not re.fullmatch(r"src-[a-f0-9]{24}", source_id):
        raise PDFPageReviewError("Invalid source ID")
    if not re.fullmatch(r"[a-f0-9]{64}", pdf_sha256):
        raise PDFPageReviewError("Invalid PDF SHA-256")


def render_review_pages(
    pdf_path: str | Path,
    output_root: str | Path,
    source_id: str,
    pdf_sha256: str,
    page_numbers: list[int],
    candidates: list[dict[str, Any]] | None = None,
    dpi: int = DEFAULT_DPI,
) -> dict[str, Any]:
    """Render a bounded set of 1-based PDF pages and write a review manifest."""
    _validate_source(source_id, pdf_sha256)
    if not page_numbers or len(page_numbers) > MAX_REVIEW_PAGES:
        raise PDFPageReviewError(f"Select between 1 and {MAX_REVIEW_PAGES} pages")
    if any(isinstance(n, bool) or not isinstance(n, int) or n < 1 for n in page_numbers):
        raise PDFPageReviewError("Page numbers must be positive 1-based integers")
    if len(set(page_numbers)) != len(page_numbers):
        raise PDFPageReviewError("Duplicate page numbers are not allowed")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not MIN_DPI <= dpi <= MAX_DPI:
        raise PDFPageReviewError(f"DPI must be between {MIN_DPI} and {MAX_DPI}")

    source_path = Path(pdf_path)
    if not source_path.is_file():
        raise PDFPageReviewError("PDF snapshot does not exist")
    actual_sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
    if actual_sha != pdf_sha256:
        raise PDFPageReviewError("PDF snapshot checksum does not match the source manifest")

    try:
        import pymupdf
    except ImportError as exc:
        raise PDFPageReviewError("Install optional PDF dependencies to render review pages") from exc

    destination = Path(output_root) / "page-reviews" / source_id / pdf_sha256
    destination.mkdir(parents=True, exist_ok=True)
    rendered = []
    document = pymupdf.open(source_path)
    try:
        for number in sorted(page_numbers):
            if number > document.page_count:
                raise PDFPageReviewError(f"Page {number} exceeds PDF page count")
            page = document.load_page(number - 1)
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            image_bytes = pixmap.tobytes("png")
            filename = f"page-{number:04d}.png"
            target = destination / filename
            target.write_bytes(image_bytes)
            page_candidates = [
                {
                    "candidate_id": row.get("candidate_id"),
                    "line_number": row.get("line_number"),
                    "raw_row_text": row.get("raw_row_text"),
                    "metric_candidate": row.get("metric_candidate"),
                    "numeric_values": row.get("numeric_values"),
                    "review_status": row.get("review_status", "needs_review"),
                }
                for row in (candidates or [])
                if row.get("source_id") == source_id and row.get("page_number") == number
            ]
            rendered.append({
                "page_number": number,
                "image_path": target.relative_to(Path(output_root)).as_posix(),
                "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
                "width": pixmap.width,
                "height": pixmap.height,
                "candidate_count": len(page_candidates),
                "candidates": page_candidates,
                "review_status": "needs_review",
            })
    finally:
        document.close()

    manifest = {
        "source_id": source_id,
        "pdf_sha256": pdf_sha256,
        "renderer": "PyMuPDF",
        "dpi": dpi,
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "pages": rendered,
        "warning": "Rendered pages and extracted candidates are untrusted review material; human verification is required.",
    }
    manifest_path = destination / "review-manifest.json"
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(manifest_path)
    manifest["manifest_path"] = manifest_path.relative_to(Path(output_root)).as_posix()
    return manifest
