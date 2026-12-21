"""Read-only demo page: shows one real transcript + minutes pair, produced earlier by
minutes.py. Makes no API calls, needs no API key, and is safe to deploy publicly:
nobody can trigger a transcription or spend your Groq quota from this page.

To update the example, run minutes.py on a real recording, then copy the two output
files into sample/ as transcript.txt and minutes.md (see sample/README.md)."""
import os
from pathlib import Path

import gradio as gr

SAMPLE_DIR = Path(__file__).with_name("sample")


def read(name, placeholder):
    path = SAMPLE_DIR / name
    try:
        text = path.read_text(encoding="utf-8").strip()
        return text if text else placeholder
    except FileNotFoundError:
        return placeholder


TRANSCRIPT = read("transcript.txt", "(no sample transcript yet — see sample/README.md)")
MINUTES = read("minutes.md", "(no sample minutes yet — see sample/README.md)")
SOURCE = read("source.txt", "Sample recording and its source are not configured yet.")

with gr.Blocks(title="Meeting Minutes Generator — demo") as demo:
    gr.Markdown(
        "# Meeting Minutes Generator\n"
        "Turns a meeting recording into a timestamped transcript and structured minutes "
        "(summary, decisions, action items) using Whisper and an LLM.\n\n"
        "This page shows one real example end to end. It's read-only: there's no upload "
        "here, since transcribing audio is slow (minutes, not seconds) and costs API "
        "quota, which a public page can't offer for free. "
        "The [GitHub repo](https://github.com/) has the full command-line tool to run on "
        "your own recordings."
    )
    gr.Markdown(f"**Source:** {SOURCE}")

    with gr.Tabs():
        with gr.Tab("Minutes (output)"):
            gr.Markdown(MINUTES)
        with gr.Tab("Transcript (input)"):
            gr.Markdown(f"```\n{TRANSCRIPT}\n```")

if __name__ == "__main__":
    demo.launch(
        server_name=os.getenv("HOST", "127.0.0.1"),
        server_port=int(os.getenv("PORT", "7880")),
    )