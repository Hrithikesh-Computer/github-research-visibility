# Verified decomposition findings

**Checked:** 2026-12-25 against current `main` workflow and script files. This supplements ADR-0002 and the repository ownership matrix. It is intentionally specific to the inspected implementation.

## Confirmed current workflow ownership and coupling

| Workflow | Current behavior | Decomposition implication |
|---|---|---|
| `persistent-ingestion.yml` | Reads `config/repositories.json`, restores private state, reconciles GitHub events, creates/verifies backup, runs integrity and recovery checks, writes the private state branch | Keep in core; it is the durable source-event boundary. |
| `engineering-knowledge.yml` | Checks out private state, runs `scripts/build_engineering_knowledge.py`, writes knowledge JSONL snapshots back to the shared state branch | Candidate for `engineering-knowledge`; input/output contract and state-write coordination required. |
| `weekly-content-production.yml` | Checks out private state and writes evidence-linked content drafts under `data/ingestion/content/` | Candidate for `engineering-content-studio`; content assets and claims must retain evidence lineage. |
| `media-production.yml` | Checks out private state with a write token, installs FFmpeg/fonts, runs media generation, persists media drafts and review records | First extraction candidate; distinct dependencies and manual trigger. |
| `end-to-end-pipeline.yml` | Re-runs ingestion and calls `scripts/run_pipeline.py`, which imports analysis, knowledge, portfolio, content, dashboard, and media-review audit code | Integration workflow currently couples several domains; keep as a thin orchestrator only after contracts exist. |

## High-priority design constraints discovered

### 1. Shared-state concurrency is repository-local

The workflows use the GitHub Actions concurrency group `private-state-writes` to serialize writes to the private state repository. GitHub Actions concurrency groups do not create a distributed lock across separate repositories. If knowledge, content, or media workflows are moved into separate repositories, identically named concurrency groups will not coordinate with the core repository.

**Required before extraction:** choose and test one explicit coordination strategy:
- a single-writer state service/workflow in the private state repository;
- disjoint state partitions with compare-and-swap/optimistic concurrency and tested conflict recovery; or
- a central queue/lock only if measured contention justifies its operational cost.

Do not assume that reusing the group name preserves the current serialization guarantee.

### 2. Private-state write token is isolated to persistence-only jobs

**Verified 2026-12-25:** the current workflows do not expose `STATE_REPOSITORY_WRITE_TOKEN` to the content or media generator jobs.

- [`media-production.yml`](../../.github/workflows/media-production.yml): `generate-media` checks out private state with `STATE_REPOSITORY_READ_TOKEN` and `persist-credentials: false`, then installs dependencies, runs tests, and generates media. The separate `persist-media` job checks out private state with `STATE_REPOSITORY_WRITE_TOKEN` and persists the encrypted artifact after revision and archive-path checks.
- [`weekly-content-production.yml`](../../.github/workflows/weekly-content-production.yml): `generate-drafts` uses the read-only token with persisted credentials disabled; `persist-drafts` is a separate write-token job.
- [`persistent-ingestion.yml`](../../.github/workflows/persistent-ingestion.yml): `generate-ingestion` uses read-only state access; `persist-ingestion` is a separate write-token job with a durable receipt and source-revision checks.

The earlier statement that write credentials were present during dependency installation and generator execution is stale and should not be used.

**Remaining hardening:** keep the persistence jobs narrowly scoped to artifact validation/decryption, revision checks, path-safe copying, and the required commit/push. Do not add dependency installation, tests, or arbitrary generator code to those jobs. Continue to verify the write token's repository scope and branch protections. Do not remove `persist-credentials: true` unless an alternative push-authentication mechanism is deliberately configured and tested.

### 3. The integrated pipeline is not the same thing as production runtime

`run_pipeline.py` imports the analysis, knowledge, portfolio, content, dashboard builder, and media-review audit directly from the same source tree. It is a deterministic batch integration path, not a separately deployed distributed system. After extraction, this direct import graph must be replaced with contract-level inputs/outputs; do not recreate the same coupling with cross-repository source imports.

### 4. Two repository configuration formats need an explicit source-of-truth decision

The current ingestion workflow explicitly invokes `scripts/ingest_github_events.py --config config/repositories.json`. The JSON file has a bounded explicit repository list and a private-ingestion flag disabled. The separate `config/repositories.yaml` has discovery enabled and a maximum of 1,000 repositories, plus a distinct explicit list.

The inspected workflow uses JSON. Before changing or deleting YAML, search every script, test, documentation page, and workflow for references and confirm whether it is legacy, an alternate discovery configuration, or used by a separate tool. Do not silently combine the discovery behavior with the explicit ingestion allowlist.

### 5. Media approval is a separate lifecycle

`generate_ai_media.py` reads written content assets and approval records from the private state content directory, selects approved items using asset ID, revision, and evidence IDs, and generates a media draft. The new media repository must consume an immutable approved content revision and write a distinct media-review record. Written-content approval must not imply media approval.

## Extraction prerequisites by bounded context

### Core ingestion and evidence
- Own the public repository allowlist and visibility checks.
- Own event IDs, source revisions, timestamps, source URLs, normalization, and evidence provenance.
- Publish versioned `SourceEvent` and `EvidenceRecord` contracts.
- Keep private-source ingestion disabled unless a separate explicit authorization and audit design is reviewed.

### Knowledge
- Input: versioned evidence/change records plus a mapping-config revision.
- Output: versioned deterministic knowledge snapshots with source watermarks.
- Keep scoring descriptive unless calibration and out-of-time validation support stronger claims.
- Provide a replay command that rebuilds a snapshot from the same inputs/config.

### Content and approvals
- Input: evidence-backed engineering changes and knowledge snapshot revision.
- Output: content asset, claim ledger, evidence references, immutable revision hash.
- Approval must bind actor/action/time to exact revision hash; any changed content invalidates it.
- Keep publishing credentials out of this repository and workflow.

### Media
- Input: approved content asset ID + revision hash + evidence manifest.
- Output: media artifact checksum, recipe/provider versions, and separate media-review record.
- Do not write a media approval record merely because rendering succeeded.
- Keep TTS provider credentials in the narrowest possible job; do not expose them to tests or checkout steps.

### Publisher
- Input: immutable publication manifest containing exact public registry and article revisions.
- Output: deployed artifact plus deployment record.
- Keep operator confirmation and deployment credential outside content generation.
- Extract only if its release cadence and operational ownership are genuinely independent.

## Next code-level actions (in order)

1. Add a read-only credential for generation jobs and isolate the private-state write step.
2. Inventory all readers/writers of each `data/ingestion/` subdirectory and JSONL filename; record the owner and concurrency assumptions.
3. Decide the cross-repository state coordination model before creating extracted workflows.
4. Add contract schemas and compatibility tests before moving any generator.
5. Extract media first, keep the current workflow as rollback path, and require three parity runs.
6. Repeat for content/approval, then knowledge.
7. Remove duplicated code only after consumer references, test ownership, and rollback have been verified.

No workflow or state mutation is authorized by this findings document.
