# GitHub Research Visibility

A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, builds a cross-repository knowledge layer, and generates review-only portfolio and content drafts.

## Pipeline

1. Repository ingestion polls configured public repositories for commits, pull requests, releases, and issues.
2. Evidence analysis builds source-linked evidence and deterministic engineering-change records.
3. Engineering knowledge maps changes to projects/research topics, decision candidates, recurring themes, open questions, and observed milestones.
4. The living portfolio generator creates a public-only profile README draft without writing to the profile repository.
5. The content generator creates technical notes and social/article adaptations with a claim-to-evidence ledger.
6. The media generator creates AI-narrated audio and 16:9 motion-graphics videos only from revision-matched approved content.

## Content production

Phase 5 generates a technical note plus LinkedIn, X, Instagram, DEV/Hashnode, and Threads drafts from selected public engineering changes. Each draft has a revision hash, claim IDs, evidence IDs, and source URLs. Review records begin in draft; changes to the asset or evidence revision stale the previous decision.

The written-content generator is deterministic and does not call an LLM. The media stage uses OpenAI Realtime for AI voice generation and FFmpeg for narrated motion-graphics video. It requires an approved article revision, adds an AI-voice disclosure, and creates a second media-review record. It does not publish, schedule, send, or connect to social accounts.

See config/content.json, config/media.json, docs/runbooks/content-production.md, and docs/runbooks/ai-media-production.md.

## Storage

Source event, evidence, engineering-change, knowledge, portfolio, and content ledgers are stored on the separate ingestion-state branch. Generated outputs are snapshots/drafts and can be regenerated from the source ledgers.

## Publishing safety

Everything generated is a draft. No external publication or scheduling is performed. No AI component can approve its own work or initiate external actions.
