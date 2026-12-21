"""Offline tests: no API calls, no audio model. Run with: python -m unittest tests_offline -v
Needs ffmpeg on PATH for the audio-splitting test; that test is skipped without it."""
import os
import shutil
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("OPENAI_API_KEY", "test-key")  # no real key needed: every API call is faked

import httpx  # noqa: E402
import openai  # noqa: E402

import minutes  # noqa: E402
import transcribe  # noqa: E402
from audio import split_audio  # noqa: E402


def chat_reply(text):
    msg = types.SimpleNamespace(content=text)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


def stream_of(*pieces):
    return iter([types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=p))]) for p in pieces])


def rate_limit(message, retry_after=None):
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(429, headers=headers, request=httpx.Request("POST", "http://test"))
    return openai.RateLimitError(message, response=response, body=None)


class TimestampsAndSplitting(unittest.TestCase):
    def test_stamp_formats_hours_minutes_seconds(self):
        self.assertEqual(transcribe.stamp(0), "00:00:00")
        self.assertEqual(transcribe.stamp(3725), "01:02:05")

    def test_split_text_keeps_paragraphs_whole_and_under_size(self):
        text = "\n\n".join(f"[00:{i:02d}:00] " + "word " * 40 for i in range(10))
        pieces = minutes.split_text(text, 500)
        self.assertGreater(len(pieces), 1)
        for p in pieces:
            self.assertTrue(p.startswith("[") or p.strip())
        self.assertEqual(sum(p.count("[00:") for p in pieces), 10)  # no paragraph lost or duplicated

    def test_split_text_short_input_is_one_piece(self):
        self.assertEqual(len(minutes.split_text("hello\n\nworld", 1000)), 1)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_long_audio_is_cut_into_timed_pieces(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "long.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=frequency=300:duration=130", str(src)], check=True)
            out = Path(tmp) / "parts"
            out.mkdir()
            parts = split_audio(src, out, chunk_seconds=60)
            self.assertEqual([start for start, _ in parts], [0, 60, 120])
            self.assertTrue(all(p.exists() for _, p in parts))


class Transcription(unittest.TestCase):
    def test_pieces_are_stamped_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_parts = [(0, Path(tmp) / "a.flac"), (600, Path(tmp) / "b.flac")]
            with mock.patch("transcribe.split_audio", return_value=fake_parts):
                text = transcribe.transcribe("meeting.mp3", lambda p: f"said in {p.stem}")
        self.assertEqual(text, "[00:00:00] said in a\n\n[00:10:00] said in b")

    def test_api_transcriber_passes_language_and_context(self):
        seen = {}
        audio_api = types.SimpleNamespace(transcriptions=types.SimpleNamespace(
            create=lambda file, **kw: (seen.update(kw), types.SimpleNamespace(text=" hi "))[1]))
        run = transcribe.api_transcriber(types.SimpleNamespace(audio=audio_api), "en", "Denver City Council")
        # delete=False + explicit close: on Windows, a NamedTemporaryFile stays locked
        # while its own handle is open, so a second open() (inside `run`) would fail there.
        tmp = tempfile.NamedTemporaryFile(suffix=".flac", delete=False)
        tmp.close()
        try:
            self.assertEqual(run(tmp.name), "hi")
        finally:
            os.unlink(tmp.name)
        self.assertEqual(seen, {"model": transcribe.STT_MODEL, "language": "en", "prompt": "Denver City Council"})


class Minutes(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def fake_client(self, *responses):
        it = iter(responses)

        def create(**kwargs):
            self.calls.append(kwargs)
            r = next(it)
            if isinstance(r, Exception):
                raise r
            return r
        return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))

    def test_short_transcript_takes_one_step(self):
        minutes.client = self.fake_client(stream_of("# Meeting ", "minutes"))
        with mock.patch("builtins.print"):
            out = minutes.write_minutes("[00:00:00] short talk")
        self.assertEqual(out, "# Meeting minutes")
        self.assertEqual(len(self.calls), 1)

    def test_long_transcript_takes_notes_then_writes(self):
        long_text = "\n\n".join(f"[00:{i:02d}:00] " + "word " * 300 for i in range(4))
        with mock.patch.object(minutes, "PIECE_CHARS", 1500):
            n = len(minutes.split_text(long_text, 1500))
            minutes.client = self.fake_client(*[chat_reply("- note") for _ in range(n)], stream_of("done"))
            with mock.patch("builtins.print"):
                minutes.write_minutes(long_text)
        self.assertEqual(len(self.calls), n + 1)               # one notes call per piece, then the minutes
        self.assertEqual(self.calls[-1]["stream"], True)
        self.assertIn("- note", self.calls[-1]["messages"][1]["content"])

    def test_rate_limit_waits_as_the_server_asks(self):
        minutes.client = self.fake_client(rate_limit("requests per minute", retry_after="7"), chat_reply("ok"))
        with mock.patch("minutes.time.sleep") as sleep, mock.patch("builtins.print"):
            minutes.create(messages=[])
        sleep.assert_called_once_with(8.0)

    def test_daily_limit_stops_immediately(self):
        minutes.client = self.fake_client(rate_limit("Limit reached on tokens per day (TPD)"))
        with mock.patch("minutes.time.sleep") as sleep:
            with self.assertRaises(RuntimeError):
                minutes.create(messages=[])
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()