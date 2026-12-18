# GitHub Research Visibility

A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, and builds a cross-repository engineering knowledge layer. Existing PDF drafts remain manual-publishing material.

## Daily pipeline

1. Repository ingestion polls the configured repositories for commits, pull requests, releases, and issues.
2. Evidence analysis collects source-linked evidence and deterministic engineering-change records.
3. Engineering knowledge builds project/topic links, decision candidates, recurrence candidates, open questions, and a milestone timeline.
4. Existing report generation produces the master research report and platform-specific PDF drafts for manual review.

## Engineering knowledge layer

The knowledge builder uses a curated repository-to-project map and controlled research-topic vocabulary. Every inferred topic relationship retains its matching topic ID and evidence links. Cross-repository recurrence candidates require distinct changes in at least two repositories. Decision candidates are never considered confirmed without author review.

The knowledge builder is deterministic and does not call an LLM. It fails closed when a source change has no configured project or references missing evidence. Its JSONL snapshots can be regenerated from the event, evidence, and engineering-change ledgers.

See \`config/knowledge_map.json\` and \`docs/runbooks/engineering-knowledge.md\`.

## Storage

Ingestion events, evidence, engineering changes, processed-event markers, and derived knowledge snapshots are stored on the separate \`ingestion-state\` branch. Application code remains on the source branches and is deployed only after reviewed PRs reach \`main\`.

## Publishing safety

**The system creates drafts and evidence records only. It does not publish, schedule, or send content.** No AI component can approve its own claims or initiate external actions.

See ROADMAP.md and docs/runbooks for architecture, reliability, ingestion, evidence analysis, and knowledge-layer operations.
