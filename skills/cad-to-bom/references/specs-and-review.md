# Specs and review

A listing **needs review** when it is an alternative, or when its specs differ from the part's (including a
spec the listing doesn't state). Until it is approved, the part is flagged (the page's *Review* filter) and the
listing is left out of the cost.

## Reading the diffs

`cad-to-bom list --listings` (or `--json`) shows each listing's verdict and diffs: `key: want X, got Y`, or
`got ?` where the listing didn't state it.

## Verdicts

```bash
cad-to-bom verify <id> <listing> approved
cad-to-bom verify <id> <listing> rejected --reason "ZZ shields, need 2RS seals"
cad-to-bom verify <id> <listing> unverified
```

- **approved**: the person checked it fits. Don't set this yourself unless they ask.
- **rejected**: kept on record with the reason, so nobody evaluates it again. You may reject a clear mismatch
  (a wrong size, thread, voltage). Always give the reason.
- **unverified**: back to undecided.

## Helping the person decide

For each listing that needs review, say what differs and whether it matters for this part: a 7 mm vs 8 mm
bore doesn't fit; a black vs silver finish probably doesn't matter. Give your recommendation, then leave the
call to them.
