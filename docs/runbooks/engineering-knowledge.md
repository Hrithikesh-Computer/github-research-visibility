# Engineering knowledge layer runbook

## Purpose

The knowledge builder materializes project records, research-topic links, cross-repository recurrence candidates, architectural decision candidates, open questions, and an engineering milestone timeline. It is deterministic and does not call an LLM.

## Inputs

- \`data/ingestion/engineering_changes.jsonl\`
- \`data/ingestion/evidence.jsonl\`
- \`data/ingestion/events.jsonl\`
- \`config/knowledge_map.json\`

Every engineering change must map to exactly one configured project and every referenced evidence ID must exist. The builder fails closed on unknown repositories or missing evidence rather than silently creating weak or orphaned records.

## Outputs

The builder atomically rewrites these materialized snapshots in the selected output directory:
- \`knowledge_projects.jsonl\`
- \`knowledge_topics.jsonl\`
- \`knowledge_links.jsonl\`
- \`decision_candidates.jsonl\`
- \`pattern_candidates.jsonl\`
- \`open_questions.jsonl\`
- \`milestones.jsonl\`
- \`knowledge_summary.json\`

These are snapshots derived from the source ledgers, not additional authoritative source data. They can be rebuilt after a mapping or algorithm change.

## Link semantics

- Project-to-change links come from the curated repository-to-project map.
- Change-to-evidence links come from explicit evidence IDs in the change record.
- Change-to-topic links are rule-based phrase matches from the curated topic map. The link stores the topic ID and evidence set; the topic configuration stores the match vocabulary.
- Pattern candidates require at least two distinct changes across at least two distinct repositories. They are candidates for human review, not proof of a shared design or cause.
- Architectural decision candidates are deliberately labelled \`needs_author_confirmation\`. The presence of an architecture category or design vocabulary does not prove that a formal decision was made.
- Repeated open questions are deduplicated within the same project and retain all associated change and evidence IDs.

## Timeline semantics

Engineering-change milestones prefer the source event timestamp, then source author time, then observation time. Release milestones use published time. Merged pull-request milestones use \`merged_at\`. Each record exposes its time basis and original URL. A milestone means the source event was observed; it is not a claim of engineering impact.

## Rebuilding and recovery

Run:

\`\`\`bash
python -m py_compile scripts/build_engineering_knowledge.py
python -m unittest discover -s tests -v
python scripts/build_engineering_knowledge.py --config config/knowledge_map.json --state-dir data/ingestion
\`\`\`

The output is rebuilt atomically from the current inputs. Do not manually edit generated snapshots. Edit \`config/knowledge_map.json\` for repository/project mapping or topic vocabulary, review the diff, then rebuild.

The scheduled workflow runs daily at 11:30 AM IST after the 11:00 AM evidence analysis workflow. It checks out application code from \`main\` and writes snapshots only to the \`ingestion-state\` branch.

## Safety boundaries

- No model inference or external network calls are performed by this stage.
- Keyword matches are transparent but imperfect; inspect matched evidence before treating them as substantive research relationships.
- Candidate decisions and patterns require author review.
- The process cannot approve content, publish, schedule, or send messages.
