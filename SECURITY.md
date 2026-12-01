# Security Policy

## Scope

cad-to-bom is a local tool: a command and a web page that run on your computer, as you, with your files.

**The server.** `cad-to-bom serve` listens on `127.0.0.1` and has **no authentication**. Anyone who can reach
the port can read and edit your BOM. To use it from another device, put it behind something that does
authenticate (an SSH tunnel, a VPN, `tailscale serve`) rather than binding to `0.0.0.0` on an untrusted network.

**Network.** cad-to-bom fetches exchange rates from frankfurter.app, and `doctor` and `update` contact PyPI and
cadtobom.dev. The page loads three.js from jsDelivr for 3D previews. Nothing else leaves your computer: no
telemetry, no accounts.

**The installer.** `install.sh` and `install.ps1` (served by cadtobom.dev, source in
[moaazsidat/cadtobom.dev](https://github.com/moaazsidat/cadtobom.dev)) install uv from astral.sh, cad-to-bom from
PyPI, and copy the skill into your agent folders. Read them before running them: `curl -fsSL https://cadtobom.dev/install.sh`.

## Reporting a vulnerability

Report it privately through GitHub's
[private vulnerability reporting](https://github.com/moaazsidat/cad-to-bom/security/advisories/new), not as an
issue or pull request. Include steps to reproduce and the version (`cad-to-bom --version`).
