#!/usr/bin/env python3
"""Write VERSION everywhere it appears: the package, the skill, and every agent app's plugin manifest.

    python3 scripts/sync_version.py           # write
    python3 scripts/sync_version.py --check   # exit 1 if anything is out of date (CI runs this)

The manifests are generated whole from the template below, so they never drift from each other either.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
V = (ROOT / "VERSION").read_text().strip()

DESC = ("The cad-to-bom plugin gives your agent a bill of materials, build checklist and cost tracker for hardware "
        "projects: bought parts with listings on Amazon, AliExpress or any shop, 3D printed parts from your STL and 3MF "
        "exports, spec checks on substitutes, and costs in any currency.")
SHORT = "Parts lists for CAD projects"
AUTHOR = {"name": "moaazsidat", "url": "https://github.com/moaazsidat"}
HOME, REPO = "https://cadtobom.dev", "https://github.com/moaazsidat/cad-to-bom"
SUPPORT = REPO + "/issues/new"
KEYWORDS = ["bom", "bill of materials", "cad", "3d printing", "sourcing", "skills"]

base = {"name": "cad-to-bom", "version": V, "description": DESC, "author": AUTHOR, "homepage": HOME,
        "repository": REPO, "license": "MIT", "keywords": KEYWORDS}

MANIFESTS = {
    ".claude-plugin/plugin.json": {**base, "documentationUrl": HOME, "supportUrl": SUPPORT, "skills": "./skills/"},
    ".claude-plugin/marketplace.json": {
        "name": "cad-to-bom", "owner": {"name": AUTHOR["name"]}, "description": SHORT, "version": V,
        "metadata": {"description": SHORT},
        "plugins": [{"name": "cad-to-bom", "source": "./", "description": DESC, "version": V,
                     "author": {"name": AUTHOR["name"]}, "homepage": HOME, "repository": REPO, "license": "MIT",
                     "category": "productivity", "tags": ["bom", "cad", "3d printing", "skills"]}]},
    ".codex-plugin/plugin.json": {**base, "skills": "./skills/", "interface": {
        "displayName": "cad-to-bom", "shortDescription": SHORT, "longDescription": DESC,
        "developerName": AUTHOR["name"], "composerIcon": "./.codex-plugin/logo.png", "logo": "./.codex-plugin/logo.png",
        "category": "Productivity", "capabilities": ["Write"], "websiteURL": HOME, "supportURL": SUPPORT,
        "defaultPrompt": ["Build a bill of materials for this project and tell me what's left to buy.",
                          "Find every part on Amazon and AliExpress, and flag substitutes for me to approve."]}},
    ".cursor-plugin/plugin.json": {**base, "documentationUrl": HOME, "supportUrl": SUPPORT,
                                   "logo": ".claude-plugin/icon.png", "skills": "./skills/"},
    "gemini-extension.json": {"name": "cad-to-bom", "version": V, "description": DESC},
}

# (file, pattern, replacement): one version in each text file that carries it.
TEXT = [
    ("pyproject.toml", r'(?m)^version = "[^"]*"', f'version = "{V}"'),
    ("src/cad_to_bom/__init__.py", r'__version__ = "[^"]*"', f'__version__ = "{V}"'),
    ("skills/cad-to-bom/SKILL.md", r"Written for `cad-to-bom==[^`]*`", f"Written for `cad-to-bom=={V}`"),
]


def main(check):
    stale = []
    for rel, data in MANIFESTS.items():
        p = ROOT / rel
        want = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if not p.is_file() or p.read_text() != want:
            stale.append(rel)
            if not check:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(want)
    for rel, pat, rep in TEXT:
        p = ROOT / rel
        s = p.read_text()
        if not re.search(pat, s):
            sys.exit(f"{rel}: no version to replace")
        new = re.sub(pat, rep, s, count=1)
        if new != s:
            stale.append(rel)
            if not check:
                p.write_text(new)
    if check and stale:
        sys.exit(f"out of date with VERSION {V}: {', '.join(stale)} (run scripts/sync_version.py)")
    print(("checked" if check else "wrote") + f" version {V}" + (f": {', '.join(stale)}" if stale and not check else ""))


if __name__ == "__main__":
    main("--check" in sys.argv)
