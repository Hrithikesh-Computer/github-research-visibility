# Windows self-hosted media generation

## Provider and free-tier limits

The default voice provider is TTS.ai using the Piper model. The integration submits requests to `https://api.tts.ai/v1/tts/`, polls the returned job UUID at `/v1/speech/results/`, then downloads the result and uses FFmpeg to normalize it.

The anonymous free allowance documented by TTS.ai is 5,000 characters per day per IP, with a 500-character maximum per request. This project splits narration into chunks below that request limit and caps each generated narration at 4,500 characters. Free-tier use is for personal, non-commercial projects; do not use these outputs in monetized videos or client work without a suitable commercial license. Provider limits and terms can change; check the linked API and pricing pages before increasing limits.

- API documentation: https://tts.ai/api/
- Pricing and free-tier terms: https://tts.ai/pricing/

The config uses Piper because the provider's API documentation lists Piper among the free models. Kokoro is not the default because the provider's model table also labels it standard-tier. You may change the model and voice only after checking the current provider model/voice catalog and allowance.

## Windows runner setup

1. On a dedicated Windows 10/11 machine, install the GitHub Actions self-hosted runner for this repository.
2. Add the labels `windows`, `x64`, and `media-runner` to the runner. GitHub also adds `self-hosted`.
3. Install Python 3.12 and ensure `python` is on PATH.
4. Install FFmpeg and ensure `ffmpeg` is on PATH.
5. Confirm these fonts exist: `C:\Windows\Fonts\arial.ttf` and `C:\Windows\Fonts\arialbd.ttf`.
6. Ensure the runner service account can write to its work directory and has outbound HTTPS access to `api.tts.ai`.
7. In GitHub Actions, run **AI audio and video production (Windows self-hosted)** manually. Enter `GENERATE` in the confirmation field.

Do not install the runner on a personal machine that handles untrusted workflows or repositories. A self-hosted runner executes repository code with the runner account's permissions. Keep this workflow restricted to trusted maintainers and do not run it on pull requests from forks.

## Inputs and secrets

TTS.ai's anonymous free tier does not require an API key. If you create an account key, add it as the repository Actions secret `TTS_AI_API_KEY`; never commit it. The optional `OPENAI_API_KEY` is only used if the provider is deliberately switched to `openai_realtime`.

## Approval and publishing safeguards

Only written assets with an exact matching approved content revision and evidence-ID set can be processed. Media is written as a draft and requires a separate human media review. This workflow does not publish, schedule, send, or automatically approve anything. The generated manifest/artifact is retained for manual review; no state-branch push is performed automatically.

## Manual local test

From PowerShell in the repository root:

```powershell
python -m pip install -r requirements.txt
python -m py_compile scripts/generate_ai_media.py
python -m unittest discover -s tests -v
python scripts/generate_ai_media.py --state-dir data/ingestion --output-dir media-artifacts
```

Run only after a content revision has been approved and its evidence lineage is complete.
