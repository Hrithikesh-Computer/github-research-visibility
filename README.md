# GitHub Research Visibility

A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, and generates research reports and platform-specific PDF drafts for manual publishing.

## Daily deliverables

Each successful daily run creates six PDFs using public repository metadata, README context, recent commit details, changed paths, aggregate diff statistics, and available textual diff excerpts:
- Master research report
- LinkedIn post draft
- X thread draft
- Instagram carousel outline and caption
- DEV / Hashnode article draft structure
- Threads research note

The PDFs are uploaded to the GitHub Actions run as the daily-research-visibility-pdfs artifact and retained for 30 days. A daily GitHub issue provides an index, source commit reference, and per-platform manual approval checklist. Checking boxes records review only and never triggers publishing or scheduling.

## Schedule

The daily workflow runs at **10:07 AM India Standard Time** (04:37 UTC). Run it manually from Actions using **Run workflow**. Scheduled workflows execute from the default branch, so keep the workflow on main.

## Research coverage and limitations

The scan dynamically discovers public repositories for the configured owner, excluding archived repositories and forks. It reads descriptions, language metadata, README context, up to eight recent commits, changed paths, aggregate diff statistics, and available textual diff excerpts. Public repository reads are unauthenticated; the Actions token is reserved for writing the review issue in this central repository. GitHub may omit patches for large or binary files. It does not execute code or tests, run benchmarks, perform an independent code/security audit, or establish production impact. Drafts are editorial starting points and require author verification.

## Posting-time experiments (IST)

- LinkedIn: Tuesday–Thursday, 4:00 PM
- X: Tuesday–Thursday, 8:30 PM; also compare a weekday morning slot
- Instagram: Thursday and Saturday, 7:30 PM
- DEV / Hashnode: Tuesday or Wednesday, 4:00 PM
- Threads: Thursday and Sunday, 8:30 PM

These are broad benchmark-based hypotheses, not account-specific facts. Test for 4–6 weeks and adjust using each account's own analytics. Do not post every daily draft automatically; choose the strongest research signal and stagger adaptations.

## Engineering evidence pipeline

The ingestion stage polls commits, pull requests, releases, and issues for the explicit repository registry. The analysis stage creates content-hashed evidence records and normalized engineering changes with stable identifiers. Classification is deterministic, rule-based triage rather than an AI correctness review. Every generated record is checked against its JSON Schema before persistence. The pipeline marks test paths as observed but leaves test execution and passing status unknown unless separate run evidence exists.

Analysis outputs and ingestion checkpoints are stored on the separate `ingestion-state` branch. The analyzer processes a bounded batch each run and is idempotent across reruns.

## Toolchain

- GitHub Actions for daily execution.
- GitHub REST API for public repository evidence.
- Python and ReportLab for PDF generation.
- GitHub Actions artifacts for downloadable reports.
- Pinned ReportLab and JSON Schema dependencies, plus pull-request CI for syntax and unit tests.
- Native social analytics for account-level timing and performance.

No paid scheduler or social account integration is required for this manual-publishing workflow.

## Publishing safety

**This workflow only generates PDFs and a GitHub review issue. It does not publish, schedule, or connect social accounts.** No social credentials are used. Review source links, technical claims, and confidentiality before manually posting.

See ROADMAP.md and docs/ for the platform architecture and evidence-analysis runbook. See PUBLISHING_RUNBOOK.md for the operating process and measurement guidance.
