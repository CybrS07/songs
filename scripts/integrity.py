"""`update` records file hashes after an intended change; `check` fails if anything differs."""
import hashlib, json, os, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "integrity.json"
PATTERNS = ["src/songs/*.py", "src/songs/*.html", "src/songs/admin/*", "web/src/*", "web/public/*", "web/*.json",
            "web/*.ts", "web/index.html", "scripts/*.py", "Dockerfile", "vercel.json", "index.py", "web/src/bits/*", "render.yaml", "pyproject.toml", "uv.lock", ".github/workflows/*"]

def hashes():
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for pat in PATTERNS for p in sorted(ROOT.glob(pat)) if p.is_file()}

def live(site):
    """Compare the deployed scripts and styles with a fresh build of the repo."""
    bad = []
    static = ROOT / "src/songs/static"
    page = urllib.request.urlopen(site, timeout=180).read()  # free hosts take a while to wake
    for f in static.glob("assets/*"):
        name = f.relative_to(static).as_posix()
        if name.encode() not in page or urllib.request.urlopen(f"{site}/{name}", timeout=180).read() != f.read_bytes():
            bad.append(f"live site differs: {name}")
    if page.count(b"<script") != (static / "index.html").read_bytes().count(b"<script"):
        bad.append("live page has a different number of scripts")
    return bad

if __name__ == "__main__":
    if sys.argv[1:] == ["update"]:
        MANIFEST.write_text(json.dumps(hashes(), indent=1) + "\n")
        sys.exit()
    old, new = json.loads(MANIFEST.read_text()), hashes()
    bad = [f"changed: {k}" for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]
    if site := os.environ.get("SITE_URL", "").rstrip("/"):
        bad += live(site)
    print("\n".join(bad) or "OK")
    sys.exit(bool(bad))
