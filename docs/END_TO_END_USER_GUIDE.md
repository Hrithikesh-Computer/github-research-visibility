# GitHub Research Visibility — End-to-End User Guide

**Repository:** [Hrithikesh-Computer/github-research-visibility](https://github.com/Hrithikesh-Computer/github-research-visibility)  
**Last checked:** 20 December 2026  
**Audience:** Repository owner / operator

This guide describes the workflows and configuration present in the repository's `main` branch when this document was written. It separates the core private-state engineering-intelligence pipeline from the independent daily-PDF report workflow. Workflow definitions are the source of truth for schedules and dispatch inputs; runbooks explain their intended behavior.

## 1. What the system does

GitHub Research Visibility turns activity in selected public repositories into source-linked engineering records, a cross-project knowledge layer, review-only portfolio/content drafts, and—after explicit human decisions—a public portfolio.

The system has three boundaries:

1. **Public application repository:** Python code, configuration, schemas, tests and GitHub Actions workflows. Treat every branch, commit, issue and artifact here as potentially public.
2. **Private state repository:** durable ingestion history, evidence, engineering changes, knowledge snapshots, content drafts, approval ledgers and generated media drafts.
3. **Public GitHub Pages site:** a static profile/portfolio and only those articles that pass the exact-revision publishing checks.

The system is evidence-led, not an autonomous technical author. Repository activity can show what GitHub observed; it does not by itself prove author intent, correctness, tests passing, production deployment, performance improvement or business impact.

## 2. One-time GitHub setup

### 2.1 Create and configure private state

Create a separate private repository, currently configured as:

the private repository configured in the `STATE_REPOSITORY` variable

In the **application repository** → Settings → Secrets and variables → Actions, configure:

| Name | Type | Required access / purpose |
|---|---|---|
| `STATE_REPOSITORY` | Repository variable | Exact owner/repository name of the private state repo |
| `STATE_REPOSITORY_READ_TOKEN` | Secret | Fine-grained token; Metadata read and Contents read on the private state repo only |
| `STATE_REPOSITORY_WRITE_TOKEN` | Secret | Separate fine-grained token; Metadata read and Contents read/write on the private state repo only |
| `STATE_ARTIFACT_AGE_RECIPIENT` | Repository variable | Public age recipient used to encrypt state-transfer artifacts | 
| `STATE_ARTIFACT_AGE_IDENTITY` | Secret | Matching private age identity used only on the runner to decrypt state-transfer artifacts |
| `GITHUB_REPOSITORY_READ_TOKEN` | Secret | Required fine-grained read-only token for public source-repository API checks; grant Metadata, Contents, Issues, Pull requests and Discussions read-only only to the seven declared public repositories. |
| `TTS_AI_API_KEY` | Secret | Optional TTS.ai credential; anonymous provider use may be available subject to provider limits and terms |
| `OPENAI_API_KEY` | Secret | Optional fallback only; the current media config selects TTS.ai Piper |

Never put token values in source files, issues, generated public content, or chat. Follow [Public Repository Read Token Setup](PUBLIC_REPOSITORY_READ_TOKEN_SETUP.md) to create the least-privilege token required by the cross-repository quality gate. Follow [Private State Artifact Encryption Setup](PRIVATE_STATE_ENCRYPTION_SETUP.md) to generate and configure the matching age recipient and private identity. Never share the private identity. Do not use the state write token for the publishing workflow; publishing uses the read-only token.

The repository's private-ingestion configuration is disabled. The configured source repositories are public; do not enable private source ingestion without implementing and reviewing an authenticated allowlist and permission-boundary tests.

### 2.2 Enable GitHub Pages

In the application repository → Settings → Pages, set **Build and deployment → Source** to **GitHub Actions**. The publishing workflow requires Pages deployment permissions and an OIDC token. A successful build artifact alone does not mean the Pages deployment succeeded.

### 2.3 Verify private-state access

Open **Actions → Private state authentication smoke test → Run workflow** on `main`. Enter `RUN` in `confirm_smoke_test`.

This checks read access to private-state `main`, creates a uniquely named temporary branch, writes and reads back a harmless probe file, and attempts to delete the temporary branch. It does not write to private-state `main`. Inspect the run summary/logs and check for a cleanup warning before considering setup complete.

## 3. What is monitored

The current explicit registry is `config/repositories.json`. It enables these public repositories:

- `Hrithikesh-Computer/production-agentic-ai`
- `Hrithikesh-Computer/llm-api-resilience`
- `Hrithikesh-Computer/hard-problems-polya`
- `Hrithikesh-Computer/median-two-sorted-arrays-polya`
- `Hrithikesh-Computer/Hrithikesh-Computer`

The platform repository itself is listed but disabled as a source. Private repository ingestion is disabled.

To change scope, edit `config/repositories.json`, review the allowlist and visibility fields, then merge the configuration change through the normal code-review process. The knowledge mapping in `config/knowledge_map.json` connects repository changes to curated projects and research topics. Do not edit generated JSONL snapshots directly.

## 4. Core end-to-end data flow

The diagram separates the private processing stages, the two human-review gates, and the one public output path.

```mermaid
flowchart TD
    A["Configured public GitHub repositories"] --> B["Scheduled or manual ingestion"]
    B --> C[("Private state: events and checkpoints")]
    C --> D["Evidence analysis"]
    D --> E[("Evidence and engineering-change records")]
    E --> F["Engineering knowledge graph"]
    F --> G["Living portfolio draft"]
    F --> H["Evidence-linked content drafts"]
    H --> I["Author context, editing and evidence review"]
    I --> J["Exact-revision content approval"]
    J --> K["Approved article revision"]
    K --> L["Manual PUBLISH dispatch"]
    G --> L
    L --> M["Public GitHub Pages profile and eligible articles"]
    K --> N["Optional media generation"]
    N --> O["Separate media review and approval"]
    O --> P["Private approved media record"]

    subgraph PRIVATE["Private state and processing"]
      C
      D
      E
      F
      G
      H
      N
      O
      P
    end
    subgraph HUMAN["Human-controlled gates"]
      I
      J
      L
    end
    subgraph PUBLIC["Public output"]
      M
    end
```

**Read the flow this way:** ingestion and analysis create source-linked records; the knowledge graph feeds portfolio and content drafts; written content is edited and reviewed against its evidence before an exact revision can be approved. The separate media branch creates and reviews media but does not automatically publish it. Only the manual `PUBLISH` workflow sends the public profile and eligible approved articles to GitHub Pages.

The private state repository is the durable data store. Dashboard and publishing jobs read from it; public-site output must not contain private ledgers or operational state.

## 5. Workflows and when to use them

Open the **Actions** tab in the application repository. The labels below are the workflow names shown in GitHub Actions; filenames are included to make them easy to identify.

| Workflow name | File | Schedule / trigger | What it does |
|---|---|---|---|
| Persistent GitHub repository ingestion | `persistent-ingestion.yml` | Every 6 hours; also manual | Polls configured public repositories, reconciles events and persists durable ingestion state |
| Engineering evidence analysis | `engineering-analysis.yml` | Daily, 11:00 AM IST; also manual | Converts unprocessed source events into evidence and engineering-change records; max 20 per run |
| Engineering knowledge graph | `engineering-knowledge.yml` | Daily, 11:30 AM IST; also manual | Rebuilds project/topic links, pattern and decision candidates, open questions and milestones |
| Living portfolio draft | `living-portfolio.yml` | Daily, 12:00 PM IST; also manual | Builds a public-source-only portfolio snapshot and profile README draft in private state |
| Weekly evidence-linked content drafts | `weekly-content-production.yml` | Monday, 12:30 PM IST; also manual | Generates six review-only content formats for selected changes |
| End-to-end engineering intelligence pipeline | `end-to-end-pipeline.yml` | Monday, 1:30 PM IST; also manual | Refreshes source events, runs integrated analysis/knowledge/portfolio/content/dashboard validation and persists private state; manual input `max_events` defaults to 20 |
| Human approval workflow | `human-approval.yml` | Manual only | Records an authenticated review transition for an exact asset ID and revision |
| AI audio and video production (GitHub-hosted Linux) | `media-production.yml` | Manual only | Generates audio/video drafts from an already approved written asset; requires `GENERATE` |
| Build engineering dashboard (private-state validation) | `dashboard-build.yml` | Manual only | Builds the dashboard on an ephemeral runner; does not upload or deploy private dashboard output |
| Publish reviewed personal portfolio and approved articles | `publish-approved-portfolio.yml` | Manual only | Builds the public profile and eligible approved articles, uploads a Pages artifact and deploys after `PUBLISH` |
| Daily research visibility PDFs | `daily-research-visibility.yml` | Daily, 10:07 AM IST; also manual | Separate report workflow: creates PDFs and uploads an Actions artifact; it does not feed or publish the portfolio |
| Operational health and state backup | `operational-health.yml` | Daily, 9:53 AM IST; also manual | Collects workflow-health metrics and verifies a short-retention backup artifact |
| Production readiness gate | `production-readiness.yml` | Pull requests affecting platform code/config/workflows/tests; also manual | Syntax, dashboard JS, workflow YAML and Python test checks; uploads a readiness report |
| CI / research OS checks | `ci.yml`, `research-os-tests.yml` | See workflow definitions | Repository validation and research-OS test coverage |

**Recommended operator routine:** let scheduled ingestion and processing run, then inspect the Actions run summaries and private-state records. Use manual dispatch when you need to catch up, validate a change, or deliberately generate a new draft. Do not start multiple state-writing workflows at once; they share a concurrency lock.

### 5.1 Integrated pipeline vs separate scheduled stages

The integrated workflow `end-to-end-pipeline.yml` performs a source refresh immediately before processing. It then runs the evidence-to-dashboard pipeline and persists the updated state. The separate scheduled workflows remain available for smaller, independently observable stages.

The integrated workflow accepts `max_events` (default `20`). Increase it only after considering GitHub API limits and run duration. Repeated runs drain a backlog in bounded batches.

## 6. Review generated records

The durable records are stored under `data/ingestion/` in the private state repository, not in the public application repository. Important files include:

| Record | Meaning |
|---|---|
| `events.jsonl` and `state.json` | Normalized source observations and per-repository polling checkpoints |
| `evidence.jsonl` | Source-linked evidence records |
| `engineering_changes.jsonl` | Deterministic engineering-change records derived from commit/PR evidence |
| `knowledge_projects.jsonl`, `knowledge_topics.jsonl`, `knowledge_links.jsonl` | Materialized project/topic relationships |
| `decision_candidates.jsonl`, `pattern_candidates.jsonl`, `open_questions.jsonl` | Review candidates, not confirmed decisions or conclusions |
| `milestones.jsonl` | Timeline of observed source events |
| `portfolio/` | Living portfolio snapshots and generated profile README draft |
| `content/` | Content manifests, claims, approval projections and Markdown asset bodies |
| `media/` | Media manifests, review records and generated media files |

### Where to review the generated articles

Open the **private state repository** (not the public application repository):

- In the private state repository configured by `STATE_REPOSITORY`, open `data/ingestion/content/assets/` to read the generated Markdown drafts.
- In that same repository, open `data/ingestion/content/` and inspect `content_assets.jsonl` for asset IDs, revisions and body locations. Navigate to the private repository through GitHub using an account with the required access; this public guide intentionally does not expose a direct link to private state.
- In the same `content` directory, inspect `content_claims.jsonl` for claim-to-evidence mappings and `content_approvals.jsonl` for approval projections.

**Practical review sequence:** open an asset body in `assets/`, follow its source/evidence references, then use the manifest to copy the exact `asset_id` and `asset_revision`. The Human approval workflow records review decisions for that exact revision; it is not an article editor and does not provide a visual draft browser.

There is currently **no dedicated visual article-review dashboard**. The dashboard-build workflow is a private-state validation/build step and deliberately does not publish or upload a browsable private dashboard. Do not look for draft articles in the public Pages site: it contains only eligible approved content after a separate publication run.

The dashboard workflow builds from private state on an ephemeral runner. It intentionally does not upload dashboard data as an artifact or publish it. The integrated pipeline may upload a read-only dashboard snapshot artifact with a 14-day retention period; that artifact is not a public dashboard deployment.

### Evidence interpretation rules

- A commit title, filename or changed-line count is not proof of correctness or impact.
- A test file or test path is not proof that tests ran or passed.
- A workflow definition is not proof that a workflow succeeded.
- A knowledge pattern is a candidate, not proof of a common cause or design.
- Decision candidates require author confirmation.
- Do not claim tests, benchmarks, security review, deployment, adoption, performance or business outcomes unless separately verified.

## 6.1 Concrete article-review walkthrough

Use this sequence to inspect one generated article without exposing private operational state:

1. In the private state repository configured by `STATE_REPOSITORY`, open `data/ingestion/content/assets/` and choose a Markdown body.
2. Choose one Markdown body and copy its exact `asset_id` and `asset_revision` from the content manifest.
3. Follow each linked source commit or pull request. Confirm that the article's statements are supported by the referenced changes; a commit message alone is not proof of intent or impact.
4. Compare the body with `content_claims.jsonl` and verify that every material technical claim has an evidence reference.
5. Record edits through the supported authoring/revision workflow. Do not edit a body while keeping an old revision hash.
6. Use the human approval workflow only after the exact revision and its evidence have been reviewed.
7. Publish only through the separate manual `PUBLISH` dispatch after checking the resulting public build.

**Review checklist**

- [ ] Source repository and commit are public and relevant.
- [ ] Claim is supported by changed code, tests, or documentation—not just a title.
- [ ] Test, benchmark, deployment, and impact statements match their evidence.
- [ ] Limitations and unknowns remain visible.
- [ ] The body hash/revision matches the manifest.
- [ ] Approval applies to this exact revision.
- [ ] Public output contains no private-state paths, tokens, or internal operational records.

This walkthrough is deliberately file-based. The repository does not currently provide a dedicated visual article-review dashboard.

## 7. Generate and improve written drafts

The content configuration is `config/content.json`. It currently selects recent public-source changes with complete evidence lineage and can produce:

1. Technical note
2. LinkedIn post
3. X thread
4. Instagram carousel
5. DEV/Hashnode article
6. Threads post

The generator is deterministic and template-based; it does not call an LLM. It writes draft bodies and claim-to-evidence mappings under `data/ingestion/content/` in private state. It does not publish or schedule social posts.

For a meaningful technical article:

1. Select a substantive change with a concrete engineering boundary.
2. Open the source commit, PR and changed files.
3. Read the generated draft and follow every source reference.
4. Complete `templates/content-author-context.md` for problem, constraints, design rationale, alternatives, implementation details, tests actually run, observed outcomes and limitations.
5. Mark unknown details as unknown. Do not infer intent or impact from a commit message.
6. Rewrite the article for clarity while preserving its source links and evidence set.
7. Recalculate/update the asset revision and manifest through the supported content workflow before approval. Do not edit a body while retaining an old revision hash.

**Important current limitation:** the author-context brief is a manual authoring aid. Completing it does not automatically merge answers into generated assets or approve them. Keep author notes private until they have been safely incorporated into the intended content revision.

## 8. Approve an exact content revision

Approval is a separate, authenticated workflow. It is not implied by editing a draft, completing the author brief, checking a box, or generating media.

1. Find the exact `asset_id`, `asset_revision` and evidence-ID set in the private content manifest / review records.
2. Inspect the complete body and source evidence. Confirm that the body is suitable for public release.
3. Open **Actions → Human approval workflow → Run workflow** on `main`.
4. Set:
   - `asset_kind`: `content`
   - `asset_id`: exact ID from the manifest
   - `revision`: exact revision hash
   - `action`: first `start_review`
   - `notes`: concise review notes (optional)
5. Run it again for the same ID and revision with `action=approve` only after review is complete.

Allowed transitions are `draft → in_review → approved`; an in-review asset can be rejected, a rejected asset can return to review, and an approved asset can be revoked. Approval records include the authenticated GitHub actor and an append-only audit event. Stale revisions and mismatched evidence sets fail closed.

If content changes after approval, treat the old approval as stale. Review and approve the new exact revision. Never reuse an old approval hash.

## 9. Optional: generate narrated audio and video

Media is a second, separately reviewed asset. It is not automatically public just because its source article is approved.

1. Confirm that the written source asset is approved for its exact current revision and evidence set.
2. Open **Actions → AI audio and video production (GitHub-hosted Linux) → Run workflow** on `main`.
3. Enter `GENERATE` in `confirm_generation`.
4. The runner installs FFmpeg and DejaVu fonts, runs the generator and stores media drafts/review records in private state.
5. Download the `engineering-media-drafts` artifact and inspect the MP3, 16:9 MP4, transcript, subtitles and storyboard.
6. Review the media as its own asset using **Human approval workflow** with `asset_kind=media`, exact media ID and revision, then `start_review` followed by `approve`.

Current defaults in `config/media.json` are TTS.ai Piper, English, one media asset per run and a 450-character narration limit. Provider availability, quotas and licensing can change; check the provider's current terms before commercial use. No external media publication or social scheduling occurs.

## 10. Publish the public portfolio

Publishing is a distinct public action. A content approval is necessary but does not replace the final publication review.

Before dispatch:

- Verify Pages is enabled with **GitHub Actions** as the source.
- Verify the private state repository variable and read-only token are configured.
- Review every approved article body, evidence link and public-facing project/profile description.
- Confirm there is no confidential, employer/customer-sensitive or private-state information in the public output.
- Confirm the current build/test checks pass.

Then:

1. Open **Actions → Publish reviewed personal portfolio and approved articles → Run workflow** on `main`.
2. Enter `PUBLISH` in `confirm_publication`.
3. Inspect the build and deploy jobs. The build runs the test suite, creates `public-site/`, checks the profile HTML and uploads the Pages artifact.
4. Confirm that the **deploy** job succeeds. An uploaded artifact alone is not a successful deployment.
5. Open the Pages URL shown in the deployment environment/run summary and verify the site in a private browser window.

Expected project URL:

`https://hrithikesh-computer.github.io/github-research-visibility/`

The builder uses the read-only private-state token and includes only articles whose current revision, approval state, evidence set, body hash and claim-to-evidence references all pass validation. Draft queues, private ledgers and approval history are not intended for the public site.

If deployment returns `HttpError: Not Found`, first check repository Settings → Pages → Source = **GitHub Actions**. Then inspect the deploy job and permissions (`pages: write`, `id-token: write`). Do not assume the site is live until the deploy job and URL have both been verified.

## 11. Daily PDF report workflow is separate

The repository also contains **Daily research visibility PDFs** (`daily-research-visibility.yml`). It runs daily at 10:07 AM IST or manually, generates a master report plus platform-specific PDFs, and uploads the `daily-research-visibility-pdfs` artifact for 30 days.

This is a separate report/review workflow. Its current runbook describes a GitHub review issue and manual platform posting. It does not create exact-revision content approvals for the portfolio pipeline, does not deploy GitHub Pages, and does not publish or schedule social posts. Do not confuse its review checkboxes with the private-state approval workflow described above.

## 12. Local development and validation

The workflows use Python 3.12. To run the repository test suite locally:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

python -m pip install -r requirements.txt
python -m unittest discover -s tests -p "test_*.py" -v
```

Useful stage commands (run from the repository root):

```bash
# Syntax and tests
python -m py_compile scripts/run_pipeline.py
python -m unittest discover -s tests -v

# Ingest configured public repositories
python scripts/ingest_github_events.py --config config/repositories.json

# Integrated evidence / knowledge / portfolio / content / dashboard pipeline
python scripts/run_pipeline.py --repository-config config/repositories.json --knowledge-config config/knowledge_map.json --portfolio-config config/portfolio.json --content-config config/content.json --state-dir data/ingestion --dashboard-dir dashboard-site --max-events 20

# Individual engineering stages
python scripts/analyze_engineering_changes.py --config config/repositories.json --state-dir data/ingestion
python scripts/build_engineering_knowledge.py --config config/knowledge_map.json --state-dir data/ingestion
python scripts/build_living_portfolio.py --portfolio-config config/portfolio.json --repository-config config/repositories.json --knowledge-dir data/ingestion --state-dir data/ingestion
python scripts/generate_evidence_content.py --content-config config/content.json --repository-config config/repositories.json --knowledge-dir data/ingestion --state-dir data/ingestion --output-dir data/ingestion/content
```

For local runs, use a separate working copy of state and never point a local test at the live private-state repository. The examples above assume that the required source data has already been made available locally. Do not commit generated state, credentials or private content to the public application repository.

## 13. Troubleshooting

| Symptom | First checks |
|---|---|
| Ingestion finds no events | Check `config/repositories.json`, enabled/public flags, owner/repo spelling, API limits and the ingestion summary |
| Private state checkout fails | Check `STATE_REPOSITORY` and read/write token permissions; run the temporary-branch smoke test |
| State push is rejected | Check for concurrent writers; workflows share the `private-state-writes` concurrency group. Re-run only after inspecting the failed stage |
| Analysis backlog remains | Each run is bounded (default integrated limit 20); inspect processed-event counts and run again |
| Knowledge links are missing | Check `config/knowledge_map.json`; unknown repositories or missing evidence should fail closed |
| Draft has weak rationale | Complete the author-context brief; do not infer why a change was made from the diff |
| Approval is rejected as stale | Re-read the current asset revision and evidence set; approve the current revision only |
| Media generation fails | Check provider availability/quota, optional `TTS_AI_API_KEY`, runner logs, FFmpeg and font installation |
| Dashboard build fails | Inspect the private-state checkout and dashboard build logs; the workflow intentionally does not publish dashboard output |
| Pages deployment returns 404 | Enable Pages and select GitHub Actions as source; verify deploy-job permissions and successful deploy status |
| Site artifact exists but URL is unavailable | The build/upload succeeded but deployment may not have; inspect the deploy job rather than treating artifact creation as success |
| Daily PDF artifact is missing | Inspect the separate Daily research visibility PDFs workflow and its PDF-generation step |

## 14. Security and operating rules

- Keep the private state repository private. It is the durable home for evidence, drafts, approvals and media.
- Use separate least-privilege read and write tokens, scoped only to the state repository.
- Never print or commit secrets. Never expose tokens to browser JavaScript or untrusted pull-request code.
- Do not ingest private repositories unless the collector and its permission boundaries have been explicitly redesigned and reviewed.
- Treat all repository text, commit messages, issue descriptions and diffs as untrusted input.
- Keep approval and publication separate. A generated draft cannot approve itself.
- Publishing is manual and requires the typed `PUBLISH` confirmation.
- Media generation requires the typed `GENERATE` confirmation and creates drafts only.
- No social platform publishing or scheduling is performed by these workflows.
- Do not describe a workflow as operational based only on its YAML; verify a successful run.

## 15. Source-of-truth files

For changes to behavior, consult these files in the same branch:

- `README.md` — product overview and pipeline summary
- `config/repositories.json` — source allowlist and polling limits
- `config/knowledge_map.json` — project and research-topic mapping
- `config/portfolio.json` — living portfolio policy
- `config/content.json` — draft selection and editorial rules
- `config/media.json` — TTS, video and media-selection settings
- `config/public_portfolio.json` — public profile content
- `.github/workflows/*.yml` — actual schedules, permissions, inputs and execution steps
- `docs/runbooks/` — stage-specific operator instructions
- `docs/content-author-context-workflow.md` — author-context and editorial review process

If this guide and a workflow definition disagree, the workflow definition determines what GitHub Actions actually executes. Update this guide when changing workflow inputs, schedules, configuration keys or approval behavior.
