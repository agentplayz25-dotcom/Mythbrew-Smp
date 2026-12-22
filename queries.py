from .db import get_db, bev_dict

SORTS = {"name": "name COLLATE NOCASE ASC", "rarity": "rarity_rank DESC, name COLLATE NOCASE",
         "rarity_asc": "rarity_rank ASC, name COLLATE NOCASE", "newest": "created_at DESC, sort_index DESC",
         "addon": "addon, category, sort_index"}


def public_view(b):
    """What anonymous visitors may see. Secret (master) recipes stay hidden until an admin reveals them."""
    b = dict(b)
    b["hidden"] = bool(b["secret"] and not b["recipe_revealed"])
    if b["hidden"]:
        b["ingredients"], b["preparation"] = [], []
        b["properties"] = {k: v for k, v in b["properties"].items() if k in ("stage", "stages_in_family")}
        b["lore"] = ""
    b["icon_url"] = "/media/icons/" + b["icon"] if b.get("icon") else None
    b["intermediate_icon_url"] = "/media/icons/" + b["intermediate_icon"] if b.get("intermediate_icon") and not b["hidden"] else None
    return b


def search(q="", addon="", category="", rarity="", sort="name", ids=None, page=1, per=24, include_drafts=False):
    where, args = [], []
    if not include_drafts:
        where.append("status='published'")
    if q:
        like = "%" + q.replace("%", "").replace("_", "") + "%"
        where.append("(name LIKE ? OR description LIKE ? OR category LIKE ? OR "
                     "(NOT (secret=1 AND recipe_revealed=0) AND ingredients LIKE ?))")
        args += [like] * 4
    for col, v in (("addon", addon), ("category", category), ("rarity", rarity)):
        if v:
            where.append(col + "=?"); args.append(v)
    if ids is not None:
        if not ids:
            return [], 0
        where.append("id IN (%s)" % ",".join("?" * len(ids))); args += ids
    w = (" WHERE " + " AND ".join(where)) if where else ""
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM beverages" + w, args).fetchone()[0]
    rows = db.execute("SELECT * FROM beverages%s ORDER BY %s LIMIT ? OFFSET ?" % (w, SORTS.get(sort, SORTS["name"])),
                      args + [per, (max(page, 1) - 1) * per]).fetchall()
    return [public_view(bev_dict(r)) for r in rows], total


def get(slug_or_id):
    r = get_db().execute("SELECT * FROM beverages WHERE slug=? OR id=?", (slug_or_id, slug_or_id)).fetchone()
    return bev_dict(r) if r else None


def related(b, n=6):
    """Same family + stage links first, then same addon/rarity, then shared ingredients."""
    db = get_db()
    ing = {i["item"] for i in b["ingredients"]}
    rows = db.execute("SELECT * FROM beverages WHERE status='published' AND id<>?", (b["id"],)).fetchall()
    scored = []
    for r in rows:
        d = bev_dict(r); s = 0
        if d["id"] in (b["ages_from"], b["ages_into"]) or b["id"] in (d["ages_from"], d["ages_into"]): s += 100
        if d["addon"] == b["addon"] and d["category"] == b["category"]: s += 40
        if not (d["secret"] and not d["recipe_revealed"]):
            s += 10 * len(ing & {i["item"] for i in d["ingredients"]})
        if d["rarity"] == b["rarity"] and d["addon"] == b["addon"]: s += 3
        if s: scored.append((s, d["sort_index"], d))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [public_view(x[2]) for x in scored[:n]]


def facets():
    db = get_db()
    cats = db.execute("SELECT addon, category, COUNT(*) n FROM beverages WHERE status='published' GROUP BY addon, category ORDER BY addon, MIN(sort_index)").fetchall()
    rar = db.execute("SELECT rarity, MAX(rarity_rank) rk FROM beverages WHERE status='published' AND rarity<>'' GROUP BY rarity ORDER BY rk").fetchall()
    return {"categories": [dict(c) for c in cats], "rarities": [r["rarity"] for r in rar]}
