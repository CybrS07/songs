"""User settings (download folder), saved to ~/.songs-downloader.json."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CONFIG_FILE = Path.home() / ".songs-downloader.json"
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "song"


def _load() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get_download_dir() -> Path:
    d = _load().get("download_dir")
    return Path(d) if d else DEFAULT_DIR


def set_download_dir(path: str) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(path.strip()))).resolve()
    p.mkdir(parents=True, exist_ok=True)  # raises if the location is invalid / not writable
    if not os.access(p, os.W_OK):
        raise PermissionError(f"Can't write to {p}")
    cfg = _load()
    cfg["download_dir"] = str(p)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return p


_PICKER = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
print(filedialog.askdirectory(initialdir=sys.argv[1], title="Choose download folder") or "", end="")
"""


def browse_folder() -> str | None:
    """Open the native folder picker on this PC. Returns the chosen path, or None if cancelled."""
    out = subprocess.run(
        [sys.executable, "-c", _PICKER, str(get_download_dir())],
        capture_output=True, text=True, timeout=600,
    )
    return out.stdout.strip() or None


def open_folder() -> None:
    d = get_download_dir()
    d.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(d)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(d)])
    else:
        subprocess.Popen(["xdg-open", str(d)])
