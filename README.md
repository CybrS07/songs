# Songs Downloader

## Run locally
    cp .env.example .env     # fill it in
    uv sync                  # Python (install uv first)
    npm install
    npm start                # http://127.0.0.1:5000

Admin panel: `http://127.0.0.1:5000/<ADMIN_PATH>`. It is off (404) until ADMIN_PATH (8+), ADMIN_USER and ADMIN_PASSWORD (12+) are set.

## Deploy (Render free plan, from GitHub)
1. Push to GitHub. In Render: New > Blueprint > pick the repo (uses render.yaml).
2. Copy the service ID (starts with `srv-`) and create a Render API key.
3. GitHub > Settings > Secrets and variables > Actions.
   - **Secrets** (hidden): `RENDER_API_KEY`, `SECRET_KEY`, `ADMIN_PATH`, `ADMIN_USER`, `ADMIN_PASSWORD`
   - **Variables** (readable): `RENDER_SERVICE_ID`, `SITE_URL`, optional `MAX_MINUTES`
4. Actions > Deploy > Run workflow. Later pushes deploy by themselves.

The free plan sleeps after 15 idle minutes and wipes its disk. To keep admin changes, copy the JSON shown in the panel into `src/songs/site.json`, run `uv run python scripts/integrity.py update` and commit both.

## Change detection
After an intended change run `uv run python scripts/integrity.py update` and commit `integrity.json`.
The daily action fails if files or the live scripts differ. Turn on email under GitHub Settings > Notifications > Actions.
Also enable branch protection and two-factor authentication: anyone who can push can also update the manifest.

## Limits
- Video is capped at 480p (`MAX_HEIGHT` in downloader.py). This does not make copying permitted.
- YouTube often blocks cloud server IPs, so test downloads on your host early.
- Downloading may break YouTube's terms. Get legal advice before running it publicly.
