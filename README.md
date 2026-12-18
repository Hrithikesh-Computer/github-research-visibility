# GitHub Research Visibility

A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, builds a cross-repository knowledge layer, and generates review-only portfolio and content drafts.

## Pipeline

1. Repository ingestion polls configured public repositories for commits, pull requests, releases, and issues.
2. Evidence analysis builds source-linked evidence and deterministic engineering-change records.
3. Engineering knowledge maps changes to projects/research topics, decision candidates, recurring themes, open questions, and observed milestones.
4. The living portfolio generator creates a public-only profile README draft without writing to the profile repository.
5. The content generator creates technical notes and social/article adaptations with a claim-to-evidence ledger.

## Content production

Phase 5 generates a technical note plus LinkedIn, X, Instagram, DEV/Hashnode, and Threads drafts from selected public engineering changes. Each draft has a revision hash, claim IDs, evidence IDs, and source URLs. Review records begin in draft; changes to the asset or evidence revision stale the previous decision.

The current content generator is deterministic and does not call an LLM. It does not infer motivation, test results, production impact, or author intent. It does not publish, schedule, send, or connect to social accounts.

See config/content.json and docs/runbooks/content-production.md.

## Storage

Source event, evidence, engineering-change, knowledge, portfolio, and content ledgers are stored on the separate ingestion-state branch. Generated outputs are snapshots/drafts and can be regenerated from the source ledgers.

## Publishing safety

Everything generated is a draft. No external publication or scheduling is performed. No AI component can approve its own work or initiate external actions.
