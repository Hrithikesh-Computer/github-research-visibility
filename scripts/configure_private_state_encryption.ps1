[CmdletBinding()]
param(
    [string]$Repository = "Hrithikesh-Computer/github-research-visibility"
)

$ErrorActionPreference = "Stop"

if ($Repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found. Install age and GitHub CLI, then retry."
    }
}

Require-Command "age-keygen"
Require-Command "gh"

& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) {
    throw "GitHub CLI is not authenticated. Run: gh auth login"
}

$directory = Join-Path $env:LOCALAPPDATA "GitHubResearchVisibility\age"
$identityPath = Join-Path $directory "state-identity.txt"
New-Item -ItemType Directory -Path $directory -Force | Out-Null

# Restrict the identity directory to the current Windows user.
$principal = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls $directory /inheritance:r /grant:r "$($principal):(OI)(CI)F" /T | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Could not restrict permissions on the local identity directory."
}

# Do not overwrite an existing identity: older encrypted artifacts may depend on it.
if (-not (Test-Path -LiteralPath $identityPath)) {
    & age-keygen -o $identityPath 2>$null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $identityPath)) {
        throw "age-keygen could not create the identity file."
    }
    Write-Host "Created a new local age identity."
}
else {
    Write-Host "Using the existing local age identity; it will not be overwritten."
}

$recipient = (& age-keygen -y $identityPath 2>$null).Trim()
if ($LASTEXITCODE -ne 0 -or $recipient -notmatch '^age1[0-9a-z]+$') {
    throw "The local age identity is invalid; no GitHub settings were changed."
}

# File redirection preserves the identity bytes and avoids printing the private identity.
$quotedPath = '"' + $identityPath.Replace('"', '""') + '"'
$command = "gh secret set STATE_ARTIFACT_AGE_IDENTITY --repo $Repository < $quotedPath"
& cmd.exe /d /c $command
if ($LASTEXITCODE -ne 0) {
    throw "Could not upload the identity as a GitHub Actions secret."
}

& gh variable set STATE_ARTIFACT_AGE_RECIPIENT --repo $Repository --body $recipient
if ($LASTEXITCODE -ne 0) {
    throw "Could not set the public age recipient variable."
}

Write-Host ""
Write-Host "Encryption configuration uploaded successfully."
Write-Host "Repository: $Repository"
Write-Host "Variable: STATE_ARTIFACT_AGE_RECIPIENT"
Write-Host "Secret: STATE_ARTIFACT_AGE_IDENTITY (value not displayed)"
Write-Host "Local identity: $identityPath"
Write-Warning "Back up the identity file in an encrypted password manager or secure offline store. Do not commit it, upload it, or paste it into chat. Losing it can make existing encrypted state unrecoverable."
Write-Host "Next: verify the next scheduled workflow run. Do not manually dispatch production workflows."
) {
    throw "Repository must use owner/name form."
}

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found. Install age and GitHub CLI, then retry."
    }
}

Require-Command "age-keygen"
Require-Command "gh"

& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) {
    throw "GitHub CLI is not authenticated. Run: gh auth login"
}

$directory = Join-Path $env:LOCALAPPDATA "GitHubResearchVisibility\age"
$identityPath = Join-Path $directory "state-identity.txt"
New-Item -ItemType Directory -Path $directory -Force | Out-Null

# Do not overwrite an existing identity: older encrypted artifacts may depend on it.
if (-not (Test-Path -LiteralPath $identityPath)) {
    & age-keygen -o $identityPath 2>$null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $identityPath)) {
        throw "age-keygen could not create the identity file."
    }
    Write-Host "Created a new local age identity."
}
else {
    Write-Host "Using the existing local age identity; it will not be overwritten."
}

$recipient = (& age-keygen -y $identityPath 2>$null).Trim()
if ($LASTEXITCODE -ne 0 -or $recipient -notmatch '^age1[0-9a-z]+$') {
    throw "The local age identity is invalid; no GitHub settings were changed."
}

# File redirection preserves the identity bytes and avoids printing the private identity.
$quotedPath = '"' + $identityPath.Replace('"', '""') + '"'
$command = "gh secret set STATE_ARTIFACT_AGE_IDENTITY --repo $Repository < $quotedPath"
& cmd.exe /d /c $command
if ($LASTEXITCODE -ne 0) {
    throw "Could not upload the identity as a GitHub Actions secret."
}

& gh variable set STATE_ARTIFACT_AGE_RECIPIENT --repo $Repository --body $recipient
if ($LASTEXITCODE -ne 0) {
    throw "Could not set the public age recipient variable."
}

Write-Host ""
Write-Host "Encryption configuration uploaded successfully."
Write-Host "Repository: $Repository"
Write-Host "Variable: STATE_ARTIFACT_AGE_RECIPIENT"
Write-Host "Secret: STATE_ARTIFACT_AGE_IDENTITY (value not displayed)"
Write-Host "Local identity: $identityPath"
Write-Warning "Back up the identity file in an encrypted password manager or secure offline store. Do not commit it, upload it, or paste it into chat. Losing it can make existing encrypted state unrecoverable."
Write-Host "Next: verify the next scheduled workflow run. Do not manually dispatch production workflows."
