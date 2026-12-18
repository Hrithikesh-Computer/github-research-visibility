# AI audio and video production

## Purpose

Create a narrated audio briefing and a 16:9 motion-graphics video from an already-approved written content asset. Article approval does not approve the generated voice, audio, subtitles, or video.

## Provider

The first implementation uses OpenAI Realtime over a server-side WebSocket with model gpt-realtime-2.1-mini and a configured built-in voice. It requests PCM audio at 24 kHz, then uses FFmpeg to encode MP3 and assemble H.264/AAC MP4.

Official references:
- https://developers.openai.com/api/docs/guides/realtime-conversations
- https://developers.openai.com/api/docs/guides/voice-websockets

The older Speech API models are not used because OpenAI currently lists them as deprecated and scheduled for shutdown on 2027-01-06.

## Approval gate

Only technical_note or dev_article assets with a matching content approval are accepted. The approval must be approved, match the exact content revision, and contain the exact evidence-ID set. The body hash is verified before narration.

## Outputs

- narration.mp3
- briefing.mp4
- transcript.txt
- subtitles.vtt
- storyboard.json
- media_manifest.jsonl
- media_approvals.jsonl
- media_summary.json

Binary files are uploaded as a GitHub Actions artifact for 30 days. Provenance and review records are persisted to ingestion-state.

## Video format

The initial format is a 16:9 narrated motion-graphics briefing: branded slides, source-backed text, AI voiceover, and subtitles. It is not photorealistic generative footage. Subtitle timing is estimated from text length and must be checked before external use.

## Disclosure and safety

- AI-generated voice is disclosed in narration, video footer, and metadata.
- Media begins as a draft and requires a second human approval.
- Direct publishing and social scheduling are disabled.
- API keys remain in GitHub Actions secrets and are never written to artifacts or logs.

## Setup

Add a repository Actions secret named OPENAI_API_KEY. Do not put the key in config files, commits, workflow text, or chat messages. The workflow skips safely when the secret is absent.

Install FFmpeg and DejaVu fonts for local runs. Then run:

    python -m py_compile scripts/generate_ai_media.py
    python -m unittest discover -s tests -v
    OPENAI_API_KEY=... python scripts/generate_ai_media.py --state-dir data/ingestion --output-dir media-artifacts

## Cost control

The workflow is weekly but generates only for an explicitly approved content revision, is limited to one asset per run, and reuses media when the exact source revision and narration hash are unchanged.
