# Evidence-governed engineering content pipeline

**Inspected baseline:** [`main` at `118952db276c95641e7400d1c7ce211c9b3d9901`](https://github.com/Hrithikesh-Computer/github-research-visibility/commit/118952db276c95641e7400d1c7ce211c9b3d9901).

## Scope

This is a single-owner engineering intelligence workspace. Its architecture begins with GitHub Actions orchestration and versioned contracts. It collects configured public repository activity, normalizes events, captures evidence, analyzes changes, builds knowledge snapshots, and produces review-only portfolio/content drafts. The architecture explicitly does not introduce a hosted service, database, broker, or agent framework without a measured requirement.

## Data and authority flow

```mermaid
flowchart LR
  A[Configured public repositories] --> B[Ingestion and normalization]
  B --> C[Evidence records]
  C --> D[Engineering change analysis]
  D --> E[Knowledge snapshots]
  E --> F[Portfolio and content drafts]
  F --> G[Exact-revision human review]
  G --> H[Approved export / manual publishing]
```

This follows `docs/architecture/system-overview.md`. The approval manager is not a publishing agent. The README says generated content/media remain drafts until a human records approval for the exact revision and evidence set.

## Approval contract

`docs/runbooks/human-approval.md` documents the allowed transitions:
- `draft -> in_review`
- `in_review -> approved` or `rejected`
- `rejected -> in_review`
- `approved -> revoked`

Approval is bound to asset ID, revision, and evidence IDs. Stale revisions or evidence mismatches fail closed. The workflow uses the authenticated GitHub actor; a generator cannot approve its own output. The current documented workflow writes approval ledgers to the private state repository; it does not publish or schedule content.

`tests/test_approval_manager.py` verifies review-before-approval and separate media approval. `tests/test_durable_handoff_queue.py` exercises handoff identity, TTL, retry lineage, and consumer/producer contract setup. The architecture describes `engineering_handoff.v2` as expiring, payload-hash-validated records with source-state lineage and retry identity, stored in encrypted private-state artifacts. It is not an exactly-once queue.

## Failure modes and non-goals

- Stale asset revision or changed evidence set: approval fails closed.
- Expired handoff or invalid payload lineage: consumer must reject rather than infer validity.
- Private-state credential or encryption setup failure: stop the workflow; do not copy private state into public artifacts.
- Repository activity: evidence of a change, not proof of correctness, deployment, impact, or performance.
- No publishing agent, auto-approval, or automatic social scheduling exists in the documented architecture.

## Verification

The human-approval runbook lists:

```sh
python -m py_compile scripts/manage_approvals.py
python -m unittest discover -s tests -v
```

For a real review, preserve the exact asset revision, evidence IDs, approval event, workflow run URL, and commit SHA. No new live run is asserted by this note.

## Open measurements

Ingestion freshness, failure/recovery duration, handoff expiry frequency, and content-review turnaround: `PENDING_MEASUREMENT`.

## Proof anchors

- `docs/architecture/system-overview.md`
- `docs/runbooks/human-approval.md`
- `docs/decisions/0001-evidence-first-human-authority.md`
- `tests/test_approval_manager.py`
- `tests/test_durable_handoff_queue.py`


---

## Editorial provenance

This note is part of the Ritikesh Nimje engineering portfolio. It documents inspected repository artifacts; implementation authorship and third-party attribution remain governed by Git history and the repository's `LICENSE`/`NOTICE` files. The writing convention is consistent across projects: shipped behavior, failure boundary, verification, and open evidence.
