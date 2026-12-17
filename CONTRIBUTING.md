# Contributing

How to set up a checkout of cad-to-bom, work in it, and try a change in an agent app.
[AGENTS.md](AGENTS.md) is the index for the rest: what is where, the rules, and the check to run.
Report a security problem privately, as [SECURITY.md](SECURITY.md) says, never as an issue or a pull request.

## Local checkout

Branch from `main` and open the pull request against `moaazsidat/cad-to-bom:main`.

```bash
python -m venv .venv && .venv/bin/pip install -e '.[test]'
.venv/bin/pytest -q
.venv/bin/cad-to-bom serve -c examples/text-to-cad/desk-lamp --open
```

cad-to-bom has no runtime dependencies and supports Python 3.11+. Keep it that way: standard library only.

## Bug reports

Open an [issue](https://github.com/moaazsidat/cad-to-bom/issues) with:

- the output of `cad-to-bom doctor -c <your project>`;
- your `bom.toml`, or the part of it that matters;
- what you expected and what happened. If an agent did it, say which agent and what it did.

## Changing the skill

The skill is `skills/cad-to-bom/`: `SKILL.md`, its `references/`, and `agents/openai.yaml`. Read
[docs/contributing/writing-a-skill.md](docs/contributing/writing-a-skill.md) first.
Tell us what the skill got wrong, too; an issue with the agent's transcript is as useful as a fix.

## Test in an agent app

Point an agent at this checkout instead of the released skill:

- **Claude Code:** `/plugin marketplace add ./` from the checkout, then `/plugin install cad-to-bom@cad-to-bom`.
  Or copy the skill: `cp -r skills/cad-to-bom ~/.claude/skills/`.
- **Codex:** `cp -r skills/cad-to-bom ~/.codex/skills/`.
- **Others:** `cp -r skills/cad-to-bom ~/.agents/skills/`.

Then ask it for a parts list in `examples/text-to-cad/desk-lamp`, and watch which commands it runs.

## Versions and releases

`VERSION` is the one version. `python3 scripts/sync_version.py` writes it into `pyproject.toml`, the package, the
skill's Setup block and every plugin manifest; CI fails if they disagree. See
[docs/contributing/releases.md](docs/contributing/releases.md).

Add a line under `Unreleased` in [CHANGELOG.md](CHANGELOG.md) for any change a user or agent would notice.
