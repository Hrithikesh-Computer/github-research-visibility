# Cloud-hosted platform foundation

## Current deployment boundary

The dashboard builder includes public-source engineering records and review-only content drafts. It is therefore **not safe to deploy as a public website**. The deployment workflow is deliberately fail-closed and requires an explicit repository variable before it can run.

This first cloud-hosting step uses:
- GitHub Actions on GitHub-hosted Ubuntu runners for builds.
- Cloudflare Pages for static dashboard hosting.
- Cloudflare Access to restrict the dashboard to an authenticated user.
- The existing `ingestion-state` branch as the initial durable state source.

This is an incremental hosting foundation, not yet a replacement for the state branch with a managed database or object store.

## Cloudflare setup required

Create a Cloudflare Pages project and configure the project hostname before enabling deployment.

Add these GitHub repository Actions secrets:

- `CLOUDFLARE_API_TOKEN`: token with the minimum Cloudflare Pages deployment permissions required by Wrangler.
- `CLOUDFLARE_ACCOUNT_ID`: Cloudflare account identifier.

Add this Actions variable:

- `CLOUDFLARE_PAGES_PROJECT`: exact Pages project name.

Then configure a Cloudflare Access self-hosted application/policy for the Pages hostname:

1. Require authentication.
2. Allow only your intended identity/email.
3. Test the policy in a private/incognito browser session.
4. Confirm unauthenticated visitors cannot read the dashboard.
5. Confirm an authenticated session can load the dashboard and its data.

Only after those checks, add this repository Actions variable:

- `PRIVATE_DASHBOARD_ACCESS_CONFIRMED=true`

The deployment workflow is manual and runs only from `main`. It will remain skipped until the confirmation variable is set. Do not set it before Access protection is active and tested.

## Deploy

1. Open **Actions → Deploy private engineering dashboard**.
2. Select **Run workflow** on `main`.
3. Inspect the build and deployment logs.
4. Open the Pages hostname while authenticated.
5. Repeat the unauthenticated access test after deployment.

## Important limitations

- Do not enable public GitHub Pages for this dashboard snapshot.
- Do not deploy the dashboard to an unprotected public Pages hostname.
- The current static dashboard remains read-only; approvals still run through the existing GitHub Actions workflow.
- The `ingestion-state` branch remains the initial persistence mechanism. A managed database and object storage are later migration steps.
- Cloudflare account setup, DNS, Access policy and GitHub secrets/variables require actions in your own accounts; this repository change cannot create or verify those external settings.
