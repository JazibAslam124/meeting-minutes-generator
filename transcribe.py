import os
import tempfile

from audio import split_audio

STT_MODEL = os.getenv("STT_MODEL", "whisper-large-v3-turbo")
LOCAL_MODEL = os.getenv("LOCAL_WHISPER", "openai/whisper-small")


def stamp(seconds):
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def api_transcriber(client, language, context):
    def run(path):
        kwargs = {"model": STT_MODEL}
        if language:
            kwargs["language"] = language
        if context:
            kwargs["prompt"] = context  # whisper uses this to spell names and jargon right
        with open(path, "rb") as f:
            return client.audio.transcriptions.create(file=f, **kwargs).text.strip()
    return run


def local_transcriber():
    import torch
    from transformers import pipeline

    pipe = pipeline(
        "automatic-speech-recognition",
        model=LOCAL_MODEL,
        chunk_length_s=30,
        device=0 if torch.cuda.is_available() else -1,
    )
    return lambda path: pipe(str(path))["text"].strip()


def transcribe(audio_path, run):
    """Split the audio, transcribe each piece, return text with a [hh:mm:ss] marker per piece."""
    lines = []
    with tempfile.TemporaryDirectory() as tmp:
        pieces = split_audio(audio_path, tmp)
        for i, (start, path) in enumerate(pieces, 1):
            print(f"transcribing part {i}/{len(pieces)}")
            lines.append(f"[{stamp(start)}] {run(path)}")
    return "\n\n".join(lines)