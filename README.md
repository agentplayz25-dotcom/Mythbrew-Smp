# Mythbrew SMP website

Flask + SQLite site: beverage encyclopedia (read from your real addons), discovery archive, Discord login/bot features,
Bedrock server status, and an admin panel. No build step.

## Quick start (local)
    python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
    export FLASK_APP=app DEV_LOGIN=1          # DEV_LOGIN gives a fake admin login. It is ignored in production.
    flask import-addon brewin Brewin_and_Distillin_Fixed.mcaddon
    flask import-addon coffee Coffee_and_Cafe_Fixed.mcaddon
    flask run                                 # http://localhost:5000  (admin: /auth/dev-login)
    python3 -m unittest tests.test_app        # tests (set ADDON_DIR to the folder holding the .mcaddon files)

## Deploy (VPS, Docker or systemd)
1. Copy `.env.example` to `.env`, fill it in. Never commit it.
2. **Docker:** `docker build -t mythbrew . && docker run -d --env-file .env -v mythbrew-data:/data -p 127.0.0.1:8000:8000 mythbrew`
   **or systemd:** `gunicorn -w 2 -b 127.0.0.1:8000 wsgi:app` with `EnvironmentFile=/path/.env`.
3. Put Caddy or nginx in front for HTTPS (required: cookies are Secure in production). Caddy: `yourdomain.com { reverse_proxy 127.0.0.1:8000 }`
4. Import the addons once: `docker exec <c> flask import-addon brewin /path/file.mcaddon` (or upload in Admin → Overview).
5. Log in with Discord using an ID in `ADMIN_DISCORD_IDS`; the rest is managed in the panel.
Note: the Minecraft status check uses UDP to your server, so the web host must be able to reach it. Static-only hosts (GitHub Pages) cannot run this app.

## Discord setup
Developer Portal → New Application → OAuth2: add redirect `https://YOURDOMAIN/auth/callback`. Copy client ID/secret.
Bot tab → create bot, copy token, invite it to your server (no special permissions beyond View Channel + Read Message History on the announcements channel).
Enable Developer Mode in Discord to copy the server ID, channel ID and your user ID. Set the channel ID in Admin → Site & Discord, then press "Sync from Discord"
or schedule `flask sync-discord` with cron. The bot token only lives in the environment and is only sent to discord.com.

## Updating beverages without rebuilding
Release a new addon version → Admin → Import. New drinks appear, changed ones update, **fields you edited by hand are never overwritten**,
and nothing is deleted automatically. You can also add custom drinks, upload icons, set Draft/Featured, and manage categories.
Secret "master" brews (31 in Brewin') have their recipes hidden publicly until you tick "Reveal recipe publicly".

## Minecraft integration: what is and isn't possible
* **Works now:** server status, MOTD, version and player *count* through the public Bedrock ping. It cannot list player *names*.
* **Hosting provider:** not assumed. If your host offers an API (e.g. a panel API), tell us which and add a provider module in `app/mcstatus.py`.
* **Discoveries:** the addons store progress inside the game world and expose nothing to the web. To sync, a trusted server-side script
  (Bedrock Dedicated Server scripting with `@minecraft/server-net`, which is unavailable on Realms) must `POST /api/v1/ingest/discoveries` with
  `Authorization: Bearer $INGEST_TOKEN`: `{"events":[{"gamertag":"Steve","beverage_id":"alc:beer","discovered_at":"2026-12-01T10:00:00Z"}]}`.
  Until then, admins can record discoveries by hand. The addons are untouched; adding a reporter would be a separate small addon.
* **Account linking:** players request a code in the dashboard; `POST /api/v1/ingest/link-verify {"gamertag","code"}` verifies it.
  Without an in-game reporter, link status stays "pending" for admins to review.

## Security notes
Discord OAuth (state-checked), signed HttpOnly sessions, CSRF tokens on every write, admin-only routes, validated and re-encoded icon uploads,
strict Content-Security-Policy, parameterised SQL, secrets only in env vars, constant-time token checks. Back up `MYTHBREW_DATA` regularly.
Layout: `app/importer.py` (addon parsing), `services.py` (import/merge), `routes/` (public, api, auth, admin), `templates/`, `static/`.
