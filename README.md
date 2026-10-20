# sg-drafting-skill

An agent skill for drafting contract clauses under Singapore law from checked research, with a
drafting note whose every authority is traceable, and a precedent library for approved clauses.
Works with Codex and Claude Code. The helper is standard-library Python 3.11+.

## Why

Drafting notes are where unchecked law gets into legal work. An authority is remembered
rather than read, a pinpoint was never opened, or a statute from another jurisdiction appears
because it sounded right. This skill drafts only from a supplied research record and checks
the result deterministically.

## What the check refuses

| Refused | Example |
|---|---|
| An authority not in the supplied research | `[[S9 at [1]]]` when the research has no S9 |
| A pinpoint the research did not record | `[[S1 at [41]]]` when S1 was read at [40]-[42] |
| Reliance on an authority assessed as unsupported or unresolved | Citing it as support rather than as adverse |
| An adverse authority left unaddressed | The research marks S2 adverse; the note ignores it |
| A case citation typed outside a marker | "[2013] SGCA 43" in prose |
| Legislation the research does not cover | A clause naming a "Supply of Goods Act" |

Capture refuses a draft whose check failed, a draft edited after its check, a missing approver
or approval evidence, and a draft already in the library.

A passing check shows the note relies only on the supplied research at its recorded pinpoints.
It does not show that the drafting is right, that the research is complete, or that a captured
precedent should become standard wording.

## Use

See [SKILL.md](skills/singapore-clause-drafting/SKILL.md). In short: `init` a run with the
request, context and a `research@1` output; write the clause and a note citing through
`[[S1 at [35]]]` markers; `check`; `export` the proposal; and after the lawyer approves,
`capture` it into a precedent library.

Install by copying `skills/singapore-clause-drafting` into `.claude/skills/` or
`.agents/skills/`, or with the [legal engineering toolkit](https://github.com/kevanwee/legal-engineering-manifesto)
launcher, which binds it to the `drafting@1` and `capture@1` contracts.

## Related

Research comes from [sg-legalresearch-skill](https://github.com/kevanwee/sg-legalresearch-skill).
Playbook positions can come from [playbook-as-code](https://github.com/kevanwee/playbook-as-code);
captured precedents are a natural input to its playbooks.

## Status

The check and capture logic are tested with synthetic fixtures. The drafting method has not yet
been evaluated on real matters by a reviewing lawyer.

## Test

```
python -m unittest discover -s tests -v
```

## Licence

MIT. See [LICENSE](LICENSE).
