import json, re, sqlite3
from datetime import datetime, timezone
from flask import current_app, g


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path):
    con = sqlite3.connect(path)
    with open(__file__.replace("db.py", "schema.sql")) as f:
        con.executescript(f.read())
    con.commit(); con.close()


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def setting(key, default=""):
    r = get_db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(key, value):
    get_db().execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def audit(actor, action, detail=""):
    get_db().execute("INSERT INTO audit_log(at,actor,action,detail) VALUES(?,?,?,?)", (now(), actor, action, detail))


JSON_FIELDS = ("ingredients", "preparation", "effects", "properties", "overrides")


def bev_dict(row):
    d = dict(row)
    for k in JSON_FIELDS:
        d[k] = json.loads(d[k] or ("{}" if k == "properties" else "[]"))
    return d
