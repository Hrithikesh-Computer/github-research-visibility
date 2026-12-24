# Private-state artifact encryption setup

The scheduled private-state workflows encrypt transfer artifacts with [age](https://age-encryption.org/). The public recipient and private identity must be a matching key pair.

## Required GitHub configuration

In the **github-research-visibility** repository, open **Settings → Secrets and variables → Actions**.

| Name | GitHub setting | Value |
|---|---|---|
| `STATE_ARTIFACT_AGE_RECIPIENT` | Repository variable | Public age recipient beginning with `age1` |
| `STATE_ARTIFACT_AGE_IDENTITY` | Repository secret | Complete private age identity file contents |

Keep the private identity in the secret only. Never commit it, paste it into an issue, add it to a workflow variable, or send it in chat.

## Generate a key pair on Windows

Install the official age command-line utility from the age project. Then run in PowerShell:

```powershell
$identityPath = Join-Path $env:USERPROFILE "state-artifact-age-identity.txt"
age-keygen -o $identityPath

$identityText = Get-Content -Raw $identityPath
$recipientLine = $identityText -split "`r?`n" |
  Where-Object { $_ -match '^# public key: age1' } |
  Select-Object -First 1

if (-not $recipientLine) {
  throw "Could not find the public age recipient in the generated identity."
}

$recipient = $recipientLine -replace '^# public key: ', ''
$recipient
```

Copy only the printed `age1...` recipient into the `STATE_ARTIFACT_AGE_RECIPIENT` repository variable.

Copy the complete contents of the identity file into the `STATE_ARTIFACT_AGE_IDENTITY` repository secret. Do not share the identity file or its contents.

## Verify the pair locally

Create a harmless test file, encrypt it to the public recipient, and decrypt it with the private identity:

```powershell
"age encryption smoke test" | Set-Content -NoNewline .\age-probe.txt
age --encrypt --recipient $recipient --output .\age-probe.txt.age .\age-probe.txt
age --decrypt --identity $identityPath --output .\age-probe.out .\age-probe.txt.age
if ((Get-Content -Raw .\age-probe.out) -ne (Get-Content -Raw .\age-probe.txt)) {
  throw "age encryption/decryption verification failed."
}
"age key pair verified"
```

Delete the probe files when finished. Keep the identity file in a secure password manager or encrypted offline storage. The GitHub secret is the workflow copy.

## What the workflows check

Before expensive work begins, state-writing workflows check that the state repository, read token, public recipient and private identity are configured. The workflow never prints either key value.

The private identity is used only in the runner to decrypt the matching encrypted transfer artifact. The public recipient is used to encrypt the artifact. Do not use different key pairs for these two settings.

## Recovery and rotation

- Keep a secure offline backup of the private identity. Without it, artifacts encrypted to its recipient cannot be decrypted.
- If the private identity is lost, generate a new pair and update the repository variable and secret together.
- Before rotating, account for any still-retained workflow artifacts encrypted to the old recipient. Retain the old identity securely until those artifacts expire or are no longer needed.
- Never rotate by changing only one of the two settings.
- Do not run a production workflow merely to test the configuration. After both values are set, use the dedicated private-state authentication smoke test for repository access; the next scheduled workflow will exercise artifact encryption and decryption.

## Current operational finding

The repository variable `STATE_ARTIFACT_AGE_RECIPIENT` and matching `STATE_ARTIFACT_AGE_IDENTITY` secret were configured during the December 24, 2026 setup. This confirms the operator supplied both settings, but repository secrets cannot be inspected through the audit connection and configuration alone does not prove a runner can decrypt an artifact. Complete the private-state authentication smoke test, then verify a scheduled ingestion run reaches the encryption, decryption and persistence stages. If a run fails at preflight, recheck both settings without exposing their values.


## Windows automated setup

Use the [secure local encryption bootstrap](SECURE_LOCAL_ENCRYPTION_BOOTSTRAP.md) to generate or reuse an age identity locally and configure the Actions secret and variable through GitHub CLI. The private identity is not displayed or committed.
