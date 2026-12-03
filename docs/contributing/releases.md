# Releases

1. Move the `Unreleased` entries in `CHANGELOG.md` under a new `## X.Y.Z - YYYY-MM-DD` heading.
2. Set the version in `VERSION` (semver: a minor bump for new commands or `bom.toml` keys, a major bump for a
   change that breaks an existing `bom.toml` or `bom-state.json`).
3. `python3 scripts/sync_version.py` writes it into `pyproject.toml`, `src/cad_to_bom/__init__.py`, the skill's
   Setup block and every plugin manifest. Commit.
4. Publish a GitHub release tagged `vX.Y.Z`, with that version's changelog entries as the notes. The Publish workflow builds and uploads to PyPI (Trusted Publishing).
5. Update cadtobom.dev so the installer serves the new skill: in
   [moaazsidat/cadtobom.dev](https://github.com/moaazsidat/cadtobom.dev), `scripts/sync.sh ../cad-to-bom`, commit,
   `npx wrangler deploy`.

The skill on cadtobom.dev should never be ahead of PyPI. A skill written for a version that isn't released yet
tells agents to update to something they can't install.
