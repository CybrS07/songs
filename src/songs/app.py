"""Flask API + server for the React UI (built into ./static by `npm run build` in web/)."""

from __future__ import annotations

import socket
import sys
import threading
import time
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from .downloader import download, get_info, is_playlist, playlist_urls
from .settings import browse_folder, get_download_dir, open_folder, set_download_dir

STATIC_DIR = Path(__file__).parent / "static"
MEDIA_EXT = {".mp4", ".m4a", ".webm", ".mp3"}
MAX_PARALLEL = 3

app = Flask(__name__, static_folder=None)
jobs: dict[str, dict] = {}
pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
info_pool = ThreadPoolExecutor(max_workers=6)


@app.get("/api/health")
def api_health():
    return jsonify(ok=True)


# ---------- settings ----------

@app.get("/api/settings")
def api_settings():
    return jsonify(download_dir=str(get_download_dir()))


@app.post("/api/settings")
def api_settings_save():
    path = (request.json or {}).get("download_dir", "")
    if not path.strip():
        return jsonify(error="Enter a folder path."), 400
    try:
        return jsonify(download_dir=str(set_download_dir(path)))
    except Exception as e:
        return jsonify(error=f"Can't use that folder: {e}"), 400


@app.post("/api/settings/browse")
def api_settings_browse():
    try:
        chosen = browse_folder()
    except Exception as e:
        return jsonify(error=f"Folder picker failed: {e}"), 500
    if not chosen:
        return jsonify(download_dir=str(get_download_dir()), cancelled=True)
    return jsonify(download_dir=str(set_download_dir(chosen)))


@app.post("/api/settings/open")
def api_settings_open():
    open_folder()
    return jsonify(ok=True)


# ---------- info ----------

@app.post("/api/info")
def api_info():
    """Accepts {"urls": [...]}. Playlists are expanded into their videos."""
    raw = (request.json or {}).get("urls", [])
    urls = [u.strip() for u in raw if u.strip()]
    if not urls:
        return jsonify(error="Paste at least one YouTube link."), 400

    expanded: list[str] = []
    errors: list[dict] = []
    for u in urls:
        if is_playlist(u):
            try:
                expanded.extend(playlist_urls(u))
            except Exception as e:
                errors.append({"url": u, "error": f"Playlist: {e}"})
        else:
            expanded.append(u)

    def fetch(u):
        try:
            return get_info(u), None
        except Exception as e:
            return None, {"url": u, "error": str(e)}

    items = []
    for info, err in info_pool.map(fetch, dict.fromkeys(expanded)):
        if info:
            items.append(info)
        else:
            errors.append(err)
    return jsonify(items=items, errors=errors)


# ---------- download queue ----------

def _run_job(job: dict):
    def update(pct, msg):
        job["progress"] = round(pct, 1)
        job["message"] = msg

    job.update(status="running", message="Starting")
    try:
        path = download(job["url"], job["kind"], job["resolution"], update, dest=job["dest"])
        job.update(status="done", file=path.name, progress=100, message="Done")
    except Exception as e:
        job.update(status="error", message=str(e))


@app.post("/api/download")
def api_download():
    """Accepts {"items": [{url, title, kind, resolution}, ...]} and queues each one."""
    items = (request.json or {}).get("items", [])
    if not items:
        return jsonify(error="Nothing to download."), 400
    ids = []
    dest = get_download_dir()
    for it in items:
        job_id = uuid.uuid4().hex
        job = jobs[job_id] = {
            "id": job_id,
            "url": it["url"],
            "title": it.get("title") or it["url"],
            "thumbnail": it.get("thumbnail"),
            "kind": it.get("kind", "audio"),
            "resolution": it.get("resolution"),
            "status": "queued",
            "progress": 0,
            "message": "Waiting in queue",
            "file": None,
            "dest": str(dest),
            "created": time.time(),
        }
        pool.submit(_run_job, job)
        ids.append(job_id)
    return jsonify(ids=ids)


@app.get("/api/jobs")
def api_jobs():
    return jsonify(sorted(jobs.values(), key=lambda j: j["created"]))


@app.post("/api/jobs/clear")
def api_jobs_clear():
    for jid in [k for k, j in jobs.items() if j["status"] in ("done", "error")]:
        del jobs[jid]
    return jsonify(ok=True)


# ---------- files ----------

@app.get("/api/files")
def api_files():
    folder = get_download_dir()
    folder.mkdir(parents=True, exist_ok=True)
    files = [p for p in folder.iterdir() if p.suffix.lower() in MEDIA_EXT]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return jsonify([
        {"name": p.name, "size": p.stat().st_size,
         "type": "audio" if p.suffix.lower() in {".m4a", ".mp3"} else "video"}
        for p in files
    ])


@app.get("/files/<path:name>")
def serve_file(name):
    return send_from_directory(get_download_dir(), name, as_attachment=request.args.get("dl") == "1")


@app.delete("/api/files/<path:name>")
def delete_file(name):
    folder = get_download_dir().resolve()
    path = (folder / name).resolve()
    if path.parent != folder or not path.is_file():
        abort(404)
    path.unlink()
    return jsonify(ok=True)


# ---------- React app ----------

@app.get("/")
@app.get("/<path:path>")
def spa(path="index.html"):
    if not (STATIC_DIR / "index.html").exists():
        return ("React UI not built yet. Run:  cd web && npm install && npm run build", 503)
    if (STATIC_DIR / path).is_file():
        return send_from_directory(STATIC_DIR, path)
    return send_from_directory(STATIC_DIR, "index.html")


def _port_busy(host: str, port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex((host, port)) == 0


def run(host: str = "127.0.0.1", port: int = 5000, open_browser: bool = True) -> None:
    if _port_busy(host, port):
        print(f"ERROR: port {port} is already in use - another copy of the downloader is probably "
              f"still running. Close it (or end the python/songs-api process in Task Manager) and retry.",
              file=sys.stderr, flush=True)
        sys.exit(1)
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    print(f"Songs downloader running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    app.run(host=host, port=port, debug=False, threaded=True)
