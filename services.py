"""Import service: writes importer records to the DB without clobbering admin edits."""
import json, os
from .db import get_db, now, slugify, audit
from . import importer

ADDONS = {
    "brewin": ("Brewin' and Distillin'", "Cauldron-brewed, barrel-aged drinks and spirits.", importer.import_brewin),
    "coffee": ("Revised Coffee and Cafe", "Brewing-Stand coffees with caffeine mechanics.", importer.import_coffee),
}
EDITABLE = ("name", "category", "grp", "rarity", "rarity_rank", "description", "lore", "ingredients",
            "preparation", "effects", "properties", "secret", "recipe_revealed", "status", "featured", "icon")


def _save_icon(upload_dir, bev_id, png, suffix=""):
    if not png:
        return None
    name = bev_id.replace(":", "_") + suffix + ".png"
    os.makedirs(upload_dir, exist_ok=True)
    with open(os.path.join(upload_dir, name), "wb") as f:
        f.write(png)
    return name


def import_addon(addon_key, data: bytes, upload_dir, actor="importer"):
    """Idempotent. New items are inserted; existing items are updated except fields the admin overrode."""
    title, blurb, fn = ADDONS[addon_key]
    records, addon, ver = fn(data)
    ver = ".".join(map(str, ver)) if isinstance(ver, list) else str(ver)
    db = get_db(); t = now()
    stats = {"added": 0, "updated": 0, "unchanged": 0, "removed_upstream": 0}
    seen = set()
    for r in records:
        seen.add(r["id"])
        icon = _save_icon(upload_dir, r["id"], addon.icon(r["id"]))
        wicon = _save_icon(upload_dir, r["wort_id"], addon.icon(r["wort_id"]), "") if r.get("wort_id") else None
        vals = dict(addon=r["addon"], name=r["name"], category=r["category"], grp=r["group"], rarity=r["rarity"],
                    rarity_rank=r["rarity_rank"], description=r["description"], lore=r["lore"],
                    ingredients=json.dumps(r["ingredients"]), preparation=json.dumps(r["preparation"]),
                    effects=json.dumps(r["effects"]), properties=json.dumps(r["properties"]),
                    secret=int(r["secret"]), icon=icon, intermediate_icon=wicon, ages_from=r["ages_from"],
                    ages_into=r["ages_into"], sort_index=r["sort_index"], addon_version=ver)
        row = db.execute("SELECT * FROM beverages WHERE id=?", (r["id"],)).fetchone()
        if row is None:
            slug = slugify(r["name"]) or slugify(r["id"])
            if db.execute("SELECT 1 FROM beverages WHERE slug=?", (slug,)).fetchone():
                slug = slugify(r["id"])
            cols = ",".join(vals) + ",id,slug,created_at,updated_at,source"
            db.execute("INSERT INTO beverages(%s) VALUES(%s)" % (cols, ",".join("?" * (len(vals) + 5))),
                       list(vals.values()) + [r["id"], slug, t, t, "import"])
            stats["added"] += 1
        else:
            locked = set(json.loads(row["overrides"] or "[]"))
            upd = {k: v for k, v in vals.items() if (k if k != "grp" else "grp") not in locked and row[k] != v}
            if upd:
                sets = ",".join("%s=?" % k for k in upd)
                db.execute("UPDATE beverages SET %s, updated_at=? WHERE id=?" % sets, list(upd.values()) + [t, r["id"]])
                stats["updated"] += 1
            else:
                stats["unchanged"] += 1
    gone = db.execute("SELECT id FROM beverages WHERE addon=? AND source='import'", (addon_key,)).fetchall()
    stats["removed_upstream"] = sum(1 for g in gone if g["id"] not in seen)   # reported, never auto-deleted
    for cat in sorted({(r["addon"], r["category"]) for r in records}):
        db.execute("INSERT OR IGNORE INTO categories(addon,name) VALUES(?,?)", cat)
    db.execute("INSERT INTO addons(key,title,blurb,version,imported_at) VALUES(?,?,?,?,?) "
               "ON CONFLICT(key) DO UPDATE SET version=excluded.version, imported_at=excluded.imported_at",
               (addon_key, title, blurb, ver, t))
    audit(actor, "import", "%s v%s %s" % (addon_key, ver, json.dumps(stats)))
    db.commit()
    return stats
