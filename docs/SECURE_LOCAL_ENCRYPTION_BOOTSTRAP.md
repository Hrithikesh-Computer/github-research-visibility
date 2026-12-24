# Secure local encryption bootstrap (Windows)

This helper configures the two GitHub Actions settings needed to encrypt and decrypt private state. The private age identity is generated and kept on the user's Windows machine; GitHub CLI uploads it directly as an Actions secret. The identity is never printed by the script.

## Prerequisites

- Windows PowerShell 5.1 or PowerShell 7.
- GitHub CLI (gh) installed and authenticated to the account that administers Hrithikesh-Computer/github-research-visibility.
- age installed so that age-keygen is on PATH.

## Run

From a clone of this repository:

~~~powershell
.\scripts\configure_private_state_encryption.ps1
~~~

The script:

1. Creates a local identity under %LOCALAPPDATA%\GitHubResearchVisibility\age if one does not already exist.
2. Reuses an existing identity rather than silently rotating it.
3. Derives the public recipient.
4. Uploads the identity as the STATE_ARTIFACT_AGE_IDENTITY Actions secret.
5. Sets STATE_ARTIFACT_AGE_RECIPIENT as a repository Actions variable.
6. Does not print or commit the private identity.

## Critical recovery guidance

- Back up state-identity.txt in an encrypted password manager or secure offline store.
- Do not delete or rotate the identity while encrypted state artifacts still depend on it.
- Never commit the identity, add it to a repository variable, or paste it into an issue, chat, or log.
- If the identity already exists, the script reuses it. This avoids breaking decryption of existing artifacts.
- This script does not configure the separate GITHUB_REPOSITORY_READ_TOKEN; that fine-grained token must be created through GitHub's token settings and added as an Actions secret.

## After setup

Wait for the next scheduled workflow. Do not manually dispatch production workflows as part of setup. Confirm the scheduled ingestion, analysis and knowledge runs, then verify the hand-off records in the private state repository.
