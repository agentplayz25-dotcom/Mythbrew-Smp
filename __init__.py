import os, secrets
from flask import Flask, session, request, abort, jsonify, render_template
from .db import init_db, close_db, get_db, setting


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=False)
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data = os.environ.get("MYTHBREW_DATA", os.path.join(root, "data"))
    prod = os.environ.get("MYTHBREW_ENV", "development") == "production"
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        DATABASE=os.path.join(data, "mythbrew.db"),
        UPLOAD_DIR=os.path.join(data, "uploads", "icons"),
        MAX_CONTENT_LENGTH=64 * 1024 * 1024,           # addon uploads can be ~30 MB
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=prod,
        # secrets only ever come from the environment, never from the DB or templates
        DISCORD_CLIENT_ID=os.environ.get("DISCORD_CLIENT_ID", ""),
        DISCORD_CLIENT_SECRET=os.environ.get("DISCORD_CLIENT_SECRET", ""),
        DISCORD_BOT_TOKEN=os.environ.get("DISCORD_BOT_TOKEN", ""),
        DISCORD_GUILD_ID=os.environ.get("DISCORD_GUILD_ID", ""),
        DISCORD_REDIRECT_URI=os.environ.get("DISCORD_REDIRECT_URI", ""),
        ADMIN_DISCORD_IDS={x.strip() for x in os.environ.get("ADMIN_DISCORD_IDS", "").split(",") if x.strip()},
        INGEST_TOKEN=os.environ.get("INGEST_TOKEN", ""),
        MC_HOST=os.environ.get("MC_HOST", ""), MC_PORT=int(os.environ.get("MC_PORT", "19132")),
        DEV_LOGIN=os.environ.get("DEV_LOGIN", "") == "1" and not prod,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        if prod:
            raise RuntimeError("SECRET_KEY must be set in production")
        app.config["SECRET_KEY"] = "dev-only-" + secrets.token_hex(8)
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    init_db(app.config["DATABASE"])
    app.teardown_appcontext(close_db)

    from .routes import public, api, auth, admin
    for bp in (public.bp, api.bp, auth.bp, admin.bp):
        app.register_blueprint(bp)

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and not request.path.startswith("/api/v1/ingest"):
            tok = request.headers.get("X-CSRF-Token") or request.form.get("_csrf")
            if not tok or not secrets.compare_digest(tok, session.get("_csrf", "")):
                abort(400, "Bad CSRF token")

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("X-Frame-Options", "DENY")
        r.headers.setdefault("Referrer-Policy", "same-origin")
        r.headers.setdefault("Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https://cdn.discordapp.com; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'")
        return r

    @app.context_processor
    def inject():
        from .routes.auth import current_user
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return dict(user=current_user(), csrf_token=session["_csrf"], site=lambda k, d="": setting(k, d))

    @app.errorhandler(404)
    def nf(e):
        return render_template("error.html", code=404, msg="This page wandered off into the Nether."), 404

    @app.errorhandler(403)
    def fb(e):
        return render_template("error.html", code=403, msg="You do not have permission to enter here."), 403

    @app.errorhandler(400)
    def br(e):
        return render_template("error.html", code=400, msg=getattr(e, "description", "Bad request")), 400

    import click

    @app.cli.command("import-addon")
    @click.argument("addon_key")
    @click.argument("path")
    def import_cmd(addon_key, path):
        """flask import-addon brewin|coffee path/to/file.mcaddon"""
        from .services import import_addon
        print(import_addon(addon_key, open(path, "rb").read(), app.config["UPLOAD_DIR"]))

    @app.cli.command("sync-discord")
    def sync_cmd():
        """Pull announcements from the configured Discord channel (cron-friendly)."""
        from .discord import sync_announcements
        print(sync_announcements())

    return app
