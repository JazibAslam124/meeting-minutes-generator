"""Public demo: drag-and-drop an audio file, get a transcript and minutes back, live.

Unlike demo_app.py (the static read-only page), this one actually calls Whisper and
an LLM on whatever the visitor uploads. That's a real cost and a real privacy surface,
so several limits apply and are shown on the page:
  - duration and file-size caps, so one upload can't eat the whole daily quota or time out
  - per-visitor and per-day request limits (throttle.py)
  - the uploaded file is only ever used from Gradio's own temp storage and the
    short-lived temp directory inside transcribe.transcribe(); nothing is written
    to permanent disk or kept after the request finishes
  - errors shown to visitors are generic; details go to the server log only
"""
import os
import subprocess
import time

import gradio as gr
from dotenv import load_dotenv

from minutes import MODEL, client, write_minutes
from throttle import RateLimiter
from transcribe import STT_MODEL, api_transcriber, transcribe

load_dotenv()

MAX_SECONDS = int(os.getenv("MAX_AUDIO_SECONDS", "480"))  # 8 minutes
MAX_MB = int(os.getenv("MAX_AUDIO_MB", "15"))
limiter = RateLimiter(
    per_ip=int(os.getenv("LIMIT_PER_IP_HOUR", "3")),
    per_day=int(os.getenv("LIMIT_PER_DAY", "15")),
)

NOTE = (
    f"Upload an audio file (mp3, wav, m4a...) up to {MAX_SECONDS // 60} minutes and "
    f"{MAX_MB} MB. It's transcribed with Whisper ({STT_MODEL}) and summarised with an "
    f"LLM ({MODEL}). **Don't upload private or sensitive recordings** — this is a public "
    "demo, the audio is sent to a third-party API for transcription, and this demo is "
    "rate-limited, so please keep clips short and use test/sample material."
)


def client_ip(request):
    if request is None:
        return "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def duration_seconds(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, timeout=15,
    )
    return float(out.stdout.strip())


def process(audio_path, context, request: gr.Request):
    if not audio_path:
        return "Upload an audio file first.", ""

    allowed, note = limiter.allow(client_ip(request))
    if not allowed:
        return note, ""

    size_mb = os.path.getsize(audio_path) / 1_000_000
    if size_mb > MAX_MB:
        return f"That file is {size_mb:.1f} MB; this demo only accepts up to {MAX_MB} MB.", ""

    try:
        dur = duration_seconds(audio_path)
    except Exception as err:
        print(f"ffprobe failed: {err!r}")
        dur = None
    if dur and dur > MAX_SECONDS:
        return (f"That clip is {dur / 60:.1f} minutes; this demo only processes clips up "
                f"to {MAX_SECONDS // 60} minutes."), ""

    try:
        run = api_transcriber(client, None, context.strip() or None)
        transcript = transcribe(audio_path, run)
        minutes_text = write_minutes(transcript)
    except Exception as err:
        print(f"processing failed: {err!r}")  # details stay server-side only
        return "Sorry, something went wrong processing that file. Please try again.", ""

    return minutes_text, transcript


with gr.Blocks(title="Meeting Minutes Generator") as demo:
    gr.Markdown("# Meeting Minutes Generator\nDrop in a short audio clip and get a transcript plus structured minutes, live.")
    gr.Markdown(NOTE)

    with gr.Row():
        with gr.Column(scale=1):
            audio = gr.Audio(sources=["upload"], type="filepath", label="Audio file")
            context = gr.Textbox(label="Context (optional)", placeholder="e.g. names and jargon to spell correctly")
            run_btn = gr.Button("Generate minutes", variant="primary")
        with gr.Column(scale=2):
            with gr.Tabs():
                with gr.Tab("Minutes (output)"):
                    minutes_out = gr.Markdown()
                with gr.Tab("Transcript (input)"):
                    transcript_out = gr.Textbox(lines=18)

    run_btn.click(process, [audio, context], [minutes_out, transcript_out])

demo.queue(default_concurrency_limit=2, max_size=10)

if __name__ == "__main__":
    demo.launch(
        server_name=os.getenv("HOST", "127.0.0.1"),
        server_port=int(os.getenv("PORT", "7880")),
    )