# Changelog

Notable changes are listed here. Entries remain under `Unreleased` until a reviewed release is created.

## Unreleased

### Audit and documentation

- Corrected the private-state token-boundary audit to match the current workflow split: generator jobs use read-only state access, while separate persistence jobs use the write token. The note now distinguishes verified workflow ownership from remaining hardening work. ([PR #151](https://github.com/Hrithikesh-Computer/github-research-visibility/pull/151), [commit](https://github.com/Hrithikesh-Computer/github-research-visibility/commit/db753d5642eca8504f75d13ff64f8112612d51b7))

