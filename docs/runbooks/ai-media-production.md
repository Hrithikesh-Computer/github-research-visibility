# Windows self-hosted media generation

## Provider and free-tier limits

The configured speech provider is TTS.ai with a free hosted speech model. The adapter uses the provider's asynchronous TTS job flow and normalizes returned audio with FFmpeg. The configuration is deliberately conservative: one approved source asset per run and no more than 4,500 narration characters.

Before relying on a provider/model/voice combination, confirm its availability and current limits in the provider's live documentation and account dashboard. Anonymous/free quotas, API payloads, model availability, voice IDs, and licensing can change. Do not assume the service is unlimited or suitable for commercial use. If the provider requires an API key, add it as the repository Actions secret `TTS_AI_API_KEY`; never commit it. The adapter supports a blank key for anonymous access if the provider currently permits it.

- API documentation: https://tts.ai/api/
- Pricing and terms: https://tts.ai/pricing/

## Windows runner setup

1. Install a GitHub Actions self-hosted runner on a dedicated Windows 10/11 machine.
2. Add labels `windows`, `x64`, and `media-runner`; GitHub adds `self-hosted`.
3. Install Python 3.12 and ensure `python` is on PATH.
4. Install FFmpeg and ensure `ffmpeg` is on PATH.
5. Confirm fonts `C:\Windows\Fonts\arial.ttf` and `C:\Windows\Fonts\arialbd.ttf` exist.
6. Ensure the runner service account can write to its work directory and reach the provider over HTTPS.
7. Run **AI audio and video production (Windows self-hosted)** manually and enter `GENERATE`.

A self-hosted runner executes repository code with the runner account's permissions. Use a dedicated machine, restrict workflow execution to trusted maintainers, and never run untrusted pull-request code on this runner.

## Approval and publishing safeguards

Only written assets with an exact matching approved content revision and evidence-ID set are processed. Media is written as a draft and requires a second human review. The workflow does not publish, schedule, send, approve, or push changes to the state branch. Generated media files and review manifests are uploaded as a downloadable GitHub Actions artifact for manual inspection and commit.

## Local PowerShell test

```powershell
python -m pip install -r requirements.txt
python -m py_compile scripts/generate_ai_media.py
python -m unittest discover -s tests -v
python scripts/generate_ai_media.py --state-dir data/ingestion --output-dir media-artifacts
```
