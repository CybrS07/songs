"""YouTube download logic (pytubefix + bundled ffmpeg for merging)."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import imageio_ffmpeg
from pytubefix import Playlist, YouTube

import os

# Fixed on purpose: no HD. Not an env or admin setting.
MAX_HEIGHT = 480
MAX_SECONDS = int(os.environ.get("MAX_MINUTES", "20")) * 60

ProgressFn = Callable[[float, str], None]


def safe_name(title: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip().rstrip(".")
    return name[:150] or "video"


def _res_num(res: str | None) -> int:
    return int(res.rstrip("p")) if res else 0


def get_info(url: str) -> dict:
    try:
        yt = YouTube(url)
    except Exception:
        raise ValueError("Not a valid YouTube link.") from None
    resolutions = sorted(
        {s.resolution for s in yt.streams.filter(only_video=True, file_extension="mp4") if s.resolution and _res_num(s.resolution) <= MAX_HEIGHT},
        key=_res_num,
        reverse=True,
    )
    return {
        "url": yt.watch_url,
        "title": yt.title,
        "author": yt.author,
        "length": yt.length,
        "thumbnail": yt.thumbnail_url,
        "resolutions": resolutions,
    }


def is_playlist(url: str) -> bool:
    return "list=" in url and "watch?v=" not in url or "/playlist" in url


def playlist_urls(url: str) -> list[str]:
    return list(Playlist(url).video_urls)


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    i = 1
    while True:
        p = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not p.exists():
            return p
        i += 1


def download(url: str, kind: str = "audio", resolution: str | None = None,
             progress: ProgressFn | None = None, dest: Path = Path("song")) -> Path:
    """Download a video. kind='audio' -> .m4a, kind='video' -> merged .mp4."""
    progress = progress or (lambda pct, msg: None)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)

    # Each stream download reports into its own slice of the 0-100 bar.
    span = {"start": 0.0, "size": 100.0, "label": ""}

    def on_progress(stream, _chunk, remaining):
        done = 1 - remaining / stream.filesize
        progress(span["start"] + done * span["size"], span["label"])

    yt = YouTube(url, on_progress_callback=on_progress)
    if yt.length > MAX_SECONDS:
        raise RuntimeError("Video is longer than the allowed limit.")
    title = safe_name(yt.title)
    audio = yt.streams.filter(only_audio=True, file_extension="mp4").order_by("abr").last()
    if audio is None:
        raise RuntimeError("No audio stream found.")

    if kind == "audio":
        span.update(start=0, size=100, label="Downloading audio")
        out = _unique(dest / f"{title}.m4a")
        audio.download(output_path=str(out.parent), filename=out.name)
        progress(100, "Done")
        return out

    # Video: prefer H.264 (avc1) mp4 for playback compatibility, at the asked resolution or best.
    videos = [s for s in yt.streams.filter(only_video=True, file_extension="mp4")
              if s.resolution and _res_num(s.resolution) <= MAX_HEIGHT]
    if resolution:
        videos = [s for s in videos if s.resolution == resolution] or videos
    if not videos:
        raise RuntimeError("No video stream found.")
    videos.sort(key=lambda s: (_res_num(s.resolution), (s.video_codec or "").startswith("avc1")), reverse=True)
    if resolution:
        same = [s for s in videos if s.resolution == videos[0].resolution]
        video = next((s for s in same if (s.video_codec or "").startswith("avc1")), same[0])
    else:
        video = videos[0]

    out = _unique(dest / f"{title} [{video.resolution}].mp4")
    with tempfile.TemporaryDirectory() as tmp:
        span.update(start=0, size=80, label=f"Downloading video ({video.resolution})")
        vpath = video.download(output_path=tmp, filename="video.mp4")
        span.update(start=80, size=15, label="Downloading audio")
        apath = audio.download(output_path=tmp, filename="audio.m4a")
        progress(95, "Merging")
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-i", vpath, "-i", apath, "-c", "copy", str(out)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg merge failed: {result.stderr.strip()}")
    progress(100, "Done")
    return out
