---
name: singapore-clause-drafting
description: Draft a contract clause and a drafting note under Singapore law from supplied research and instructions, as a proposal for a lawyer's review, and capture approved clauses as precedents with their sources. Use when a workflow or lawyer needs boilerplate or bespoke contract wording with an explanation grounded in checked Singapore authorities.
---

# Singapore clause drafting

A clause is only as reliable as the law behind it, and drafting notes are where unchecked
law slips in: an authority remembered rather than read, a statute from another jurisdiction,
a pinpoint that was never opened. This skill drafts from supplied research only, and a
deterministic check refuses a note or clause that strays outside it.

## Inputs

- **Request and context.** What the clause must achieve, and the contract it sits in. Ask
  when the objective is unclear, for example whether an exclusion should cover every kind of
  implied term or only some.
- **Research.** A `research@1` output, typically from the `singapore-legal-research` skill:
  its authorities and evidence ledger are the only legal sources you may use. If the research
  does not answer a point the draft needs, record an open point. Do not fill it from memory.
- **Playbook.** Approved positions or precedent wording, if any. Departures from it are listed.
- **Reviewer comments.** When revising after a rejection, the reasons given.

Start a private run outside source control with
`python <this skill>/scripts/drafting.py init <run> --request "..." --context "..."
--law-as-at YYYY-MM-DD --research research.json [--playbook file] [--reviewer-comments "..."]`.
Use a fresh run for every revision and pass `--revises <previous run_id>`.

## Draft

1. **The clause.** Plain, precise wording. Use the contract's defined terms consistently and
   define new ones once. State exactly what the clause covers: an exclusion should name the
   categories it excludes rather than say "all", where the research shows the categories
   matter. Name a statute only if the research covers it; the check refuses others.
2. **The drafting note.** Explain what the clause does, why it is worded as it is, and how
   the authorities bear on it. Cite only through markers:
   - `[[S1 at [35]]]` where a supporting or qualifying authority is relied on;
   - `[[adverse S2 at [12]]]` where an adverse authority is addressed. Every authority the
     research marks adverse must be addressed in the note.
   The pinpoint must be the one in the research record. Do not type case citations or Act
   names outside markers; `render` and `export` turn markers into citations.
3. **Assumptions and open points.** Record them in the run's `assumptions` and
   `open_points`; research limitations are added to the open points automatically. List
   playbook departures in `playbook_deviations`.

## Check and deliver

Run `check <run> --draft draft.md --note note.md`. It fails when the note cites an authority
not in the research, uses a pinpoint the research did not record, relies on an authority the
research assessed as unsupported or unresolved, leaves an adverse authority unaddressed,
contains a case citation outside a marker, or names legislation the research does not cover.
Fix the draft or note, or record an open point; never edit the research to make the check pass.

`export <run>` prints the `drafting@1` result: status `proposal`, the clause, the rendered
note, the sources used, the adverse authorities addressed, assumptions and open points.
Export refuses a failed check, and a draft or note edited after the check.

Present the clause as a proposal for the responsible lawyer. A passing check shows the note
relies only on the supplied research at its recorded pinpoints; it does not show that the
drafting achieves the objective or that the research is complete.

## Capture approved clauses

Only after the responsible lawyer approves, and only with their actual decision:
`capture <library> <run> --approved-by "<name>" --evidence "<their approval>" --date YYYY-MM-DD`.
The library entry keeps the clause, the rendered note, the sources, the research ledger and
the approval. It is an approved precedent for that matter, not firm standard wording; the
playbook owner decides whether it becomes standard. Never capture on anyone's behalf, and
never capture a draft whose check failed.

## Boundaries

Do not send the clause to a client or counterparty, file it, or describe it as approved before
the lawyer decides. Matter facts stay in the run, not in this skill or the precedent library's
topic names.
