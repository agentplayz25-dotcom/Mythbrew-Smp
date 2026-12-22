"""Addon importer: reads .mcaddon/.mcpack/.zip files (read-only) and returns normalised beverage records.

Sources of truth (nothing is invented):
  Brewin' and Distillin'  -> BP/scripts/data.js (classic families) + BP/scripts/recipes.js (cauldron recipes)
                             + BP/scripts/brewlogic.js (timings) + RP textures / item_texture.json
  Coffee and Cafe         -> CoffeeCafe_BP/scripts/data.js (COFFEES, FAMILIES, RARITIES) + RP textures
"""
import io, json, re, zipfile

_dec = json.JSONDecoder()


def _const(src, name):
    """Parse `export const NAME = <json>` from a generated JS data file."""
    m = re.search(r"export const %s\s*=\s*" % re.escape(name), src)
    if not m:
        raise KeyError(name)
    val, _ = _dec.raw_decode(src[m.end():])
    return val


def _pushes(src, name):
    """Parse every `NAME.push(...[ <json array> ])` block."""
    out = []
    for m in re.finditer(r"%s\.push\(\s*\.\.\.\s*" % re.escape(name), src):
        val, _ = _dec.raw_decode(src[m.end():])
        out.extend(val)
    return out


def _num(src, name):
    m = re.search(r"export const %s\s*=\s*(\[[^\]]*\]|[\d.]+)" % name, src)
    return json.loads(m.group(1)) if m else None


def pretty(item_id):
    return item_id.split(":")[-1].replace("_", " ").title()


def _find_pack(z, folder_suffix):
    """Return the folder prefix inside the zip whose manifest lives at <prefix>/manifest.json and ends with suffix."""
    for n in z.namelist():
        if n.endswith("manifest.json") and n.count("/") == 1:
            pre = n.split("/")[0]
            if pre.endswith(folder_suffix):
                return pre + "/"
    raise FileNotFoundError("pack %s not found" % folder_suffix)


class Addon:
    def __init__(self, data: bytes):
        self.z = zipfile.ZipFile(io.BytesIO(data))
        self.bp = _find_pack(self.z, "BP")
        self.rp = _find_pack(self.z, "RP")
        self.tex_map = {}
        try:
            j = json.loads(self.z.read(self.rp + "textures/item_texture.json"))
            self.tex_map = {k: v["textures"] if isinstance(v["textures"], str) else v["textures"][0]
                            for k, v in j["texture_data"].items()}
        except KeyError:
            pass
        self.lang = {}
        try:
            for line in self.z.read(self.rp + "texts/en_US.lang").decode("utf8").splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    self.lang[k.strip()] = re.sub(r"§.", "", v).strip()
        except KeyError:
            pass

    def text(self, path):
        return self.z.read(self.bp + path).decode("utf8")

    def manifest(self):
        return json.loads(self.z.read(self.bp + "manifest.json"))

    def icon(self, item_id):
        """PNG bytes for an item id like alc:beer, or None."""
        key = item_id.replace(":", "_")
        base = self.tex_map.get(key)
        if not base:
            return None
        try:
            return self.z.read(self.rp + base + ".png")
        except KeyError:
            return None


def _rarity_name(rarities, i):
    return rarities[i]["name"]


# ------------------------------------------------------------------ Brewin' and Distillin'
def import_brewin(data: bytes):
    a = Addon(data)
    d, r, b = a.text("scripts/data.js"), a.text("scripts/recipes.js"), a.text("scripts/brewlogic.js")
    families = _const(d, "FAMILIES")
    rarities = _const(r, "RARITIES")
    recipes = _const(r, "RECIPES") + _pushes(r, "RECIPES")
    existing_rar = _const(r, "EXISTING_RARITY")
    fam_names = _const(r, "FAM_NAMES")
    groups = _const(r, "FAM_GROUPS")
    fam_group = {f: g["name"] for g in groups for f in g["families"]}
    star1 = _num(b, "STAR1"); star2 = _num(b, "STAR2")
    turn = _num(b, "TURN_MIN"); spoil2 = _num(b, "SPOIL_MIN"); spoil1 = _num(b, "SINGLE_SPOIL_MIN")
    bottles = _num(b, "BOTTLES_PER_POT"); cook_default = _num(b, "COOK_SECONDS")

    def fx(e, secondary=False):
        return {"effect": e[0], "label": pretty(e[0]), "seconds_per_star": e[1],
                "slot": "secondary" if secondary else "primary"}

    def prep(cook, wort, young, aged, spoil, ings):
        steps = ["Fill a cauldron with water and place a campfire or other fire source beneath it.",
                 "Add the ingredients (%d items total) to the cauldron: %s." % (
                     sum(i["count"] for i in ings), ", ".join("%d× %s" % (i["count"], pretty(i["item"])) for i in ings)),
                 "Let it cook for about %ds to produce %d bottles of %s." % (cook, bottles, wort),
                 "Sneak and use the %s on a barrel to start fermenting (up to 6 bottles per barrel)." % wort,
                 "Right-click the barrel with a glass bottle to collect it. Ageing time sets quality: %s minutes for 1–5 stars." %
                 "/".join(str(x) for x in star1)]
        if aged:
            steps.append("Left in the barrel past %d minutes it turns into %s (aged quality: %s minutes after the turn for 1–5 stars)." %
                         (turn, aged, "/".join(str(x) for x in star2)))
            steps.append("Brews spoil after %d minutes." % spoil)
        else:
            steps.append("Single-stage drinks spoil after %d minutes." % spoil)
        return steps

    out = []

    def add(rec):
        out.append(rec)

    for i, f in enumerate(families):
        ing = [{"item": f["ingredients"][0], "count": 3}]
        for si, s in enumerate(f["stages"]):
            rar = existing_rar.get(s["id"], 0)
            rec = dict(
                id=s["id"], addon="brewin", name=s["name"], category=fam_names.get(f["key"], pretty(f["key"])),
                group=fam_group.get(f["key"], ""), rarity=_rarity_name(rarities, rar), rarity_rank=rar,
                description=s["desc"], lore="", ingredients=ing,
                preparation=prep(cook_default, f["wort"]["name"], s["name"], f["stages"][1]["name"] if len(f["stages"]) > 1 and si == 0 else None, spoil2, ing),
                effects=[fx(s["fx"])] + ([fx(s["fx2"], True)] if s.get("fx2") else []),
                properties={"alcohol_points": s["points"], "stage": si + 1, "stages_in_family": len(f["stages"]),
                            "intermediate": f["wort"]["name"], "cook_seconds": cook_default,
                            "spoil_minutes": spoil2, "alcohol_free": s["points"] == 0},
                secret=False, ages_from=f["stages"][0]["id"] if si == 1 else None,
                ages_into=f["stages"][1]["id"] if si == 0 and len(f["stages"]) > 1 else None,
                sort_index=i * 2 + si, wort_id=f["wort"]["id"])
            add(rec)
    base_len = len(out)
    for r_ in recipes:
        ing = [{"item": r_["a"], "count": 2}, {"item": r_["b"], "count": 1}]
        if r_["a"] == r_["b"]:
            ing = [{"item": r_["a"], "count": 3}]
        cook = rarities[r_["rarity"]].get("cook", cook_default)  # from the addon's own RARITIES table
        s2 = r_.get("stage2")
        base = dict(addon="brewin", category=fam_names.get(r_["fam"], pretty(r_["fam"])), group=fam_group.get(r_["fam"], ""),
                    lore=r_.get("lore", ""), ingredients=ing, secret=bool(r_.get("master")), wort_id=r_["wortId"])
        stages = [(r_["id"], r_["name"], r_["fx"], r_.get("fx2"), r_["points"], r_["desc"], r_["rarity"])]
        if s2:
            stages.append((s2["id"], s2["name"], s2["fx"], s2.get("fx2"), s2["points"], s2["desc"], r_.get("rarity2", r_["rarity"])))
        for si, (iid, nm, f1, f2, pts, desc, rr) in enumerate(stages):
            rec = dict(base, id=iid, name=nm, rarity=_rarity_name(rarities, rr), rarity_rank=rr, description=desc,
                       effects=[fx(f1)] + ([fx(f2, True)] if f2 else []),
                       preparation=prep(cook, r_["wortName"], nm, stages[1][1] if s2 and si == 0 else None,
                                        spoil2 if s2 else spoil1, ing),
                       properties={"alcohol_points": pts, "stage": si + 1, "stages_in_family": len(stages),
                                   "intermediate": r_["wortName"], "cook_seconds": cook,
                                   "unlock_after_batches": 0 if r_.get("master") else rarities[r_["rarity"]]["batches"],
                                   "spoil_minutes": spoil2 if s2 else spoil1, "alcohol_free": pts == 0,
                                   "recipe_number": r_["num"]},
                       ages_from=stages[0][0] if si == 1 else None, ages_into=stages[1][0] if s2 and si == 0 else None,
                       sort_index=1000 + r_["index"] * 2 + si)
            add(dict(rec))
    ver = a.manifest()["header"].get("version")
    return out, a, ver


# ------------------------------------------------------------------ Coffee & Cafe
def import_coffee(data: bytes):
    a = Addon(data)
    d = a.text("scripts/data.js")
    rarities, unlock, fams, coffees = (_const(d, n) for n in ("RARITIES", "UNLOCK_AT", "FAMILIES", "COFFEES"))
    main = a.text("scripts/main.js")
    ym = re.search(r"const YIELD\s*=\s*(\d+)", main)
    yield_n = int(ym.group(1)) if ym else 2
    out = []
    for c in coffees:
        f = fams[c["fam"]]
        ings = [{"item": it, "count": n} for it, n in c["ing"]]
        steps = ["Use a Brewing Stand (without sneaking) to open the Barista's Brewing Guide in brewing mode.",
                 "Pick %s and tap Start Brewing. Ingredients (%s) and %d Glass Bottles are taken." % (
                     c["name"], ", ".join("%d× %s" % (i["count"], pretty(i["item"])) for i in ings), yield_n),
                 "Stay near the stand for %d seconds (Turbo Roast speeds a brew up)." % c["brewSec"],
                 "%d bottles are delivered to your inventory. Drink one for caffeine and effects." % yield_n]
        out.append(dict(
            id=c["id"], addon="coffee", name=c["name"], category=f["name"], group="Fantasy Coffees" if f["group"] else "Normal Coffees",
            rarity=rarities[c["r"]]["name"], rarity_rank=c["r"],
            description=f["blurb"] + ((" Flavor: %s." % c["flavor"]) if c.get("flavor") else ""), lore="",
            ingredients=ings, preparation=steps,
            effects=[{"effect": e[0], "label": pretty(e[0]), "amplifier": e[1], "seconds": c["fxSec"]} for e in c["fx"]],
            properties={"caffeine": c["caf"], "brew_seconds": c["brewSec"], "flavor": c.get("flavor", ""),
                        "substitution_notes": c.get("subs", []), "yield_bottles": yield_n,
                        "unlock_after_brews": unlock[c["r"]]},
            secret=False, ages_from=None, ages_into=None, sort_index=c["i"], wort_id=None))
    ver = a.manifest()["header"].get("version")
    return out, a, ver
