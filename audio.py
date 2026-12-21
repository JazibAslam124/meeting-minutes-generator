import subprocess
from pathlib import Path

CHUNK_SECONDS = 600  # 10 min of 16kHz mono flac is roughly 10 MB, well under the 25 MB limit


def split_audio(path, workdir, chunk_seconds=CHUNK_SECONDS):
    """Re-encode to 16kHz mono flac and cut into fixed-length pieces.
    Returns [(start_second, piece_path), ...]."""
    pattern = Path(workdir) / "part_%03d.flac"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", "16000",
        "-f", "segment", "-segment_time", str(chunk_seconds), str(pattern),
    ]
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        raise SystemExit("ffmpeg not found. Install it first (e.g. `sudo apt install ffmpeg` or `brew install ffmpeg`).")
    except subprocess.CalledProcessError:
        raise SystemExit(f"ffmpeg could not read {path}")

    parts = sorted(Path(workdir).glob("part_*.flac"))
    return [(i * chunk_seconds, p) for i, p in enumerate(parts)]