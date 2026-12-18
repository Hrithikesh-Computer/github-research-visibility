# Windows self-hosted media generation

## Hosted free speech model

The configured provider is TTS.ai using the Piper model (`piper`) with an English voice. TTS.ai's API documentation lists Piper, VITS, MeloTTS and Kokoro as free models in its current free-tier overview; confirm the current model and voice catalogue before changing the configuration.

TTS.ai documents anonymous free use without an API key, up to 5,000 characters per day per IP, 500 characters per request and 10 requests per minute. The generator splits text into 450-character requests and caps one narration at 4,500 characters. Actual quota can be shared with other requests from the same public IP. If the free allowance is exhausted, generation stops; it does not silently switch to a paid provider.

The configured voice is resolved from the provider's live voice catalogue at runtime, so the workflow does not rely on a hard-coded provider voice ID. The documented API flow is:
1. POST JSON to `https://api.tts.ai/v1/tts/` with model, text, voice and output format.
2. Poll `https://api.tts.ai/v1/speech/results/?uuid=...` every 1–2 seconds.
3. Download the returned `result_url`.

FFmpeg normalizes the returned MP3 to mono PCM16/24kHz before the media renderer creates MP3 and MP4 outputs.

Free-tier use is limited by the provider's terms and quota. Confirm current usage rights before commercial or monetized use. API documentation and pricing can change:
- API docs: https://tts.ai/api/
- Free-tier terms: https://tts.ai/pricing/
- Voice catalog: `GET https://api.tts.ai/v1/voices/?model=piper&language=en`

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

Anonymous free use does not require an API key. If you create a provider account key, add it as the repository Actions secret `TTS_AI_API_KEY`; never commit it. The optional `OPENAI_API_KEY` is only used if you deliberately switch the provider to `openai_realtime`.

## Approval and publishing safeguards

Only written assets with an exact matching approved content revision and evidence-ID set are processed. Media is written as a draft and requires a second human review. The workflow does not publish, schedule, send, approve, or push changes to the state branch. Generated media files and review manifests are uploaded as a GitHub Actions artifact for manual inspection and commit.

## Local PowerShell test

```powershell
python -m pip install -r requirements.txt
python -m py_compile scripts/generate_ai_media.py
python -m unittest discover -s tests -v
python scripts/generate_ai_media.py --state-dir data/ingestion --output-dir media-artifacts
```
