# AGENTS.md

cad-to-bom is a bill of materials, build checklist and cost tracker for CAD projects: an agent skill, and the
`cad-to-bom` command it drives (a Python CLI with no dependencies, plus a local web page).

## What is where

| Path | What it is |
| --- | --- |
| `skills/cad-to-bom/` | The agent skill: `SKILL.md`, `references/` (one topic each), `agents/openai.yaml` (Codex). |
| `.claude-plugin/`, `.codex-plugin/`, `.cursor-plugin/`, `gemini-extension.json` | Plugin manifests, each pointing at `skills/`. Generated; don't edit by hand. |
| `VERSION` | The one version. `scripts/sync_version.py` writes it everywhere else. |
| `src/cad_to_bom/cli.py` | The `cad-to-bom` command and its subcommands. |
| `src/cad_to_bom/project.py` | Reads `bom.toml`, keeps `bom-state.json`, works out listings, verdicts and costs. |
| `src/cad_to_bom/agent.py` | `doctor` and `update`: the install, the skill in agent folders, PyPI. |
| `src/cad_to_bom/server.py` | `serve`: the page and its JSON API (`/api/project`, `/api/item`, `/api/mesh`). |
| `src/cad_to_bom/web/index.html` | The page, one file. Desktop and phone layouts. |
| `src/cad_to_bom/solidcraft.py` | SolidCraft designs: `import solidcraft` (BOM, STLs) and `guide solidcraft` (steps from exploded views), all through `solidcraft-cli`. |
| `src/cad_to_bom/mesh.py`, `fx.py`, `markets.py` | STL/3MF measurement, exchange rates, marketplaces. |
| `brand/` | The logo and its generator (`python3 brand/make.py brand`). |
| `examples/text-to-cad/`, `examples/solidcraft/` | Example projects, grouped by the CAD tool they come from (`desk-lamp`, `spool-holder`). |
| `docs/` | Install guide, and `contributing/` (writing the skill, releases). |
| `tests/` | pytest. |
| `CHANGELOG.md` | What changed in each release; `Unreleased` at the top. |

The website and installers live in a separate repository, [moaazsidat/cadtobom.dev](https://github.com/moaazsidat/cadtobom.dev).

## Read before you change

| Change | Read |
| --- | --- |
| The skill | [docs/contributing/writing-a-skill.md](docs/contributing/writing-a-skill.md) |
| A version, a release | [docs/contributing/releases.md](docs/contributing/releases.md) |
| Installing, plugins | [docs/install.md](docs/install.md) |
| Anything else | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Rules that hold everywhere

- No runtime dependencies: standard library only, Python 3.11+.
- The CLI and the page stay equal: anything the page can do, a command can do, so an agent never has to drive
  the page. A new command or flag changes the skill in the same pull request.
- The skill runs plain `cad-to-bom` commands, installs nothing beyond its Setup block and ships no scripts.
  Change its `name` and `description` only with the maintainer's approval.
- Never bump `VERSION` during other work, and never edit a version anywhere else: run `scripts/sync_version.py`.
- The skill on cadtobom.dev is never ahead of PyPI.
- A change a user or agent would notice gets a line under `Unreleased` in `CHANGELOG.md`.

## Checks

```bash
python -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/pytest -q                       # includes the version-sync check
python3 scripts/sync_version.py --check
claude plugin validate .                  # after touching a manifest or the skill's frontmatter
```
