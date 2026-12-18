# Windows self-hosted media generation

## Hosted free speech model

The default provider is TTS.ai hosted Kokoro, model `kokoro`, voice `af_heart`. TTS.ai currently documents anonymous free-model API use without an API key, with a 5,000-character daily allowance per IP and a 500-character maximum per anonymous request. This project splits narration into 450-character chunks and caps one approved narration at 4,500 characters.

TTS.ai documents the API as an asynchronous job: POST to `https://api.tts.ai/v1/tts/`, poll `https://api.tts.ai/v1/speech/results/?uuid=...`, and download the returned `result_url`. FFmpeg normalizes the downloaded audio to mono PCM16/24kHz before MP3 and MP4 assembly.

Free-tier output is for personal, non-commercial use. Do not use it in monetized videos or client work unless you have a suitable commercial license. Provider terms, model availability, voices, quotas and rate limits can change; verify before use.

- API documentation: https://tts.ai/api/
- Free-tier overview: https://tts.ai/tools/free-tts/
- Voice catalog: `GET https://api.tts.ai/v1/voices/?model=kokoro&language=en`

## Windows runner setup

1. Install a GitHub Actions self-hosted runner on a dedicated Windows 10/11 machine.
2. Add labels `windows`, `x64`, and `media-runner`; GitHub adds `self-hosted`.
3. Install Python 3.12 and ensure `python` is on PATH.
4. Install FFmpeg and ensure `ffmpeg` is on PATH.
5. Confirm fonts `C:\Windows\Fonts\arial.ttf` and `C:\Windows\Fonts\arialbd.ttf` exist.
6. Ensure the runner service account can write to its work directory and reach `api.tts.ai` over HTTPS.
7. Run **AI audio and video production (Windows self-hosted)** manually and enter `GENERATE`.

A self-hosted runner executes repository code with the runner account's permissions. Use a dedicated machine, restrict workflow execution to trusted maintainers, and never run untrusted pull-request code on this runner.

## Secrets

Anonymous free use requires no API key according to the provider documentation. If you create a provider account key, add it as the repository Actions secret `TTS_AI_API_KEY`; never commit it. The optional `OPENAI_API_KEY` is only used if you deliberately switch the provider to `openai_realtime`.

## Approval and publishing safeguards

Only written assets with an exact matching approved content revision and evidence-ID set are processed. Media is written as a draft and requires a second human review. The workflow does not publish, schedule, send, approve, or push changes to the state branch. Generated media files and review manifests are uploaded as a GitHub Actions artifact for manual inspection and commit.

## Local PowerShell test

```powershell
python -m pip install -r requirements.txt
python -m py_compile scripts/generate_ai_media.py
python -m unittest discover -s tests -v
python scripts/generate_ai_media.py --state-dir data/ingestion --output-dir media-artifacts
```
