"""Flask API + server for the React UI."""
import hmac, html, os, secrets, shutil, threading, time, uuid
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import config
from .downloader import download, get_info, is_playlist, playlist_urls

PKG = Path(__file__).parent
STATIC_DIR, ADMIN_DIR = PKG / "static", PKG / "admin"
MEDIA_EXT = {".mp4", ".m4a", ".webm", ".mp3"}
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
MAX_ITEMS = 20
TTL = 3600  # downloaded files and finished jobs live one hour

ADMIN_PATH = os.environ.get("ADMIN_PATH", "").strip("/")
ADMIN_USER = os.environ.get("ADMIN_USER", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
# A weak or missing setup turns the panel off (404) instead of leaving it guessable.
ADMIN_ON = len(ADMIN_PATH) >= 8 and bool(ADMIN_USER) and len(ADMIN_PASSWORD) >= 12

app = Flask(__name__, static_folder=None)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_NAME="sid", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=86400, MAX_CONTENT_LENGTH=64 * 1024,
)
if os.environ.get("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# shortcut: jobs and rate limits live in memory, so run ONE worker; use Redis to scale out.
jobs: dict[str, dict] = {}
hits: dict[tuple, deque] = defaultdict(deque)
pool = ThreadPoolExecutor(max_workers=3)

def limit(name, count, window):
    q, now = hits[(name, request.remote_addr)], time.time()
    while q and q[0] < now - window:
        q.popleft()
    if len(q) >= count:
        abort(429, "Too many requests. Try again in a few minutes.")
    q.append(now)

def user_id():
    if "uid" not in session:
        session["uid"] = uuid.uuid4().hex
        session.permanent = True
    return session["uid"]

def user_dir() -> Path:
    d = config.DATA_DIR / "files" / user_id()
    d.mkdir(parents=True, exist_ok=True)
    return d

def cleanup():
    old = time.time() - TTL
    for f in (config.DATA_DIR / "files").glob("*/*"):
        if f.is_file() and f.stat().st_mtime < old:
            f.unlink(missing_ok=True)
    for d in (config.DATA_DIR / "files").glob("*"):
        if d.stat().st_mtime < old and not any(d.iterdir()):
            shutil.rmtree(d, ignore_errors=True)
    for k, j in list(jobs.items()):
        if j["status"] in ("done", "error") and j["created"] < old:
            jobs.pop(k, None)

def valid_url(u):
    if not isinstance(u, str) or len(u) > 300:
        return False
    try:
        p = urlsplit(u)
        return p.scheme == "https" and p.hostname in YT_HOSTS and p.port is None and not p.username
    except ValueError:
        return False

@app.before_request
def guard():
    # Cross-site pages cannot send a custom header without CORS, which we never grant.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "app":
        abort(403)

@app.after_request
def headers(r):
    r.headers.update({
        "Content-Security-Policy": "default-src 'self'; img-src 'self' https: data:; media-src 'self'; "
                                   "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    })
    if request.is_secure:
        r.headers["Strict-Transport-Security"] = "max-age=31536000"
    return r

@app.errorhandler(403)
@app.errorhandler(429)
def err(e):
    return jsonify(error=e.description), e.code

@app.get("/api/health")
def health():
    return jsonify(ok=True)

@app.get("/api/config")
def site_config():
    user_id()  # issues the visitor cookie
    c = config.load()
    return jsonify(c)

@app.post("/api/info")
def info():
    limit("info", 20, 600)
    raw = (request.get_json(silent=True) or {}).get("urls")
    urls = [u.strip() for u in raw if isinstance(u, str)][:MAX_ITEMS] if isinstance(raw, list) else []
    items, errors, expanded = [], [], []
    for u in urls:
        if not valid_url(u):
            errors.append({"url": u[:100], "error": "Only https YouTube links are accepted."})
            continue
        try:
            expanded += playlist_urls(u)[:MAX_ITEMS] if is_playlist(u) else [u]
        except Exception:
            errors.append({"url": u, "error": "Could not read that playlist."})
    for u in list(dict.fromkeys(expanded))[:MAX_ITEMS]:
        try:
            items.append(get_info(u))
        except Exception:
            errors.append({"url": u, "error": "Could not read that video."})
    return jsonify(items=items, errors=errors)

def run_job(job):
    def update(pct, msg):
        job.update(progress=round(pct, 1), message=msg)
    job.update(status="running", message="Starting")
    try:
        path = download(job["url"], job["kind"], job["resolution"], update, dest=job["dest"])
        job.update(status="done", file=path.name, progress=100, message="Done")
    except Exception:
        app.logger.exception("download failed")
        job.update(status="error", message="Download failed. Try another video or a shorter one.")

def my_jobs():
    return [j for j in list(jobs.values()) if j["owner"] == user_id()]

@app.post("/api/download")
def start_download():
    limit("download", 10, 600)
    cleanup()
    items = (request.get_json(silent=True) or {}).get("items")
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) and valid_url(i.get("url")) for i in items):
        return jsonify(error="Nothing valid to download."), 400
    active = sum(j["status"] in ("queued", "running") for j in my_jobs())
    if active + len(items) > MAX_ITEMS:
        return jsonify(error=f"Queue limit is {MAX_ITEMS}."), 400
    dest = user_dir()
    for it in items:
        thumb = str(it.get("thumbnail") or "")
        res = str(it.get("resolution") or "")
        jid = uuid.uuid4().hex
        jobs[jid] = job = {
            "id": jid, "owner": user_id(), "url": it["url"], "title": str(it.get("title") or it["url"])[:200],
            "thumbnail": thumb if thumb.startswith("https://") else None,
            "kind": "video" if it.get("kind") == "video" else "audio",
            "resolution": res if res.rstrip("p").isdigit() else None,
            "status": "queued", "progress": 0, "message": "Waiting in queue", "file": None,
            "dest": dest, "created": time.time(),
        }
        pool.submit(run_job, job)
    return jsonify(ok=True)

@app.get("/api/jobs")
def list_jobs():
    return jsonify([{k: v for k, v in j.items() if k not in ("dest", "owner")} for j in my_jobs()])

@app.post("/api/jobs/clear")
def clear_jobs():
    for j in my_jobs():
        if j["status"] in ("done", "error"):
            jobs.pop(j["id"], None)
    return jsonify(ok=True)

@app.get("/api/files")
def files():
    cleanup()
    found = sorted((p for p in user_dir().iterdir() if p.suffix.lower() in MEDIA_EXT),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    return jsonify([{"name": p.name, "size": p.stat().st_size,
                     "type": "audio" if p.suffix.lower() in (".m4a", ".mp3") else "video"} for p in found])

@app.get("/files/<name>")
def serve_file(name):
    return send_from_directory(user_dir(), name, as_attachment=request.args.get("dl") == "1")

@app.delete("/api/files/<name>")
def delete_file(name):
    path = user_dir() / name
    if path.resolve().parent != user_dir().resolve() or not path.is_file():
        abort(404)
    path.unlink()
    return jsonify(ok=True)

# ---------- admin (hidden path, not in the public bundle or robots.txt) ----------

def need_admin():
    if not ADMIN_ON:
        abort(404)
    if session.get("admin", 0) < time.time():
        abort(404)

if ADMIN_ON:
    @app.get(f"/{ADMIN_PATH}")
    def admin_page():
        return (ADMIN_DIR / "admin.html").read_text(encoding="utf-8").replace("{js}", f"/{ADMIN_PATH}/admin.js")

    @app.get(f"/{ADMIN_PATH}/admin.js")
    def admin_js():
        return send_from_directory(ADMIN_DIR, "admin.js")

    @app.post(f"/{ADMIN_PATH}/login")
    def admin_login():
        limit("login", 5, 900)
        d = request.get_json(silent=True) or {}
        ok_user = hmac.compare_digest(str(d.get("user", "")).encode(), ADMIN_USER.encode())
        ok_pass = hmac.compare_digest(str(d.get("password", "")).encode(), ADMIN_PASSWORD.encode())
        if not (ok_user and ok_pass):
            return jsonify(error="Wrong username or password."), 401
        session.clear()
        session["admin"] = time.time() + 3600
        return jsonify(ok=True)

    @app.get(f"/{ADMIN_PATH}/config")
    def admin_get():
        need_admin()
        return jsonify(config=config.load(), templates=config.TEMPLATES, limits=config.LIMITS)

    @app.post(f"/{ADMIN_PATH}/config")
    def admin_save():
        need_admin()
        return jsonify(config=config.save(request.get_json(silent=True)))

    @app.post(f"/{ADMIN_PATH}/logout")
    def admin_logout():
        session.clear()
        return jsonify(ok=True)

# ---------- pages ----------

@app.get("/robots.txt")
def robots():
    return "User-agent: *\nDisallow: /api/\nDisallow: /files/\n", 200, {"Content-Type": "text/plain"}

@app.get("/privacy")
def privacy():
    c = config.load()
    page = (PKG / "privacy.html").read_text(encoding="utf-8")
    contact = c["contact_email"] or "the links in the site footer"
    return page.replace("{title}", html.escape(c["title"])).replace("{contact}", html.escape(contact))

@app.get("/")
def index():
    f = STATIC_DIR / "index.html"
    if not f.exists():
        return "UI not built. Run: npm run build", 503
    c = config.load()
    t, d, k = (html.escape(c[x]) for x in ("title", "description", "keywords"))
    meta = (f'<title>{t}</title><meta name="description" content="{d}"><meta name="keywords" content="{k}">'
            f'<meta property="og:type" content="website"><meta property="og:title" content="{t}">'
            f'<meta property="og:description" content="{d}"><meta name="twitter:card" content="summary">')
    return f.read_text(encoding="utf-8").replace("<title>app</title>", meta)

@app.get("/<path:path>")
def static_files(path):
    return send_from_directory(STATIC_DIR, path)

def run(host="127.0.0.1", port=5000, open_browser=True):
    if open_browser:
        import webbrowser
        threading.Timer(1, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    app.run(host=host, port=port, threaded=True)
