# Engineering Intelligence Dashboard

A read-only, static workspace for public engineering evidence and content drafts. The **Written content** area is designed as a small content studio: select a draft, review its source-backed claims, then copy or export a clean standalone version.

## Build

From the repository root, with the ingestion-state branch materialized as `data/ingestion`:

```bash
python dashboard/build_dashboard.py --repository-config config/repositories.json --state-dir data/ingestion --output-dir dashboard-site
```

## Serve locally

```bash
python -m http.server 8000 --directory dashboard-site
```

Open http://localhost:8000. The dashboard uses `fetch()` and therefore needs an HTTP server.

## Share a content draft

1. Open **Written content** and select a draft.
2. Read the formatted preview and its claim/evidence references.
3. Choose one of the export actions:
   - **Copy text** — copy the Markdown source for an editor or social platform.
   - **Download Markdown** — save an editable `.md` file.
   - **Download shareable HTML** — save a standalone, styled HTML document that can be opened or shared as a file.
   - **Print / Save PDF** — open a print-friendly document; choose Save as PDF in the browser print dialog.
4. Review technical meaning, source links, employer/customer confidentiality, and tone before sharing externally.

Exports are local browser actions. They do not upload content, post to social platforms, or change approval state. The exported HTML includes a draft/review disclaimer. A download or copy is not an approval.

## Privacy and authority

- Only enabled public repositories in `config/repositories.json` are included.
- Private repositories and unlinked records are excluded.
- The generated snapshot embeds public-source draft text for preview. Treat it as a shareable draft, not an approved publication.
- No credentials are embedded in the site.
- The dashboard is read-only. It cannot approve, publish, schedule, merge, or write to GitHub.
- Approval is performed separately through the authenticated GitHub Actions workflow.
- Media binaries remain in the separate media artifact; the dashboard displays media metadata.

## Limitations

This is a generated snapshot, not a live database. The preview renderer supports common Markdown headings, paragraphs, lists, blockquotes, and dividers; complex Markdown extensions may display more simply. Source references and claims should be checked manually before external use.
