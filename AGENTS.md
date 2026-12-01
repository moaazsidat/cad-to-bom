# AGENTS.md

cad-to-bom is a bill of materials, build checklist and cost tracker for CAD projects: a Python CLI with no dependencies, a local web page, and an agent skill that drives the CLI.

## What is where

| Path | What it is |
| --- | --- |
| `src/cad_to_bom/cli.py` | The `cad-to-bom` command and its subcommands. |
| `src/cad_to_bom/project.py` | Reads `bom.toml`, keeps `bom-state.json`, works out listings, verdicts and costs. |
| `src/cad_to_bom/server.py` | `serve`: the page and its JSON API (`/api/project`, `/api/item`, `/api/mesh`). |
| `src/cad_to_bom/web/index.html` | The page, one file. |
| `src/cad_to_bom/mesh.py`, `fx.py`, `markets.py` | STL/3MF measurement, exchange rates, marketplaces. |
| `skills/cad-to-bom/SKILL.md` | The agent skill. cadtobom.dev serves a copy and the installer installs it. |
| `brand/` | The logo and its generator (`python3 brand/make.py brand`). |
| `examples/desk-lamp/` | An example project. |
| `tests/` | pytest. |

## Rules

- No runtime dependencies. Standard library only; Python 3.11+.
- The CLI and the page must stay equal: anything the page can do, a command can do, so an agent never has to drive the page.
- The skill runs plain `cad-to-bom` commands, installs nothing and ships no scripts. Change its `name` and `description` only with a person's approval. When it changes, cadtobom.dev needs a redeploy to serve the new copy.
- Don't bump the version in `pyproject.toml` or `src/cad_to_bom/__init__.py` during other work.

## Checks

```bash
python -m venv .venv && .venv/bin/pip install -e '.[test]' && .venv/bin/pytest
```
