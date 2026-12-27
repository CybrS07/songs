# Songs Downloader

## Run locally
    cp .env.example .env     # fill it in
    uv sync                  # Python (install uv first)
    npm install
    npm start                # http://127.0.0.1:5000

Admin panel: `http://127.0.0.1:5000/<ADMIN_PATH>`. It is off (404) until ADMIN_PATH (8+), ADMIN_USER and ADMIN_PASSWORD (12+) are set.

## Deploy (Vercel, from GitHub)
The app is served under `/SongD`. The Deploy action copies your GitHub secrets to Vercel and deploys.

GitHub > Settings > Secrets and variables > Actions:
- **Secrets:** `VERCEL_TOKEN`, `SECRET_KEY`, `ADMIN_PATH`, `ADMIN_USER`, `ADMIN_PASSWORD` (12+), `ADMIN_GH_TOKEN`
- **Variables:** `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`, `SITE_URL` (ends in `/SongD`)

`ADMIN_GH_TOKEN` is a fine-grained GitHub token for this repo only (Contents: read and write). It lets admin changes persist.

## Change detection
After an intended change run `uv run python scripts/integrity.py update` and commit `integrity.json`.
The daily action fails if files or the live scripts differ. Turn on email under GitHub Settings > Notifications > Actions.
Also enable branch protection and two-factor authentication: anyone who can push can also update the manifest.

## Limits
- Video is capped at 480p (`MAX_HEIGHT` in downloader.py). This does not make copying permitted.
- YouTube often blocks cloud server IPs, so test downloads on your host early.
- Downloading may break YouTube's terms. Get legal advice before running it publicly.
