# Cloud-hosted audio and video production

Media generation runs on a GitHub-hosted Ubuntu runner. Your personal Windows machine and self-hosted runner are no longer required.

## Runtime

- Runner: `ubuntu-latest`
- Python: 3.12
- FFmpeg: installed from Ubuntu packages during the workflow
- Fonts: DejaVu Sans regular and bold, installed from Ubuntu packages
- Speech provider: TTS.ai Piper by default
- Output: narrated MP3, 16:9 MP4, transcript, subtitles and storyboard

The workflow is manually dispatched from `main`. Enter `GENERATE` to confirm generation. It selects only written assets whose exact revision and evidence-ID set have an approval record. Generated media is a separate draft and requires its own review.

## Run it

1. Open **Actions → AI audio and video production (GitHub-hosted Linux)**.
2. Choose **Run workflow** on `main`.
3. Enter `GENERATE` in the confirmation field.
4. Wait for the run to finish.
5. Download the `engineering-media-drafts` artifact and inspect the media and review records.

The workflow checks out the separate private state repository at `main` and commits generated media files, manifests and review records under `data/ingestion/media/`. It also uploads an Actions artifact for convenient inspection. These are private drafts only; the workflow does not publish media externally or schedule social posts.

## Provider and quotas

TTS.ai Piper is configured as the default provider. Anonymous use may be subject to provider quotas, IP-level rate limits, availability and licensing terms. Confirm current provider terms before commercial or monetized use. If a provider key is used, store it as the repository Actions secret `TTS_AI_API_KEY`; never commit it.

The optional OpenAI Realtime adapter requires the `OPENAI_API_KEY` Actions secret and an intentional provider/configuration change. It is not selected by this workflow configuration.

## Safety

- Only exact-revision approved written content is eligible.
- Media starts in draft state and requires a separate human review.
- The application checkout is read-only; the private state checkout is writable only so the workflow can persist generated draft files and review records.
- Generated files and draft review records are committed to the private state repository, never to this public code repository.
- No external publication or scheduling capability is invoked.
- Never run untrusted pull-request code with privileged secrets.
