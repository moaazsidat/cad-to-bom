"""A BOM project: bom.toml (what the design needs), the mesh files it points at (what gets printed), and
bom-state.json next to it (what you have, notes, the listings you picked)."""
import datetime
import glob
import json
import math
import os
import pathlib
import re
import threading
import tomllib

from . import fx as fxmod
from . import markets as mk
from . import mesh

STATUSES = ("todo", "ordered", "have")
VERDICTS = ("unverified", "approved", "rejected")
DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "PA": 1.14, "PC": 1.20, "PLA-CF": 1.29,
           "PETG-CF": 1.30, "PA-CF": 1.17}


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:80] or "item"


def qty_num(q):
    """The number to buy from a quantity cell: 4 -> 4, "2 + 1" -> 3, "~60" -> 60, "1 m" -> 1, "-" -> None."""
    if isinstance(q, (int, float)):
        return float(q)
    nums = re.findall(r"\d+(?:\.\d+)?", str(q))
    if not nums:
        return None
    if re.fullmatch(r"\s*\d+(?:\.\d+)?(\s*\+\s*\d+(?:\.\d+)?)+\s*", str(q)):
        return float(sum(map(float, nums)))
    return float(nums[0])


def spec_diff(want, got):
    """[{"key", "want", "got"}] for each of the part's specs the listing doesn't match (got None: not stated).
    Numbers compare within 0.5 %; text compares case- and space-insensitively."""
    out = []
    for k, w in (want or {}).items():
        g = (got or {}).get(k)
        if g is None:
            out.append({"key": k, "want": w, "got": None})
            continue
        try:
            same = abs(float(w) - float(g)) <= 0.005 * max(abs(float(w)), 1e-9)
        except (TypeError, ValueError):
            same = re.sub(r"\s+", "", str(w).lower()) == re.sub(r"\s+", "", str(g).lower())
        if not same:
            out.append({"key": k, "want": w, "got": g})
    return out


COUNT_WORDS = {"", "x", "pc", "pcs", "piece", "pieces", "ea", "each", "set", "sets", "pair", "pairs"}


def qty_unit(q):
    """The unit after a quantity's number ("1 m" -> "m", "~375 g" -> "g", "4" -> ""), lower case."""
    m = re.match(r"\s*[~≈]?\s*\d+(?:\.\d+)?(?:\s*\+\s*\d+(?:\.\d+)?)*\s*([^\d\s(,;]*)", str(q))
    return m.group(1).lower().strip(".") if m else ""


ORDERS = ("kit", "each")   # a kit's parts bought as the one kit, or each on its own
TOP_KEYS = {"title", "currency", "markets", "sections", "parts", "kits", "printed", "printing", "fx", "guide", "tools"}
KEYS = {
    "sections": {"id", "title"},
    "parts": {"section", "name", "qty", "buy", "notes", "search", "id", "specs", "links", "kit"},
    "kits": {"id", "name", "notes", "search", "specs", "links", "order", "buy"},
    "parts.links": {"id", "market", "url", "price", "currency", "pack", "title", "note", "from", "role", "specs",
                    "checked", "verdict", "reason"},
    "printed": {"paths", "qty", "material", "section", "notes"},
    "printing": {"material", "density", "fill", "price_per_kg", "currency"},
    "fx": {"rates"},
    "tools": {"name", "qty", "notes", "id"},
}
TYPOS = {"part": "parts", "section": "sections", "market": "markets", "print": "printed", "prints": "printed",
         "rates": "fx", "name": "title", "tool": "tools", "link": "links", "quantity": "qty", "note": "notes", "spec": "specs",
         "path": "paths", "notes": "note", "cost": "price", "per_kg": "price_per_kg"}


def _check_keys(c, where):
    """Raise ValueError naming every key bom.toml doesn't use, with a likely fix."""
    bad = []

    def look(d, allowed, at):
        if not isinstance(d, dict):
            bad.append(f"{at} should be a table")
            return
        for k in sorted(set(d) - allowed):
            hint = TYPOS.get(k)
            bad.append(f"{at}: {k!r}" + (f" (did you mean {hint!r}?)" if hint in allowed else "")
                       + f"; allowed: {', '.join(sorted(allowed))}")

    look(c, TOP_KEYS, "top level")
    for i, s in enumerate(c.get("sections", [])):
        look(s, KEYS["sections"], f"sections[{i}]")
    for i, p in enumerate(c.get("parts", [])):
        at = f"parts[{i}]" + (f" ({p.get('name')})" if isinstance(p, dict) and p.get("name") else "")
        look(p, KEYS["parts"], at)
        if isinstance(p, dict):
            if "name" not in p:
                bad.append(f"{at}: needs a name")
            for j, l in enumerate(p.get("links", [])):
                look(l, KEYS["parts.links"], f"{at} links[{j}]")
    kit_ids = set()
    for i, k in enumerate(c.get("kits", [])):
        look(k, KEYS["kits"], f"kits[{i}]")
        if isinstance(k, dict):
            if not k.get("id") or not k.get("name"):
                bad.append(f"kits[{i}]: needs an id and a name")
            if k.get("order", "kit") not in ORDERS:
                bad.append(f"kits[{i}]: order should be one of {', '.join(ORDERS)}")
            for j, l in enumerate(k.get("links", [])):
                look(l, KEYS["parts.links"], f"kits[{i}] links[{j}]")
            kit_ids.add(k.get("id"))
    for i, p in enumerate(c.get("parts", [])):
        if isinstance(p, dict) and p.get("kit") is not None and p["kit"] not in kit_ids:
            bad.append(f"parts[{i}] ({p.get('name')}): kit {p['kit']!r} isn't in [[kits]]")
    for i, g in enumerate(c.get("printed", [])):
        look(g, KEYS["printed"], f"printed[{i}]")
    for i, t in enumerate(c.get("tools", [])):
        look(t, KEYS["tools"], f"tools[{i}]")
        if isinstance(t, dict) and "name" not in t:
            bad.append(f"tools[{i}]: needs a name")
    if "guide" in c and not isinstance(c["guide"], str):
        bad.append("guide: should be the folder holding guide.json, as a string")
    for k in ("printing", "fx"):
        if k in c:
            look(c[k], KEYS[k], k)
    if bad:
        raise ValueError(f"{where}: " + ("a problem" if len(bad) == 1 else f"{len(bad)} problems") + "\n  " + "\n  ".join(bad))


class Project:
    def __init__(self, config, offline=False):
        self.config = pathlib.Path(config).resolve()
        self.root = self.config.parent
        self.state_file = self.root / "bom-state.json"
        self.cache_dir = self.root / ".cad-to-bom"
        self.offline = offline
        self.lock = threading.Lock()
        self._mesh_cache = None
        self._fx = None

    # ---- config
    def cfg(self):
        with open(self.config, "rb") as f:
            c = tomllib.load(f)
        _check_keys(c, self.config)
        c.setdefault("title", self.root.name)
        c.setdefault("currency", "USD")
        c["markets"] = [mk.resolve(m) for m in c.get("markets", ["amazon.com", "aliexpress"])]
        return c

    # ---- items
    def items(self, c=None):
        c = c or self.cfg()
        out, seen = [], {}
        sections = list(c.get("sections", []))
        known = {s["id"] for s in sections}

        def add(sec, d):
            if sec not in known:
                sections.append({"id": sec, "title": sec.replace("-", " ").replace("_", " ").title()})
                known.add(sec)
            base = d.get("id") or f"{sec}-{d['kind']}-{slug(d['name'])}"
            seen[base] = seen.get(base, 0) + 1
            d["id"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
            d["section"] = sec
            out.append(d)

        for p in c.get("parts", []):
            add(p.get("section", "parts"), {
                "kind": "bought", "qty": p.get("qty", 1), "buy": p.get("buy"), "name": p["name"], "notes": p.get("notes", ""),
                "search": p.get("search", p["name"]), "id": p.get("id"), "kit_id": p.get("kit"),
                "specs": p.get("specs", {}),
                "seed": {l.get("id", f"cfg{i}"): {**l, "role": l.get("role", "original")} for i, l in enumerate(p.get("links", []))}})

        pr = c.get("printing", {})
        for g in c.get("printed", []):
            files = []
            for pat in g.get("paths", []):
                files += sorted(glob.glob(str(self.root / pat), recursive=True))
            qmap = g.get("qty", {})
            mat = g.get("material", pr.get("material", "PLA"))
            for f in dict.fromkeys(files):
                fp = pathlib.Path(f)
                if fp.suffix.lower() not in mesh.MESH_SUFFIXES:
                    continue
                stem = fp.stem
                m = re.search(r"[_-]x(\d+)$", stem)
                q = qmap.get(stem, int(m.group(1)) if m else 1)
                name = re.sub(r"[_-]x\d+$", "", stem).replace("_", " ")
                add(g.get("section", "printed"), {
                    "kind": "printed", "qty": q, "name": name, "notes": g.get("notes", ""), "material": mat,
                    "file": fp.relative_to(self.root).as_posix() if fp.is_relative_to(self.root) else str(fp),
                    "id": None, "_path": str(fp)})
        for d in out:
            if d["kind"] == "printed":
                d.update(self.mesh_stats(d.pop("_path")))
        return sections, out

    def kits(self, c=None):
        """[[kits]]: one purchase that supplies several parts. Bought like a part with qty 1."""
        c = c or self.cfg()
        return [{"kind": "kit", "id": k["id"], "name": k["name"], "qty": 1, "buy": k.get("buy"), "notes": k.get("notes", ""),
                 "search": k.get("search", k["name"]), "specs": k.get("specs", {}), "order": k.get("order", "kit"),
                 "seed": {l.get("id", f"cfg{i}"): {**l, "role": l.get("role", "original")} for i, l in enumerate(k.get("links", []))}}
                for k in c.get("kits", [])]

    def kit_target(self, iid, c=None):
        """(kit id, order) when iid is a kit or a part of one; (None, None) otherwise."""
        c = c or self.cfg()
        st = self.state()
        kits = {k["id"]: k for k in c.get("kits", [])}
        kid = iid if iid in kits else next((d["kit_id"] for d in self.items(c)[1] if d["id"] == iid and d.get("kit_id")), None)
        if kid is None:
            return None, None
        return kid, (st.get(kid, {}).get("order") or kits[kid].get("order", "kit"))

    def mesh_stats(self, path):
        if self._mesh_cache is None:
            try:
                self._mesh_cache = json.loads((self.cache_dir / "mesh.json").read_text())
            except (OSError, ValueError):
                self._mesh_cache = {}
        st = os.stat(path)
        key = f"{path}|{st.st_mtime_ns}|{st.st_size}"
        if key not in self._mesh_cache:
            self._mesh_cache = {k: v for k, v in self._mesh_cache.items() if not k.startswith(path + "|")}
            self._mesh_cache[key] = mesh.stats(path)
            self.cache_dir.mkdir(exist_ok=True)
            (self.cache_dir / "mesh.json").write_text(json.dumps(self._mesh_cache))
        return self._mesh_cache[key]

    def mesh_path(self, item_id):
        for d in self.items()[1]:
            if d["id"] == item_id and d["kind"] == "printed":
                p = pathlib.Path(d["file"])
                return p if p.is_absolute() else self.root / p
        return None

    # ---- state
    def state(self):
        try:
            return json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}

    def update(self, iid, patch):
        """Merge one item's changes:
        status ("todo" | "ordered" | "have"), note, pick (listing id used for cost),
        listing {id?, market, url, price, currency, pack, title, note, from, role ("original" | "alt"), specs {}}
            adds a listing (or replaces the one with that id),
        verdict {"id": listing id, "verdict": "unverified" | "approved" | "rejected", "reason": ...},
        remove (listing id),
        order ("kit" | "each", for a kit or any of its parts).
        A part bought as a kit: status, listings, verdicts and pick go to the kit; the note stays on the part."""
        c = self.cfg()
        kid, order = self.kit_target(iid, c)
        patch = dict(patch)
        if kid and kid != iid:
            if "order" in patch:
                self.update(kid, {"order": patch.pop("order")})
                order = self.kit_target(kid, c)[1]
            if order == "kit":
                buying = {k: patch.pop(k) for k in ("status", "pick", "listing", "verdict", "remove") if k in patch}
                out = self.update(kid, buying) if buying else {}
                if not patch:
                    return out
        if "order" in patch:
            if kid != iid:
                raise ValueError(f"{iid} isn't a kit or part of one")
            if patch["order"] not in ORDERS:
                raise ValueError(f"order must be one of {ORDERS}")
            if patch["order"] == "each":
                # the parts take the kit's status with them, so nothing bought looks unbought
                st0 = self.state()
                ks = st0.get(kid, {}).get("status")
                for d in self.items(c)[1]:
                    if d.get("kit_id") == kid and ks and not st0.get(d["id"], {}).get("status"):
                        self._write(d["id"], {"status": ks})
        return self._write(iid, patch)

    def _write(self, iid, patch):
        with self.lock:
            st = self.state()
            cur = st.get(iid, {})
            L = cur.setdefault("listings", {})
            if "order" in patch:
                cur["order"] = patch["order"]
            if "status" in patch:
                if patch["status"] not in STATUSES:
                    raise ValueError(f"status must be one of {STATUSES}")
                cur["status"] = patch["status"]
            if "note" in patch:
                cur["note"] = str(patch["note"])[:4000]
            if "pick" in patch:
                cur["pick"] = patch["pick"] or None
            if patch.get("listing"):
                l = dict(patch["listing"])
                lid = str(l.get("id") or "")
                if not lid:
                    n = 1
                    while f"l{n}" in L:
                        n += 1
                    lid = f"l{n}"
                old = L.get(lid) or {}
                clean = {k: l[k] for k in ("market", "url", "price", "currency", "pack", "title", "note", "from", "role", "specs")
                         if l.get(k) not in (None, "")}
                if not clean.get("market"):
                    raise ValueError("a listing needs a market")
                if clean.get("url") and not re.match(r"https?://", clean["url"]):
                    raise ValueError("listing url must start with http:// or https://")
                if "price" in clean:
                    clean["price"] = float(clean["price"])
                if "pack" in clean:
                    clean["pack"] = max(1, int(clean["pack"]))
                clean["role"] = clean.get("role", old.get("role", "original"))
                if clean["role"] not in ("original", "alt"):
                    raise ValueError("role must be original or alt")
                if not isinstance(clean.get("specs", {}), dict):
                    raise ValueError("specs must be an object")
                clean["checked"] = datetime.date.today().isoformat()
                # a changed listing has to be reviewed again
                same = all(old.get(k) == clean.get(k) for k in ("url", "specs", "market"))
                clean["verdict"] = old.get("verdict", "unverified") if same else "unverified"
                if same and old.get("reason"):
                    clean["reason"] = old["reason"]
                L[lid] = clean
            if patch.get("verdict"):
                v = patch["verdict"]
                if v.get("verdict") not in VERDICTS:
                    raise ValueError(f"verdict must be one of {VERDICTS}")
                lid = str(v["id"])
                base = L.get(lid) or self._seed(iid).get(lid)
                if not base:
                    raise ValueError(f"no listing {lid}")
                L[lid] = {**base, "verdict": v["verdict"], "reason": str(v.get("reason", ""))[:500],
                          "verified": datetime.date.today().isoformat()}
            if patch.get("remove"):
                L[str(patch["remove"])] = None
            cur["t"] = datetime.datetime.now().isoformat(timespec="seconds")
            st[iid] = cur
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(st, indent=1, sort_keys=True, ensure_ascii=False))
            os.replace(tmp, self.state_file)
            return cur

    def _seed(self, iid):
        return next((d.get("seed", {}) for d in self.items()[1] + self.kits() if d["id"] == iid), {})

    # ---- money
    def fx(self, c):
        if self._fx is None or self._fx[0] < datetime.datetime.now().timestamp() - 3600:
            self.cache_dir.mkdir(exist_ok=True)
            self._fx = (datetime.datetime.now().timestamp(),
                        fxmod.rates(self.cache_dir / "fx.json", c.get("fx", {}).get("rates"), self.offline))
        return self._fx[1]

    def _buying(self, d, s, q, c, cur, fx, mkts):
        """A bought part's (or kit's) listings, search links, review flags, pick and cost, from its state s."""
        seed = d.pop("seed", {})
        listings = {**seed, **s.get("listings", {})}
        listings = {k: dict(v) for k, v in listings.items() if v}
        for lid, l in listings.items():
            l["id"] = lid
            l.setdefault("role", "original")
            l.setdefault("verdict", "unverified")
            l.setdefault("currency", mkts.get(l["market"], {"currency": c["currency"]})["currency"])
            pack = l.get("pack", 1) or 1
            l["unit"] = fxmod.convert(l["price"] / pack, l["currency"], cur, fx) if l.get("price") is not None else None
            l["approx"] = l["currency"] != cur
            l["diffs"] = spec_diff(d["specs"], l.get("specs", {}))
            # an alternative, or a listing whose specs differ from the part's, needs someone to approve it
            l["review"] = l["verdict"] == "unverified" and (l["role"] == "alt" or bool(l["diffs"]))
            l["usable"] = l["verdict"] != "rejected" and not l["review"]
        d["listings"] = sorted(listings.values(), key=lambda l: (l["market"], l["role"] != "original", l["id"]))
        d["search_urls"] = {m["id"]: mk.search_url(m, d["search"]) for m in c["markets"]}
        d["flags"] = {"review": sum(l["review"] for l in d["listings"]),
                      "rejected": sum(l["verdict"] == "rejected" for l in d["listings"])}
        priced = {l["id"]: l for l in d["listings"] if l["unit"] is not None and l["usable"]}
        pick = s.get("pick") if s.get("pick") in priced else (min(priced, key=lambda k: priced[k]["unit"]) if priced else None)
        d["pick"] = pick
        if pick and q is not None:
            l = priced[pick]
            pack = l.get("pack", 1) or 1
            if d.get("buy") is not None:                      # listings to buy, set in bom.toml
                packs = int(d["buy"])
            elif qty_unit(d["qty"]) not in COUNT_WORDS:      # "375 g", "1 m": one listing covers it
                packs = 1
            else:
                packs = math.ceil(q / pack - 1e-9)
            d["cost"] = {"line": packs * fxmod.convert(l["price"], l["currency"], cur, fx), "unit": l["unit"],
                         "packs": packs, "listing": pick, "market": l["market"], "approx": l["approx"]}

    def report(self, currency=None):
        """Everything the page shows: config, items with their effective links, status and cost, and totals."""
        c = self.cfg()
        sections, items = self.items(c)
        st = self.state()
        fx = self.fx(c)
        cur = (currency or c["currency"]).upper()
        mkts = {m["id"]: m for m in c["markets"]}
        pr = c.get("printing", {})
        tot = {"all": 0.0, "have": 0.0, "ordered": 0.0, "todo": 0.0, "unpriced": 0, "sections": {}}
        kits = {}
        for k in self.kits(c):
            s = st.get(k["id"], {})
            k["order"] = s.get("order") or k["order"]
            k["status"] = s.get("status") or "todo"
            k["cost"] = None
            self._buying(k, s, 1, c, cur, fx, mkts)
            k["parts"] = [d["id"] for d in items if d.get("kit_id") == k["id"]]
            kits[k["id"]] = k
        for d in items:
            s = st.get(d["id"], {})
            d["status"] = s.get("status") or ("have" if s.get("done") else "todo")
            d["note"], d["t"] = s.get("note", ""), s.get("t", "")
            q = qty_num(d["qty"])
            d["cost"] = None
            if d["kind"] == "bought":
                self._buying(d, s, q, c, cur, fx, mkts)
            else:
                mat = d["material"]
                dens = pr.get("density", {}).get(mat, DENSITY.get(mat.upper(), 1.24))
                d["grams"] = round(d["volume_cm3"] * dens * pr.get("fill", 0.6), 1)
                price = pr.get("price_per_kg", {}).get(mat) if isinstance(pr.get("price_per_kg"), dict) else pr.get("price_per_kg")
                if price is not None and q is not None:
                    pcur = pr.get("currency", c["currency"])
                    unit = fxmod.convert(d["grams"] / 1000 * price, pcur, cur, fx)
                    d["cost"] = {"line": unit * q if unit is not None else None, "unit": unit, "approx": pcur != cur}
            k = kits.get(d.get("kit_id"))
            if k:
                names = [i["name"] for i in items if i["id"] in k["parts"] and i["id"] != d["id"]]
                d["kit"] = {"id": k["id"], "name": k["name"], "order": k["order"], "with": names,
                            "first": k["parts"][0] == d["id"]}
                if k["order"] == "kit":
                    # one purchase: the kit's listings and status; its cost on the first part, shared by the rest
                    d["status"] = k["status"]
                    for key in ("listings", "search_urls", "flags", "pick"):
                        d[key] = k[key]
                    d["cost"] = k["cost"] if d["kit"]["first"] else ({**k["cost"], "line": 0.0, "shared": True} if k["cost"] else None)
                    if not d["kit"]["first"] and d["cost"] is None:
                        d["cost"] = {"line": 0.0, "shared": True}
            line = (d["cost"] or {}).get("line")
            if line is None:
                tot["unpriced"] += 1 if q else 0
                continue
            tot["all"] += line
            tot[d["status"]] += line
            sec = tot["sections"].setdefault(d["section"], {"all": 0.0, "have": 0.0, "ordered": 0.0, "todo": 0.0})
            sec["all"] += line
            sec[d["status"]] += line
        return {"title": c["title"], "currency": cur, "default_currency": c["currency"], "markets": c["markets"],
                "sections": sections, "items": items, "kits": list(kits.values()), "totals": tot,
                "fx": {"date": fx.get("date"), "source": fx.get("source"), "currencies": sorted(fx["rates"])}}
