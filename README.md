# GitHub Research Visibility

A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, builds a cross-repository knowledge layer, and generates review-only portfolio and content drafts.

## Pipeline

1. Repository ingestion polls configured public repositories for commits, pull requests, releases, and issues.
2. Evidence analysis builds source-linked evidence and deterministic engineering-change records.
3. Engineering knowledge maps changes to projects/research topics, decision candidates, recurring themes, open questions, and observed milestones.
4. The living portfolio generator creates a public-only profile README draft without writing to the profile repository.
5. The content generator creates technical notes and social/article adaptations with a claim-to-evidence ledger.
6. The media generator creates AI-narrated audio and 16:9 motion-graphics videos only from revision-matched approved content.

## Content and media production

The written-content generator is deterministic and does not require an LLM. The optional media workflow uses TTS.ai hosted Piper speech synthesis on its free tier, then FFmpeg assembles narrated motion-graphics video. The media workflow runs only when manually triggered on a dedicated Windows self-hosted runner. It requires an approved article revision and exact evidence lineage, and creates a second media-review record.

TTS.ai's anonymous allowance is limited (documented as 5,000 characters/day per IP and 500 characters/request). The pipeline chunks requests and caps narration below the daily allowance. Free-tier output is personal/non-commercial; do not use it for monetized videos without a suitable license.

See `config/content.json`, `config/media.json`, `docs/runbooks/content-production.md`, and `docs/runbooks/ai-media-production.md`.

## Publishing safety

Everything generated is a draft. No external publication or scheduling is performed. No AI component can approve its own work or initiate external actions.
