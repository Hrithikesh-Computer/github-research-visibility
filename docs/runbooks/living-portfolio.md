# Living portfolio runbook

## Purpose

Build a reviewable portfolio snapshot and GitHub profile README draft from curated project descriptions and the evidence-linked knowledge graph. This stage writes generated artifacts only to the \`ingestion-state\` branch.

## Visibility controls

- The repository registry is the allowlist for public sources.
- Only enabled repositories whose visibility is explicitly \`public\` are included.
- Private portfolio sources are unsupported and fail closed.
- The configuration must explicitly set \`publish_directly: false\`; enabling it causes the build to fail.
- The generated README is named \`profile_README.generated.md\`. It never overwrites the profile repository README.

## Claim and provenance policy

- Project descriptions come from \`config/knowledge_map.json\` and are labelled curated.
- Research-area relationships come from the deterministic knowledge links and are labelled as rule-based associations.
- Milestones retain source URLs, timestamps, and evidence IDs. A milestone indicates that a source event was observed; it does not claim measured impact.
- Test status, production outcomes, adoption, performance improvements, and author intent are not invented by this stage.
- Portfolio snapshots and project summaries remain \`draft_requires_review\`.

## Inputs

- \`config/portfolio.json\`
- \`config/repositories.json\`
- \`data/ingestion/knowledge_projects.jsonl\`
- \`data/ingestion/knowledge_topics.jsonl\`
- \`data/ingestion/knowledge_links.jsonl\`
- \`data/ingestion/milestones.jsonl\`
- \`data/ingestion/evidence.jsonl\`
- \`data/ingestion/engineering_changes.jsonl\`

## Outputs

- \`data/ingestion/portfolio/portfolio_snapshot.json\`
- \`data/ingestion/portfolio/project_summaries.jsonl\`
- \`data/ingestion/portfolio/profile_README.generated.md\`
- \`data/ingestion/portfolio/portfolio_summary.json\`

Outputs are atomically rewritten from source ledgers and can be regenerated. Do not edit the generated copies; update curated configuration or source records, then rebuild.

## Local execution

\`\`\`bash
python -m py_compile scripts/build_living_portfolio.py
python -m unittest discover -s tests -v
python scripts/build_living_portfolio.py \\
  --portfolio-config config/portfolio.json \\
  --repository-config config/repositories.json \\
  --knowledge-dir data/ingestion \\
  --state-dir data/ingestion
\`\`\`

## Workflow

The scheduled/manual workflow checks out trusted application code from \`main\`, reads the separate \`ingestion-state\` branch, and persists only portfolio draft artifacts back to that state branch. The workflow does not write to the public profile repository.

The daily schedule is 12:00 PM Asia/Kolkata, after the knowledge graph build.
