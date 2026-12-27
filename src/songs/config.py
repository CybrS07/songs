"""Env + admin-editable site settings. Everything here is validated before it reaches a visitor."""
import copy, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _line in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if (ROOT / ".env").exists() else []:
    _k, _s, _v = _line.partition("=")
    if _s and not _k.lstrip().startswith("#"):
        os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))

DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")
SECTIONS = ["input", "pending", "queue", "library"]
DEFAULTS = {
    "title": "Songs Downloader",
    "description": "Download audio or video you own or have permission to save.",
    "keywords": "audio download, video download, playlist",
    "placeholder": "Paste YouTube links or playlists, one per line",
    "hint": "Ctrl+Enter to add. Playlists get expanded.",
    "footer": "Copyright reserved 2026 by cybrdrf",
    "contact_email": "",
    "colors": {"bg": "#04041f", "card": "#181b22", "accent": "#e5484d", "text": "#e8eaed"},
    "animated_background": True,
    "animated_icons": True,
    "sections": [{"name": n, "visible": True} for n in SECTIONS],
    "links": [{"label": n, "url": ""} for n in ("Instagram", "GitHub", "YouTube")],
}
LIMITS = {"links": 8, "sections": len(SECTIONS)}
TEMPLATES = {k: DEFAULTS[k][0] for k in LIMITS}

def _clean(value, default, key=""):
    if isinstance(default, dict):
        value = value if isinstance(value, dict) else {}
        return {k: _clean(value.get(k, d), d, k) for k, d in default.items()}
    if isinstance(default, list):
        value = value if isinstance(value, list) else default
        return [_clean(v, TEMPLATES[key], key) for v in value[: LIMITS[key]]]
    if type(value) is not type(default):
        return default
    if isinstance(value, bool):
        return value
    value = value.strip()[:500]
    if key in ("url",) and value and not re.fullmatch(r"https://[^\s\"'<>]+", value):
        return ""
    if key in DEFAULTS["colors"] and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return default
    if key == "name" and value not in SECTIONS:
        return default
    return value

def load() -> dict:
    raw = {}
    # Free hosts wipe DATA_DIR, so a site.json committed next to this file is the lasting copy.
    for path in (DATA_DIR / "site.json", Path(__file__).with_name("site.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            pass
    return _clean(raw, copy.deepcopy(DEFAULTS))

def save(data) -> dict:
    clean = _clean(data, DEFAULTS)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DATA_DIR / "site.tmp"
    tmp.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    tmp.replace(DATA_DIR / "site.json")
    return clean
