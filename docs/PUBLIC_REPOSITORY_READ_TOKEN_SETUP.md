# Public repository read token setup

The cross-repository quality gate inspects only repositories declared in `config/project_registry.json`. It requires a dedicated fine-grained token because the repository's default GitHub Actions installation token can exhaust its shared API quota.

## Create a fine-grained token

1. Open GitHub **Settings → Developer settings → Personal access tokens → Fine-grained tokens**.
2. Generate a new token with a descriptive name such as `public-ecosystem-read`.
3. Set the resource owner to `Hrithikesh-Computer`.
4. Select **Only select repositories** and choose exactly the public repositories listed below.
5. Set repository permissions to read-only:
   - Metadata: Read-only.
   - Contents: Read-only.
   - Issues: Read-only.
   - Pull requests: Read-only.
   - Discussions: Read-only.
6. Set an expiry date and store the token in a password manager.
7. In `Hrithikesh-Computer/github-research-visibility`, open **Settings → Secrets and variables → Actions → New repository secret**.
8. Name the secret `REPOSITORY_READ_TOKEN` and paste the token value there. GitHub reserves the `GITHUB_` prefix for its own environment variables, so it cannot be used for a custom secret name.

## Repository allowlist

The current public project registry contains these seven repositories:

- `Hrithikesh-Computer/Hrithikesh-Computer`
- `Hrithikesh-Computer/github-research-visibility`
- `Hrithikesh-Computer/production-agentic-ai`
- `Hrithikesh-Computer/llm-api-resilience`
- `Hrithikesh-Computer/hard-problems-polya`
- `Hrithikesh-Computer/median-two-sorted-arrays-polya`
- `Hrithikesh-Computer/research-prerequisites`

The quality gate rejects repositories outside the registry and supporting-repository allowlist. Do not grant access to the private state repository.

## Security rules

- The token is used only for read-only public repository verification.
- Do not grant Contents write, Actions write, Administration, Secrets, or other write permissions.
- Never put the token in a workflow file, repository variable, issue, commit, or chat.
- Rotate the token before expiry and update the Actions secret.
- If the token is missing, the quality gate fails during preflight rather than consuming the shared installation API quota.
