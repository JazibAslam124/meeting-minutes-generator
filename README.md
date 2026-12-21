# Meeting Minutes Generator

Turns a meeting recording into structured minutes: a timestamped transcript, then a markdown summary with decisions and action items with owners and deadlines.

Built while working through an LLM engineering course, then extended with a free-tier setup, long-recording handling, rate-limit retries and an offline test suite.

## Pipeline

```
audio/video ──► ffmpeg: 16 kHz mono FLAC, cut into 10-minute pieces
            ──► Whisper (Groq API, or local model) per piece ──► transcript with [hh:mm:ss] markers
            ──► short transcript: one LLM call writes the minutes
                long transcript:  LLM takes notes per part ──► LLM writes the minutes from those notes
            ──► <name>_minutes.md
```

The map-reduce step keeps each request small. A two-hour meeting would not fit in one prompt, so notes are taken per section first and the final minutes are written from those notes.

## Setup

You need Python 3.10+ and ffmpeg (`sudo apt install ffmpeg`, `brew install ffmpeg`, or `winget install ffmpeg` on Windows).

```bash
pip install -r requirements.txt
cp .env.example .env        # add your Groq key
python minutes.py meeting.mp3 --context "Project kickoff"
```

## Usage

```bash
python minutes.py meeting.mp3                       # transcribe, then write minutes
python minutes.py meeting.mp4 --language en         # video files work too (ffmpeg reads the audio)
python minutes.py meeting.mp3 --context "Denver City Council, Councilmember Ortiz"   # names and jargon
python minutes.py --from-transcript meeting_transcript.txt   # re-run the minutes step only
python minutes.py meeting.mp3 --backend local       # run Whisper on your own machine (see below)
```

- `--context` gives Whisper a list of names and terms it should spell correctly.
- `--from-transcript` skips transcription, so you can iterate on the prompt without using the speech API again.
- The transcript is saved as `<name>_transcript.txt`, and the minutes as `<name>_minutes.md`.

### Local transcription

`--backend local` runs an open-source Whisper model with Hugging Face `transformers`. Install the extras first (`pip install -r requirements-local.txt`). It needs more memory and is much slower without a GPU. Use `LOCAL_WHISPER` in `.env` to pick a model size.

## Tests

```bash
python -m unittest tests_offline -v
```

The 10 tests cover timestamps, splitting long transcripts without losing paragraphs, audio cutting (skipped without ffmpeg), transcription ordering, the choice between one-step and map-reduce summaries, and rate-limit handling. They use fake API responses, so they cost nothing and need no key.

## Files

| File | Purpose |
|---|---|
| `minutes.py` | command-line entry point, summarising and the minutes prompt |
| `transcribe.py` | Whisper backends (API or local) and timestamped assembly |
| `audio.py` | ffmpeg splitting into timed pieces |
| `tests_offline.py` | offline test suite |
| `requirements.txt` / `requirements-local.txt` | core and optional local-model dependencies |
| `demo_app.py` | read-only public demo page (no API calls, no uploads) |
| `sample/` | the real transcript + minutes example shown by the demo |
| `deploy/` | systemd service and Caddy config for deploying the demo |
| `DEPLOY.md` | step-by-step deployment instructions |

## Limitations

- **Not measured on real meetings.** The offline tests cover the code paths, but I haven't checked transcript accuracy or the quality of the minutes on a real recording. Test a few real meetings yourself and note what it gets wrong (speaker names, numbers, action owners).
- **Speaker identification is not included.** The transcript has no speaker labels, so owners in the action items are only as good as what was said aloud.
- **Upload size limits.** Each piece is kept small to stay under the speech API's upload limit. Check Groq's current limit before changing `CHUNK_SECONDS`.
- **Free-tier quotas** limit how many hours of audio you can process per day.
- **The minutes can invent details.** The prompt says not to, but read the output against the recording before sharing it.

## Live demo

`app.py` is a real drag-and-drop web demo: upload a short audio clip and get a live
transcript + minutes back, generated on the spot. Since this calls Whisper and an LLM
per upload, it has safety limits built in — a duration cap, a file-size cap, and
per-visitor/per-day rate limits (`throttle.py`) — so a public link can't run away with
your API quota. Uploaded audio is never written to permanent storage.

**Live demo:** _add your deployed link here_

A second, API-free page (`demo_app.py`) is also included as a fallback: it shows one
pre-made transcript + minutes example with zero API calls and no `.env` needed at
all, useful if you'd rather not run a public upload endpoint. See `sample/README.md`
if you want to use that one instead.

## Possible next steps

- Speaker diarisation (who said what), for example with pyannote
- Evaluating minutes against hand-written reference minutes