import argparse
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

from transcribe import api_transcriber, local_transcriber, transcribe

load_dotenv()
client = OpenAI()
MODEL = os.getenv("MODEL", "gpt-4.1-mini")
PIECE_CHARS = 12_000

NOTES_PROMPT = """You get one part of a meeting transcript (timestamps in [hh:mm:ss]).
Pull out, as terse bullet points: topics discussed, decisions made, action items
(with the owner and deadline if they were said out loud), open questions.
Only use what is in the text. Don't guess names or dates."""

MINUTES_PROMPT = """You write meeting minutes from a transcript or from notes taken on it.
Use this markdown layout:

# Meeting minutes
## Summary          (3-5 sentences)
## Attendees        (only if names are mentioned)
## Discussion       (bullets grouped by topic)
## Decisions
## Action items     (table: owner | task | deadline, use "unassigned" / "none stated" when unknown)

Don't invent anything that isn't in the source."""


def create(**kwargs):
    """Chat call with retries. Honours the server's retry-after header; a daily quota stops at once."""
    for attempt in range(1, 6):
        try:
            return client.chat.completions.create(model=MODEL, **kwargs)
        except RateLimitError as err:
            if "per day" in str(err).lower() or "(tpd)" in str(err).lower():
                raise RuntimeError(f"daily limit reached for {MODEL}, try again tomorrow or use another model") from err
            try:
                wait = float(err.response.headers["retry-after"]) + 1
            except (AttributeError, KeyError, TypeError, ValueError):
                wait = 15 * attempt
            print(f"rate limited, waiting {wait:.0f}s")
            time.sleep(wait)
    raise RuntimeError("still rate limited after several retries")


def split_text(text, size):
    pieces, current = [], ""
    for para in text.split("\n\n"):
        if current and len(current) + len(para) > size:
            pieces.append(current)
            current = ""
        current += para + "\n\n"
    if current.strip():
        pieces.append(current)
    return pieces


def write_minutes(transcript):
    pieces = split_text(transcript, PIECE_CHARS)
    if len(pieces) == 1:
        source = pieces[0]
    else:
        notes = []
        for i, piece in enumerate(pieces, 1):
            print(f"taking notes on part {i}/{len(pieces)}")
            resp = create(messages=[
                {"role": "system", "content": NOTES_PROMPT},
                {"role": "user", "content": piece},
            ])
            notes.append(resp.choices[0].message.content)
        source = "\n\n".join(notes)

    stream = create(
        messages=[
            {"role": "system", "content": MINUTES_PROMPT},
            {"role": "user", "content": source},
        ],
        stream=True,
    )
    text = ""
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            piece = chunk.choices[0].delta.content
            print(piece, end="", flush=True)
            text += piece
    print()
    return text


def main():
    ap = argparse.ArgumentParser(description="Turn a meeting recording into minutes")
    ap.add_argument("audio", nargs="?", help="audio/video file (mp3, wav, m4a, mp4...)")
    ap.add_argument("--backend", choices=["api", "local"], default="api")
    ap.add_argument("--language", help="ISO code like en or de (default: auto-detect)")
    ap.add_argument("--context", help="names/jargon hint for whisper, e.g. 'Denver City Council'")
    ap.add_argument("--from-transcript", help="skip transcription and use this text file")
    ap.add_argument("--out", help="minutes file (default: <audio>_minutes.md)")
    args = ap.parse_args()

    if args.from_transcript:
        transcript = Path(args.from_transcript).read_text(encoding="utf-8")
        stem = Path(args.from_transcript).stem.removesuffix("_transcript")
    elif args.audio:
        run = local_transcriber() if args.backend == "local" else api_transcriber(
            client, args.language, args.context
        )
        transcript = transcribe(args.audio, run)
        stem = Path(args.audio).stem
        Path(f"{stem}_transcript.txt").write_text(transcript, encoding="utf-8")
        print(f"transcript saved to {stem}_transcript.txt\n")
    else:
        ap.error("give an audio file or --from-transcript")

    minutes = write_minutes(transcript)
    out = args.out or f"{stem}_minutes.md"
    Path(out).write_text(minutes, encoding="utf-8")
    print(f"\nsaved to {out}")


if __name__ == "__main__":
    main()