#!/usr/bin/env python3
"""Download and extract public research PDFs with page-level provenance.

Text is untrusted source material. Extraction produces review candidates only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from . import research_engine as engine
except ImportError:
    import research_engine as engine

DEFAULT_ALLOWED_HOSTS = {
    "arxiv.org", "export.arxiv.org", "openreview.net",
    "aclanthology.org", "proceedings.iclr.cc",
    "proceedings.mlr.press", "proceedings.neurips.cc",
}
MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_PAGES = 500
MAX_PAGE_CHARS = 250_000
MAX_TOTAL_TEXT_CHARS = 20_000_000


class PDFIngestionError(engine.ResearchEngineError):
    pass


class RestrictedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: set[str]):
        super().__init__()
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlsplit(absolute)
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in self.allowed_hosts:
            raise PDFIngestionError("PDF redirect target is outside the HTTPS host allowlist")
        return super().redirect_request(req, fp, code, msg, headers, absolute)


def download_pdf(url: str, allowed_hosts: set[str] | None = None,
                 max_bytes: int = MAX_PDF_BYTES, timeout: int = 45) -> bytes:
    allowed = {x.lower() for x in (allowed_hosts or DEFAULT_ALLOWED_HOSTS)}
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise PDFIngestionError("PDF URL must be an HTTPS URL without embedded credentials")
    if parsed.hostname.lower() not in allowed:
        raise PDFIngestionError("PDF host is not allowlisted; add it explicitly with --allow-host")
    opener = urllib.request.build_opener(RestrictedRedirectHandler(allowed))
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "ResearchOS/1.0 (public research PDF ingestion)", "Accept": "application/pdf"},
        method="GET",
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > max_bytes:
                raise PDFIngestionError("PDF exceeds the configured download size limit")
            data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise PDFIngestionError("PDF exceeds the configured download size limit")
    except urllib.error.HTTPError as exc:
        raise PDFIngestionError(f"PDF download failed with HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise PDFIngestionError(f"PDF download failed: {exc.reason}") from exc
    if b"%PDF-" not in data[:1024]:
        raise PDFIngestionError("Downloaded content does not have a PDF signature")
    return data


def extract_pdf_pages(pdf_bytes: bytes, max_pages: int = MAX_PAGES) -> tuple[dict, list[dict]]:
    if not pdf_bytes or b"%PDF-" not in pdf_bytes[:1024]:
        raise PDFIngestionError("Input does not have a PDF signature")
    try:
        import pymupdf
    except ImportError as exc:
        raise PDFIngestionError(
            "PDF extraction requires the optional research dependencies: "
            "python -m pip install -r research-os/requirements-research.txt"
        ) from exc

    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PDFIngestionError(f"Could not open PDF: {type(exc).__name__}") from exc

    try:
        if document.is_encrypted:
            raise PDFIngestionError("Encrypted PDFs are not supported")
        page_count = document.page_count
        if page_count < 1 or page_count > max_pages:
            raise PDFIngestionError(f"PDF page count must be between 1 and {max_pages}")
        metadata = document.metadata or {}
        pages = []
        total_chars = 0
        for index in range(page_count):
            page = document.load_page(index)
            try:
                text = page.get_text("text", sort=True)
            except TypeError:
                text = page.get_text("text")
            text = " ".join(text.replace("\x00", " ").split())
            if len(text) > MAX_PAGE_CHARS:
                text = text[:MAX_PAGE_CHARS]
                truncated = True
            else:
                truncated = False
            total_chars += len(text)
            if total_chars > MAX_TOTAL_TEXT_CHARS:
                raise PDFIngestionError("Extracted PDF text exceeds the configured total text limit")
            label = None
            try:
                label = page.get_label()
            except Exception:
                label = None
            pages.append({
                "page_number": index + 1,
                "page_label": label or None,
                "text": text,
                "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "character_count": len(text),
                "extraction_status": "truncated" if truncated else ("text" if text else "no_text"),
            })
        return {
            "page_count": page_count,
            "metadata": {
                "title": metadata.get("title") or None,
                "author": metadata.get("author") or None,
                "subject": metadata.get("subject") or None,
                "creation_date": metadata.get("creationDate") or None,
            },
            "text_page_count": sum(1 for page in pages if page["text"]),
            "empty_page_numbers": [page["page_number"] for page in pages if not page["text"]],
        }, pages
    finally:
        document.close()


def _safe_pdf_path(store: Path, source_id: str, pdf_sha256: str) -> Path:
    if not re.fullmatch(r"src-[a-f0-9]{24}", source_id):
        raise PDFIngestionError("Invalid source ID")
    if not re.fullmatch(r"[a-f0-9]{64}", pdf_sha256):
        raise PDFIngestionError("Invalid PDF digest")
    return Path("snapshots") / source_id / (pdf_sha256 + ".pdf")


def ingest_pdf_bytes(
    source_meta: dict,
    pdf_bytes: bytes,
    research_id: str,
    store: Path,
) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}", research_id):
        raise PDFIngestionError("research_id must be 2–64 safe filename characters")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise PDFIngestionError("PDF exceeds the configured download size limit")

    pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()
    pdf_info, extracted_pages = extract_pdf_pages(pdf_bytes)
    source = dict(source_meta)
    source.setdefault("source_type", "paper")
    source.setdefault("url", source.get("pdf_url"))
    if not source.get("url"):
        raise PDFIngestionError("source_meta must contain a canonical paper URL")
    source["source_id"] = engine.source_id(source)
    source_id = source["source_id"]
    rel_path = _safe_pdf_path(store, source_id, pdf_sha)
    absolute_pdf = store / rel_path

    sources_path = store / "sources.jsonl"
    pages_path = store / "pages.jsonl"
    claims_path = store / "claims.jsonl"
    sources = engine.readl(sources_path)
    pages_ledger = engine.readl(pages_path)
    claims = engine.readl(claims_path)

    source_rows = {row.get("source_id"): row for row in sources}
    current = source_rows.get(source_id, {
        "source_id": source_id,
        "source_type": "paper",
        "title": source.get("title"),
        "url": source["url"],
        "doi": source.get("doi"),
        "arxiv_id": source.get("arxiv_id"),
        "authors": source.get("authors", []),
        "published_at": source.get("published_at"),
        "research_ids": [],
        "snapshot_versions": [],
    })
    if research_id not in current.setdefault("research_ids", []):
        current["research_ids"].append(research_id)

    version_rows = current.setdefault("snapshot_versions", [])
    version = next((row for row in version_rows if row.get("sha256") == pdf_sha), None)
    if not absolute_pdf.exists():
        engine.atomic_write(absolute_pdf, pdf_bytes)
    if version is None:
        version = {
            "sha256": pdf_sha,
            "snapshot_path": rel_path.as_posix(),
            "retrieved_at": engine.now(),
            "page_count": pdf_info["page_count"],
        }
        version_rows.append(version)
    current.update({
        "pdf_url": source.get("pdf_url") or source.get("url"),
        "snapshot_path": rel_path.as_posix(),
        "snapshot_sha256": pdf_sha,
        "page_count": pdf_info["page_count"],
        "pdf_metadata": pdf_info["metadata"],
        "text_page_count": pdf_info["text_page_count"],
        "empty_page_numbers": pdf_info["empty_page_numbers"],
        "retrieved_at": engine.now(),
        "extraction_engine": "PyMuPDF",
    })
    source_rows[source_id] = current

    existing_pages = {
        (row.get("source_id"), row.get("document_sha256"), row.get("page_number"))
        for row in pages_ledger
    }
    added_pages = 0
    added_claims = 0
    claim_ids = {row.get("claim_id") for row in claims}
    for page in extracted_pages:
        page_key = (source_id, pdf_sha, page["page_number"])
        if page_key not in existing_pages:
            pages_ledger.append({
                "page_id": "pg-" + engine.digest("|".join(map(str, page_key))),
                "source_id": source_id,
                "document_sha256": pdf_sha,
                "pdf_path": rel_path.as_posix(),
                **page,
            })
            existing_pages.add(page_key)
            added_pages += 1
        if page["text"]:
            locator_prefix = "pdf-page-" + str(page["page_number"])
            candidates = engine.extract_claims(current, page["text"], research_id, locator_prefix=locator_prefix)
            for candidate in candidates:
                evidence = candidate["evidence"]
                evidence.update({
                    "page_number": page["page_number"],
                    "document_sha256": pdf_sha,
                    "page_text_sha256": page["text_sha256"],
                    "pdf_path": rel_path.as_posix(),
                })
                if candidate["claim_id"] not in claim_ids:
                    claims.append(candidate)
                    claim_ids.add(candidate["claim_id"])
                    added_claims += 1

    engine.writel(sources_path, list(source_rows.values()))
    engine.writel(pages_path, pages_ledger)
    engine.writel(claims_path, claims)

    run = {
        "run_id": "pdf-" + engine.digest(research_id + "|" + source_id + "|" + pdf_sha),
        "research_id": research_id,
        "source_id": source_id,
        "status": "success",
        "document_sha256": pdf_sha,
        "pdf_path": rel_path.as_posix(),
        "page_count": pdf_info["page_count"],
        "text_page_count": pdf_info["text_page_count"],
        "empty_page_numbers": pdf_info["empty_page_numbers"],
        "added_pages": added_pages,
        "added_claim_candidates": added_claims,
        "completed_at": engine.now(),
        "approval_required": True,
        "publishing_enabled": False,
    }
    runs_path = store / "pdf_runs.jsonl"
    pdf_runs = engine.readl(runs_path)
    if not any(row.get("run_id") == run["run_id"] for row in pdf_runs):
        pdf_runs.append(run)
        engine.writel(runs_path, pdf_runs)
    engine.generate_report(research_id, source.get("title") or "Research review", store)
    return run


def validate_pdf_evidence(claim: dict, store: Path, sources: dict, pages: dict) -> list[dict]:
    evidence = claim.get("evidence") or {}
    if not evidence.get("page_number"):
        return []
    source = sources.get(evidence.get("source_id"))
    findings = []
    if not source:
        return [{"code": "pdf_source_missing", "claim_id": claim.get("claim_id")}]
    pdf_path = evidence.get("pdf_path") or ""
    candidate = (store / pdf_path).resolve()
    root = store.resolve()
    if root not in candidate.parents or not candidate.is_file():
        return [{"code": "pdf_snapshot_missing_or_unsafe", "claim_id": claim.get("claim_id")}]
    if hashlib.sha256(candidate.read_bytes()).hexdigest() != evidence.get("document_sha256"):
        findings.append({"code": "pdf_checksum_mismatch", "claim_id": claim.get("claim_id")})
        return findings
    page_key = (evidence.get("source_id"), evidence.get("document_sha256"), evidence.get("page_number"))
    page_record = pages.get(page_key)
    if not page_record:
        return [{"code": "pdf_page_record_missing", "claim_id": claim.get("claim_id")}]
    actual_page_hash = hashlib.sha256(page_record.get("text", "").encode("utf-8")).hexdigest()
    if actual_page_hash != evidence.get("page_text_sha256") or actual_page_hash != page_record.get("text_sha256"):
        findings.append({"code": "pdf_page_text_checksum_mismatch", "claim_id": claim.get("claim_id")})
        return findings
    normalized_claim = " ".join(claim.get("claim_text", "").split())
    normalized_page = " ".join(page_record.get("text", "").split())
    if not normalized_claim or normalized_claim not in normalized_page:
        findings.append({"code": "pdf_excerpt_not_found_on_page", "claim_id": claim.get("claim_id")})
    return findings


def _main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-url", required=True)
    parser.add_argument("--source-url", required=True, help="Canonical paper landing page, DOI URL, or arXiv abstract URL.")
    parser.add_argument("--research-id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--doi")
    parser.add_argument("--arxiv-id")
    parser.add_argument("--published-at")
    parser.add_argument("--author", action="append", default=[])
    parser.add_argument("--allow-host", action="append", default=[])
    parser.add_argument("--store", default="research-os/workspace")
    args = parser.parse_args(argv)
    try:
        allowed = set(DEFAULT_ALLOWED_HOSTS) | {host.lower() for host in args.allow_host}
        data = download_pdf(args.pdf_url, allowed_hosts=allowed)
        result = ingest_pdf_bytes({
            "title": args.title,
            "url": args.source_url,
            "pdf_url": args.pdf_url,
            "doi": args.doi,
            "arxiv_id": args.arxiv_id,
            "published_at": args.published_at,
            "authors": args.author,
            "source_type": "paper",
        }, data, args.research_id, Path(args.store))
        print(json.dumps(result, indent=2))
        return 0
    except (PDFIngestionError, OSError, ValueError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
