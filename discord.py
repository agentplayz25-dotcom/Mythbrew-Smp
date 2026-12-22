"""Discord REST helpers. The bot token is read from config (environment) and only ever sent to discord.com."""
import re, time
import requests
from flask import current_app
from .db import get_db, now, setting

API = "https://discord.com/api/v10"
_cache = {}


def _bot():
    tok = current_app.config["DISCORD_BOT_TOKEN"]
    return {"Authorization": "Bot " + tok} if tok else None


def oauth_url(state):
    c = current_app.config
    from urllib.parse import urlencode
    return "https://discord.com/oauth2/authorize?" + urlencode({
        "client_id": c["DISCORD_CLIENT_ID"], "redirect_uri": c["DISCORD_REDIRECT_URI"],
        "response_type": "code", "scope": "identify", "state": state, "prompt": "none"})


def exchange_code(code):
    c = current_app.config
    r = requests.post(API + "/oauth2/token", data={
        "client_id": c["DISCORD_CLIENT_ID"], "client_secret": c["DISCORD_CLIENT_SECRET"],
        "grant_type": "authorization_code", "code": code, "redirect_uri": c["DISCORD_REDIRECT_URI"]}, timeout=10)
    r.raise_for_status()
    tok = r.json()["access_token"]
    me = requests.get(API + "/users/@me", headers={"Authorization": "Bearer " + tok}, timeout=10)
    me.raise_for_status()
    return me.json()


def guild_info(ttl=300):
    """Server name / member counts via the bot. Returns None if the bot isn't configured or not in the guild."""
    gid, h = current_app.config["DISCORD_GUILD_ID"], _bot()
    if not (gid and h):
        return None
    hit = _cache.get("guild")
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        r = requests.get("%s/guilds/%s?with_counts=true" % (API, gid), headers=h, timeout=8)
        val = None
        if r.ok:
            j = r.json()
            val = {"name": j["name"], "members": j.get("approximate_member_count"),
                   "online": j.get("approximate_presence_count"), "description": j.get("description") or ""}
    except requests.RequestException:
        val = None
    _cache["guild"] = (time.time(), val)
    return val


def _clean(text):
    return re.sub(r"<@[!&]?\d+>|<#\d+>", "", text).strip()


def sync_announcements(limit=20):
    """Copy recent messages from the configured announcements channel into the site (idempotent)."""
    ch, h = setting("discord_announce_channel"), _bot()
    if not (ch and h):
        return {"ok": False, "reason": "bot token or channel not configured"}
    r = requests.get("%s/channels/%s/messages?limit=%d" % (API, ch, limit), headers=h, timeout=10)
    if not r.ok:
        return {"ok": False, "reason": "discord returned %d" % r.status_code}
    db, added = get_db(), 0
    for m in r.json():
        body = _clean(m.get("content", ""))
        if not body:
            continue
        title = body.split("\n")[0].lstrip("#*_ ").strip()[:90] or "Announcement"
        cur = db.execute("INSERT OR IGNORE INTO announcements(title,body,source,external_id,author,published_at) VALUES(?,?,?,?,?,?)",
                         (title, body, "discord", m["id"], m.get("author", {}).get("username", ""), m["timestamp"][:19] + "Z"))
        added += cur.rowcount
    db.commit()
    return {"ok": True, "added": added}
