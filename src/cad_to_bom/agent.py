"""`doctor` and `update`: is everything an agent needs here, and bring it up to date."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.request

from . import __version__

SKILL_URL = "https://cadtobom.dev/skill/SKILL.md"
PYPI_URL = "https://pypi.org/pypi/cad-to-bom/json"
INSTALL_HINT = "curl -fsSL https://cadtobom.dev/install.sh | sh   (Windows: irm https://cadtobom.dev/install.ps1 | iex)"


def skill_roots():
    """Agent folders the installer puts the skill in, the same three as install.sh: Claude Code, Codex, ~/.agents."""
    home = pathlib.Path.home()
    return [pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
            pathlib.Path(os.environ.get("CODEX_HOME") or home / ".codex"),
            home / ".agents"]


def skill_version(text):
    """The cad-to-bom version a SKILL.md says it was written for, or None."""
    m = re.search(r"Written for `cad-to-bom==([0-9][^`]*)`", text)
    return m.group(1) if m else None


def _get(url, timeout=5):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"cad-to-bom/{__version__}"}),
                                timeout=timeout) as r:
        return r.read()


def latest_version():
    try:
        return json.loads(_get(PYPI_URL))["info"]["version"]
    except Exception:
        return None


def _vt(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:3])


def doctor(config=None, offline=False):
    """Print one line per check; return 1 if any failed."""
    bad = 0

    def line(ok, what, detail=""):
        nonlocal bad
        mark = {True: "ok  ", False: "FAIL", None: "warn"}[ok]
        bad += ok is False
        print(f"{mark}  {what}" + (f": {detail}" if detail else ""))

    line(sys.version_info >= (3, 11), "python", sys.version.split()[0])
    line(True, "cad-to-bom", f"{__version__} ({pathlib.Path(__file__).parent})")
    if not offline:
        latest = latest_version()
        if latest is None:
            line(None, "latest release", "PyPI could not be reached")
        elif _vt(latest) > _vt(__version__):
            line(None, "latest release", f"{latest} is out; run `cad-to-bom update`")
        else:
            line(True, "latest release", latest)
    line(True if shutil.which("uv") else None, "uv", shutil.which("uv") or "not on PATH (the installer and `update` use it)")

    found = []
    for root in skill_roots():
        f = root / "skills" / "cad-to-bom" / "SKILL.md"
        if f.is_file():
            v = skill_version(f.read_text(encoding="utf-8", errors="replace"))
            found.append(f)
            if v is None:
                line(None, "skill", f"{f} names no version")
            elif _vt(v)[:2] != _vt(__version__)[:2]:
                line(None, "skill", f"{f} is written for {v}, cad-to-bom is {__version__}; run `cad-to-bom update`")
            else:
                line(True, "skill", f"{f} ({v})")
    if not found:
        line(None, "skill", "not installed in any agent folder; run `cad-to-bom update` or the installer: " + INSTALL_HINT)

    if config is not None:
        from .project import Project
        p = pathlib.Path(config)
        if p.is_dir():
            p = p / "bom.toml"
        if not p.is_file():
            line(None, "bom.toml", f"none at {p}")
        else:
            try:
                pr = Project(p, offline=offline)
                r = pr.report()
                items = r["items"]
                printed = [i for i in items if i["kind"] == "printed"]
                line(True, "bom.toml", f"{p}: {len(items) - len(printed)} bought, {len(printed)} printed parts")
                if not printed and pr.cfg.get("printed"):
                    line(None, "printed parts", "[[printed]] globs match no STL or 3MF files")
                unmeasured = [i["name"] for i in printed if not i.get("bbox")]
                if unmeasured:
                    line(False, "meshes", "could not measure " + ", ".join(unmeasured))
                fx = r.get("fx") or {}
                line(True if fx.get("source") else None, "exchange rates", f"{fx.get('source', 'none')} {fx.get('date') or ''}".strip())
            except Exception as e:
                line(False, "bom.toml", f"{p}: {type(e).__name__}: {e}")
    return 1 if bad else 0


def update(skill_only=False):
    """Upgrade cad-to-bom with uv, then refresh the skill in each agent folder that has one (or ~/.agents)."""
    code = 0
    if not skill_only:
        uv = shutil.which("uv")
        if uv:
            print("Upgrading cad-to-bom with uv...")
            code = subprocess.call([uv, "tool", "install", "--upgrade", "--python", ">=3.11", "cad-to-bom"])
        else:
            print("uv is not on PATH. Upgrade with the tool you installed with, e.g. `pip install -U cad-to-bom`, "
                  "or run the installer: " + INSTALL_HINT)
    try:
        text = _get(SKILL_URL, timeout=10)
    except Exception as e:
        print(f"The skill could not be downloaded from {SKILL_URL}: {e}")
        return 1
    roots = [r for r in skill_roots() if r.is_dir()] or [pathlib.Path.home() / ".agents"]
    for root in roots:
        d = root / "skills" / "cad-to-bom"
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_bytes(text)
        print(f"Skill updated: {d} ({skill_version(text.decode('utf-8', 'replace')) or 'no version'})")
    print("If you installed the cad-to-bom plugin in an agent app, update it there too.")
    return code
