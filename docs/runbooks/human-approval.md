# Human approval workflow

A reviewer manually dispatches the GitHub Actions workflow. GitHub supplies the authenticated actor identity; repository write permission is required. The reviewer cannot be specified as arbitrary text. Generators cannot invoke this workflow or approve their own output.

Content decisions are bound to asset_id, asset_revision and evidence_ids from content_assets.jsonl. Media decisions are bound to media_id, source_content_revision and evidence_ids from media_manifest.jsonl.

Allowed transitions:
- draft -> in_review
- in_review -> approved
- in_review -> rejected
- rejected -> in_review
- approved -> revoked

Approval cannot be applied directly from draft. Stale revisions and evidence mismatches fail closed.

The current state is projected into content_approvals.jsonl or media_approvals.jsonl. Every accepted transition appends an approval_events.jsonl record with reviewer, timestamp, revision, evidence IDs, previous/new state and notes. The workflow checks out trusted code from main and writes only approval ledgers to ingestion-state. No publish/schedule actions exist.

To use: Actions -> Human approval workflow -> Run workflow. Supply the exact ID and revision from the manifest. Choose start_review before approve. Reject requires edits and a new content revision; revoke withdraws an existing approval.

Local validation:
    python -m py_compile scripts/manage_approvals.py
    python -m unittest discover -s tests -v
