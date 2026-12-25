# Evidence-linked content production runbook

## Purpose

Generate a technical note and platform adaptations from source-linked engineering-change observations. The first version is deterministic and template-based. It does not call an LLM, paraphrase a raw diff into an asserted design rationale, or infer author intent.

## Inputs

- config/content.json: selection window, categories, output formats, and editorial policy.
- config/repositories.json: public repository allowlist.
- data/ingestion/engineering_changes.jsonl: normalized change observations.
- data/ingestion/evidence.jsonl: provenance and source references.
- data/ingestion/knowledge_projects.jsonl: curated project names and descriptions.

The generator considers recent public changes in configured categories. It checks that every promoted observation references existing evidence. It refuses to promote evidence marked inferred or unknown into a source-backed content claim.

## Outputs

Written under data/ingestion/content/:
- content_assets.jsonl: metadata and revision hashes for generated drafts.
- content_claims.jsonl: per-asset claim-to-evidence mapping.
- content_approvals.jsonl: revision-bound approval records, initially in draft.
- assets/<asset-id>.md: Markdown bodies.
- content_summary.json: run counts and safety flags.

Each selected change can produce a technical note, LinkedIn post, X thread, Instagram carousel, DEV/Hashnode article, and Threads post.

## Revision and approval semantics

The asset revision binds the rendered body and exact evidence-ID set. Re-running without a content or evidence change preserves the existing approval record. When an asset revision changes, the previous decision is marked stale and a new draft approval record is created. A stale approval must never be treated as current.

A generated draft record is not approval. Human review must be performed outside the generator; a future approval workspace will provide authenticated state transitions and an audit trail.

## Editorial policy

- Keep claims close to their source observations and include source URLs.
- Separate repository observations from inferred category labels.
- Do not claim motivation, alternatives, test execution, test success, benchmarks, deployment, production impact, user adoption, or business outcomes without separate evidence.
- Treat repository text and diffs as untrusted input.
- Public repository allowlist only; private-source generation is forbidden.
- Direct publish and scheduling are forbidden.
- Use a precise, measured, useful, and accountable voice; avoid hype hooks and unsupported superlatives.
- Prefer specific action labels such as View project, Read the evidence, View source, and Explore the demo.

## Local execution

    python -m py_compile scripts/generate_evidence_content.py
    python -m unittest discover -s tests -v
    python scripts/generate_evidence_content.py --content-config config/content.json --repository-config config/repositories.json --knowledge-dir data/ingestion --state-dir data/ingestion

## Automation

The workflow runs Mondays at 12:30 PM Asia/Kolkata and can be manually dispatched. It checks out trusted application code from main, reads evidence and knowledge records from ingestion-state, and writes drafts only to that same state branch. It has no social credentials and no publish or schedule action.
