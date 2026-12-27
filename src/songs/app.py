"""Flask API + server for the React UI."""
import hmac, html, os, secrets, shutil, tempfile, threading, time, uuid
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import quote, urlsplit

from flask import Blueprint, Flask, abort, jsonify, redirect, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import config
from .downloader import download, get_info, is_playlist, playlist_urls

PKG = Path(__file__).parent
STATIC_DIR, ADMIN_DIR = PKG / "static", PKG / "admin"
BASE = "/" + os.environ.get("BASE_PATH", "SongD").strip("/")
ON_VERCEL = bool(os.environ.get("VERCEL"))
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
MAX_ITEMS = 20

ADMIN_PATH = os.environ.get("ADMIN_PATH", "").strip("/")
ADMIN_USER = os.environ.get("ADMIN_USER", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
# A weak or missing setup turns the panel off (404) instead of leaving it guessable.
ADMIN_ON = len(ADMIN_PATH) >= 8 and bool(ADMIN_USER) and len(ADMIN_PASSWORD) >= 12

app = Flask(__name__, static_folder=None)
site = Blueprint("site", __name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_NAME="sid", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=ON_VERCEL or os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=86400, MAX_CONTENT_LENGTH=64 * 1024,
)
if ON_VERCEL or os.environ.get("TRUST_PROXY") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# shortcut: rate limits are per server instance; use a shared store if abuse shows up.
hits: dict[tuple, deque] = defaultdict(deque)

def limit(name, count, window):
    q, now = hits[(name, request.remote_addr)], time.time()
    while q and q[0] < now - window:
        q.popleft()
    if len(q) >= count:
        abort(429, "Too many requests. Try again in a few minutes.")
    q.append(now)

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
        "Content-Security-Policy": "default-src 'self'; img-src 'self' https: data:; media-src 'self' blob:; "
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

@site.get("/api/health")
def health():
    return jsonify(ok=True)

@site.get("/api/config")
def site_config():
    if "uid" not in session:  # the visitor cookie
        session["uid"] = uuid.uuid4().hex
        session.permanent = True
    return jsonify(config.load())

@site.post("/api/info")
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
            app.logger.exception("could not read video")
            errors.append({"url": u, "error": "Could not read that video."})
    return jsonify(items=items, errors=errors)

@site.post("/api/get")
def get_file():
    """Download in this request and stream the file back; nothing is kept on the server."""
    limit("download", 20, 600)
    d = request.get_json(silent=True) or {}
    if not valid_url(d.get("url")):
        return jsonify(error="Only https YouTube links are accepted."), 400
    res = str(d.get("resolution") or "")
    tmp = Path(tempfile.mkdtemp())
    try:
        path = download(d["url"], "video" if d.get("kind") == "video" else "audio",
                        res if res.rstrip("p").isdigit() else None, lambda *_: None, dest=tmp)
    except Exception:
        app.logger.exception("download failed")
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error="Download failed. Try another video or a shorter one."), 502

    def stream():  # streamed responses are not held to Vercel's 4.5 MB limit
        try:
            with path.open("rb") as f:
                while chunk := f.read(256 * 1024):
                    yield chunk
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    return app.response_class(stream(), mimetype="video/mp4" if path.suffix == ".mp4" else "audio/mp4",
                              headers={"X-File-Name": quote(path.name), "Cache-Control": "no-store"})

# ---------- admin (hidden path, not in the public bundle or robots.txt) ----------

def need_admin():
    if not ADMIN_ON:
        abort(404)
    if session.get("admin", 0) < time.time():
        abort(404)

if ADMIN_ON:
    @site.get(f"/{ADMIN_PATH}")
    def admin_page():
        return (ADMIN_DIR / "admin.html").read_text(encoding="utf-8").replace("{js}", f"{BASE}/{ADMIN_PATH}/admin.js").replace("/legal.css", f"{BASE}/legal.css")

    @site.get(f"/{ADMIN_PATH}/admin.js")
    def admin_js():
        return send_from_directory(ADMIN_DIR, "admin.js")

    @site.post(f"/{ADMIN_PATH}/login")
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

    @site.get(f"/{ADMIN_PATH}/config")
    def admin_get():
        need_admin()
        return jsonify(config=config.load(fresh=True), templates=config.TEMPLATES, limits=config.LIMITS, choices=config.CHOICES)

    @site.post(f"/{ADMIN_PATH}/config")
    def admin_save():
        need_admin()
        try:
            return jsonify(config=config.save(request.get_json(silent=True)))
        except OSError:
            app.logger.exception("saving settings failed")
            return jsonify(error="Could not save. Check ADMIN_GH_TOKEN."), 502

    @site.post(f"/{ADMIN_PATH}/logout")
    def admin_logout():
        session.clear()
        return jsonify(ok=True)

# ---------- pages ----------

@app.get("/robots.txt")
def robots():
    return f"User-agent: *\nDisallow: {BASE}/api/\n", 200, {"Content-Type": "text/plain"}

@site.get("/privacy")
def privacy():
    c = config.load()
    page = (PKG / "privacy.html").read_text(encoding="utf-8")
    contact = c["contact_email"] or "the links in the site footer"
    return page.replace("{base}", BASE).replace("{title}", html.escape(c["title"])).replace("{contact}", html.escape(contact))

@app.get("/")
def root():
    return redirect(BASE + "/")

@site.get("/")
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

@site.get("/<path:path>")
def static_files(path):
    return send_from_directory(STATIC_DIR, path)

app.register_blueprint(site, url_prefix=BASE)

def run(host="127.0.0.1", port=5000, open_browser=True):
    if open_browser:
        import webbrowser
        threading.Timer(1, lambda: webbrowser.open(f"http://{host}:{port}{BASE}/")).start()
    app.run(host=host, port=port, threaded=True)
