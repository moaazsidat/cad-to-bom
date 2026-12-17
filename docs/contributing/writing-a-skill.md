# Writing the skill

`skills/cad-to-bom/` is what an agent reads. Agents load `SKILL.md` when its `description` matches the task,
then open a reference only when the task needs it. Write for that.

## SKILL.md

- **Frontmatter.** `name`, `description`, `license`, `metadata.repository`. The `description` decides when the
  skill loads: say what it does and the requests it's for, in the person's words ("a parts list", "what's left
  to buy"). Change `name` or `description` only with the maintainer's approval.
- **Start with the task.** The table near the top maps each task to the command to start with and the reference
  to read. Every task an agent is asked to do should be a row.
- **Setup.** It names the version the skill was written for (`Written for cad-to-bom==X.Y.Z`, written by
  `scripts/sync_version.py`) and says what to do when the command is missing, older, or newer. Don't edit the
  version by hand.
- **Rules.** The few things an agent must never get wrong: it doesn't approve its own substitutes, records only
  what a listing states, and never touches `bom-state.json` by hand.
- Keep SKILL.md short. Detail goes in references.

## References

One file per topic in `references/`, each standing alone: what it is, the commands with real flags, and how to
judge the hard cases. Link it from the task table.

## Rules for the skill

- It runs plain `cad-to-bom` commands. It installs nothing beyond what Setup says, ships no scripts, and
  imports no other skill.
- Every command and flag it names must exist. When the CLI changes, change the skill in the same pull request.
- The CLI and the page stay equal, so the skill never needs to drive the page.

## Trying it

Copy it into an agent folder (see [CONTRIBUTING.md](../../CONTRIBUTING.md#test-in-an-agent-app)) and ask for
real tasks on `examples/text-to-cad/desk-lamp`. Read the transcript: where the agent guessed, the skill was missing a line.
