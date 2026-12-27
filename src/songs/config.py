"""Env + admin-editable site settings. Everything here is validated before it reaches a visitor."""
import base64, copy, json, os, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _line in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if (ROOT / ".env").exists() else []:
    _k, _s, _v = _line.partition("=")
    if _s and not _k.lstrip().startswith("#"):
        os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))

DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")
SECTIONS = ["input", "pending", "queue", "library"]
CHOICES = {"background_style": ["aurora", "blobs", "plain"], "icon": ["note", "disc", "headphones", "wave", "film"],
           "card_radius": ["0", "6", "12", "20"], "font": ["system", "serif", "mono", "rounded"],
           "side": [], "name": SECTIONS}
SITE_FILE = Path(__file__).with_name("site.json")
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
    "background_style": "aurora",
    "aurora_colors": {"first": "#3b47ff", "second": "#863bff", "third": "#e5484d"},
    "icon": "note",
    "card_radius": "12",
    "font": "system",
    "animated_title": True,
    "click_sparks": True,
    "spotlight_cards": True,
    "add_button": "Add links",
    "download_button": "Download",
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
    if (key in DEFAULTS["colors"] or key in DEFAULTS["aurora_colors"]) and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return default
    if CHOICES.get(key) and value not in CHOICES[key]:
        return default
    return value

# The host's disk is read-only, so admin edits are committed to the repo and redeployed.
TOKEN, REPO = os.environ.get("ADMIN_GH_TOKEN", ""), os.environ.get("SITE_REPO", "")

def _github(body=None):
    url = f"https://api.github.com/repos/{REPO}/contents/src/songs/site.json"
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, method="PUT" if body else "GET",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def _current():
    """(settings, sha) as stored in GitHub; sha is None before the first save."""
    try:
        f = _github()
        return json.loads(base64.b64decode(f["content"])), f["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return {}, None

def load(fresh=False) -> dict:
    if fresh and TOKEN and REPO:
        raw = _current()[0]
    else:
        try:
            raw = json.loads(SITE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
    return _clean(raw, copy.deepcopy(DEFAULTS))

def save(data) -> dict:
    clean = _clean(data, DEFAULTS)
    text = json.dumps(clean, indent=2)
    if TOKEN and REPO:
        sha = _current()[1]
        body = {"message": "Update site settings", "content": base64.b64encode(text.encode()).decode()}
        _github(body | ({"sha": sha} if sha else {}))
    else:
        SITE_FILE.write_text(text, encoding="utf-8")
    return clean
