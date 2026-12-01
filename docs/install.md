# Installing cad-to-bom

## The installer

```bash
curl -fsSL https://cadtobom.dev/install.sh | sh        # macOS, Linux
irm https://cadtobom.dev/install.ps1 | iex             # Windows PowerShell
```

It:

1. installs [uv](https://docs.astral.sh/uv/) with uv's own installer, if uv isn't here;
2. installs or upgrades the `cad-to-bom` command: `uv tool install --upgrade cad-to-bom` (uv fetches a Python
   3.11+ if you have none);
3. copies the cad-to-bom skill into each agent folder that exists: `~/.claude/skills` (Claude Code;
   `CLAUDE_CONFIG_DIR` if set), `~/.codex/skills` (Codex; `CODEX_HOME` if set), and `~/.agents/skills` (read by
   several other agents). If none exists, it uses `~/.agents/skills`.

Run it again to update both. It takes no options.

## As a plugin

The repository is also a plugin for agent apps that install them; each points at `skills/`:

- **Claude Code:** `/plugin install cad-to-bom --marketplace moaazsidat/cad-to-bom` (Claude Code 2.1.275 or later;
  on older versions, `/plugin marketplace add moaazsidat/cad-to-bom`, then `/plugin install cad-to-bom@cad-to-bom`).
- **Codex, Cursor, Gemini CLI:** add `https://github.com/moaazsidat/cad-to-bom` as a plugin or extension in the app.

A plugin installs the skill only. The `cad-to-bom` command still needs installing, with the installer or uv.

## By hand

```bash
uv tool install cad-to-bom      # or: pipx install cad-to-bom / pip install cad-to-bom
cad-to-bom update --skill-only  # put the skill in your agent folders
```

## Updating, checking, removing

```bash
cad-to-bom update       # upgrade the command with uv and refresh the skill
cad-to-bom doctor       # check the install and the skill; add -c <dir> to check a project
uv tool uninstall cad-to-bom
rm -r ~/.claude/skills/cad-to-bom ~/.codex/skills/cad-to-bom ~/.agents/skills/cad-to-bom
```
