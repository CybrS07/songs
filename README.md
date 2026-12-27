# Songs Downloader

Download YouTube videos or audio, one at a time or in bulk (playlists too), from a React web UI.

## Run

From `d:\songs` (or from `web\`):

```
npm install     # first time only
npm run dev     # Python API (:5000) + live-reload React UI (:5173); browser opens when ready
npm start       # build the UI and run the full app on :5000
```

Without npm: `uv run songs` (serves the last built UI on :5000).

Ctrl+C stops both servers. If you see "port 5000 is already in use", an old copy
is still running: close its terminal or end `songs-api` / `python` in Task Manager.

## Download folder

Set it at the top of the page: type a path, or click **Browse…** to open a folder
picker on your PC. Saved in `~/.songs-downloader.json`; the default is `song/` in this project.
