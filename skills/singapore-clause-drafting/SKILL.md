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
contains a case citation outside a marker, or names a case or legislation the research does not
cover, including by an abbreviation such as UCTA. It warns about "Rules", "Regulations" or a "Code"
with no year: decide whether each is legislation. It cannot spot a case named without " v ".
Fix the draft or note, or record an open point; never edit the research to make the check pass.

`export <run>` prints the `drafting@1` result: status `proposal`, the clause, the rendered
note, the sources used, the adverse authorities addressed, assumptions and open points.
Export refuses a failed check, and a draft or note edited after the check.

Present the clause as a proposal for the responsible lawyer. A passing check shows the note
relies only on the supplied research at its recorded pinpoints; it does not show that the
drafting achieves the objective or that the research is complete.

## Capture approved clauses

A precedent library outlives the matter and is read on other clients' work, so capture keeps the
drafting judgement and leaves the matter behind.

1. **Consent.** Capture only after the responsible lawyer approves the clause, and only when the
   owner has agreed that it may be kept for reuse: approval for the matter is not that consent,
   and silence is not consent. A standing instruction in a released workflow counts; cite it.
2. **Generalise.** Before capture, revise the clause and note to peer level: parties by their
   defined roles (the Supplier, the Buyer), no names, amounts, dates, codenames or facts that
   would identify the matter, and re-run `check`. Authorities stay; they are public.
3. **Capture** with a private matter-terms file listing the matter's names (one per line,
   outside source control; it may be empty when there are none):
   `capture <library> <run> --approved-by "<name>" --evidence "<their approval>" --date YYYY-MM-DD
   --consent "<their agreement to reuse>" --matter-terms <file>`.
   Capture screens the request, topic, clause, note and ledger reference for those names and for
   direct identifiers, and refuses on any finding without repeating the matched text. Revise and
   check again; never edit the terms file to get past the screen.

The library entry keeps the clause, the rendered note, the sources, the research ledger, the
approval, the retention consent and the screen result. It is an approved precedent, not firm
standard wording; the playbook owner decides whether it becomes standard. Never capture on
anyone's behalf, and never capture a draft whose check failed.

## Boundaries

Do not send the clause to a client or counterparty, file it, or describe it as approved before
the lawyer decides. Matter facts stay in the run, not in this skill or the precedent library's
topic names.
