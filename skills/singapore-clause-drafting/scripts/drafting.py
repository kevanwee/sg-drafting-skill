"""Drafting records: a draft and drafting note that rely only on supplied research, and capture of approved work.

Standard library only. Commands:
    init RUN --request TEXT --context TEXT --law-as-at YYYY-MM-DD --research RESEARCH.json
         [--playbook FILE] [--reviewer-comments TEXT] [--revises RUN_ID]
    check RUN --draft DRAFT.md --note NOTE.md
    render RUN
    export RUN
    capture LIBRARY RUN --approved-by NAME --evidence TEXT --date YYYY-MM-DD --consent TEXT
            --matter-terms FILE [--topic TEXT]

In the drafting note, cite authorities only through markers: [[S1 at [35]]] for a supporting
authority, [[adverse S2 at [12]]] where an adverse authority is addressed. RESEARCH.json is a
research@1 output: its authorities and ledger are the only legal sources the draft may use.
Capture screens everything it would copy into the library for direct identifiers and for the
matter's known names in FILE (one per line; '#' starts a comment), and refuses on any finding.
Exit codes: 0 ok, 1 check failed or refused, 2 usage or input error.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import unicodedata
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

# A pinpoint is whole bracketed groups and plain text, e.g. "[40]-[42]" or "s 55(1)", so "[[S2 at [12]]]" ends after "[12]".
MARKER = re.compile(r"\[\[\s*(adverse\s+)?([A-Za-z][A-Za-z0-9_-]*)\s+at\s+((?:\[[^\[\]]*\]|[^\[\]])+?)\s*\]\]")
# Reports and courts: "[2013] 4 SLR 193", "[1893] 1 Ch 256", "[2020] EWCA Civ 5", "(1854) 9 Exch 341".
REPORT = r"[A-Z][A-Za-z()&.]*(?:\s+[A-Z][A-Za-z()&.]*){0,3}"
CASE_CITATION = re.compile(rf"\[\d{{4}}\]\s+(?:\d+\s+)?{REPORT}\s+\d+|\(\d{{4}}\)\s+\d+\s+{REPORT}\s+\d+")
CASE_NAME = re.compile(r"(?<![\w.])([A-Z][\w'’()&.-]*)\s+vs?\.?\s+([A-Z][\w'’()&-]*)")
CONNECTOR = r"(?:of|and|the|for|in|on|to|&)"
WORD = r"(?!(?:Act|Ordinance|Regulations|Rules|Code)\b)[A-Z][\w'()-]*"
WORDS = rf"\b{WORD}(?:\s+(?:{WORD}|{CONNECTOR}))*\s+"
ACT = re.compile(WORDS + r"(?:Act|Ordinance)\b|" + WORDS + r"(?:Regulations|Rules|Code)\s+(?:19|20)\d\d\b|"
                 r"\bRules\s+of\s+Court\b|\b(?:Penal|Civil\s+Procedure|Criminal\s+Procedure)\s+Code\b")
# Without a year these are as often contract terms ("Site Rules") as legislation, so they are only warned about.
PERHAPS_LEGISLATION = re.compile(WORDS + r"(?:Regulations|Rules|Code)\b(?!\s+(?:19|20)\d\d)")
SHORT_NAMES = {"UCTA": "unfair contract terms act", "PDPA": "personal data protection act",
               "SOGA": "sale of goods act", "CPFTA": "consumer protection (fair trading) act",
               "IRDA": "insolvency, restructuring and dissolution act",
               "SOPA": "building and construction industry security of payment act"}
SHORT_NAME = re.compile(r"\b(?:" + "|".join(SHORT_NAMES) + r")\b")
# Any other abbreviation used with a section number: "s 3 of the XYZA", "XYZA s 3".
SHORT_WITH_SECTION = re.compile(r"\bss?\s*\d+[A-Z]*(?:\(\w+\))*\s+(?:of\s+)?(?:the\s+)?([A-Z]{3,})\b|\b([A-Z]{3,}),?\s+ss?\s*\d")
SUPPORTING = ("supported", "qualified")
STANDARD_LIMIT = ("A passing check shows the note cites only the supplied research at its recorded pinpoints and "
                  "addresses every adverse authority; it does not show the drafting is right or the research complete.")

# Direct identifiers that never belong in a reusable precedent.
IDENTIFIERS = {
    "NRIC or FIN number": re.compile(r"\b[STFGM]\d{7}[A-Z]\b", re.I),
    "UEN": re.compile(r"\b(?:\d{8,9}[A-Z]|[RST]\d{2}[A-Z]{2}\d{4}[A-Z])\b"),
    "email address": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    "telephone number": re.compile(r"(?<!\d)(?:\+65[\s-]?)?[3689]\d{3}[\s-]?\d{4}(?!\d)"),
}
SCREEN_LIMIT = ("Direct identifiers and listed names only. Amounts, dates and a recognisable fact pattern are "
                "removed by generalising the clause before capture, which the approver confirms.")


class UsageError(Exception):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def collapse(text):
    return re.sub(r"\s+", " ", text.replace("–", "-").replace("—", "-")).strip()


def load(run):
    path = Path(run) / "run.json"
    if not path.is_file():
        raise UsageError(f"No run.json in {run}; run init first")
    return json.loads(path.read_text(encoding="utf-8"))


def save(run, data):
    (Path(run) / "run.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def statute_name(match_text):
    name = re.sub(r"^(?:The|This|That|Under|By|Pursuant)\s+", "", match_text.strip())
    return collapse(name)


def is_short_for(short, citation):
    """Whether an abbreviation is the known or initial-letter short form of a researched Act."""
    if SHORT_NAMES.get(short, short.lower()) in citation:
        return True
    words = re.findall(r"[a-z]+", re.split(r"\bact\b", citation)[0]) + ["act"]
    initials = ("".join(w[0] for w in words), "".join(w[0] for w in words if not re.fullmatch(CONNECTOR, w)))
    return short.lower() in initials


def cmd_init(args):
    run = Path(args.run)
    if (run / "run.json").exists():
        raise UsageError("run.json already exists; use a fresh run folder for each draft or revision")
    date.fromisoformat(args.law_as_at)
    research = json.loads(Path(args.research).read_text(encoding="utf-8-sig"))
    if not isinstance(research.get("authorities"), list) or "ledger" not in research:
        raise UsageError("Research file must be a research@1 output with authorities and ledger")
    ids = [a.get("source_id") for a in research["authorities"]]
    if len(ids) != len(set(ids)):
        raise UsageError("Research authorities must have unique source_id values")
    run.mkdir(parents=True, exist_ok=True)
    playbook = None
    if args.playbook:
        kept = run / ("playbook" + Path(args.playbook).suffix)
        shutil.copyfile(args.playbook, kept)
        playbook = {"file": kept.name, "sha256": sha256(kept)}
    data = {"schema_version": 1, "run_id": uuid.uuid4().hex,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "request": args.request, "context": args.context, "law_as_at": args.law_as_at,
            "reviewer_comments": args.reviewer_comments or "", "revises": args.revises or None,
            "authorities": research["authorities"], "research_ledger": research["ledger"],
            "research_coverage": research.get("coverage"), "research_limitations": research.get("limitations", []),
            "playbook": playbook, "draft": None, "note": None,
            "assumptions": [], "open_points": [], "playbook_deviations": [], "review": ""}
    save(run, data)
    return {"status": "initialised", "run_id": data["run_id"], "authorities": len(ids)}


def analyse(data, draft_text, note_text):
    errors, warnings = [], []
    authorities = {a["source_id"]: a for a in data["authorities"]}
    legislation = [collapse(a["citation"]).lower() for a in data["authorities"] if a.get("kind") == "legislation"]
    cases = [re.sub(r"\bvs?\.?(?=\s)", "v", collapse(a["citation"]).lower())
             for a in data["authorities"] if a.get("kind") != "legislation"]
    markers = []
    for match in MARKER.finditer(note_text):
        adverse, source_id, pinpoint = bool(match.group(1)), match.group(2), match.group(3)
        markers.append((adverse, source_id, pinpoint, match.start()))
        authority = authorities.get(source_id)
        if authority is None:
            errors.append(f"note cites {source_id}, which is not in the supplied research")
            continue
        if collapse(pinpoint) != collapse(authority["pinpoint"]):
            errors.append(f"note cites {source_id} at {pinpoint!r}; the research records {authority['pinpoint']!r}")
        if not adverse and authority.get("assessment") not in SUPPORTING:
            errors.append(f"note relies on {source_id}, which the research assessed as {authority.get('assessment')}; "
                          "cite it as adverse or remove it")
        if not adverse and authority.get("role") == "adverse":
            errors.append(f"{source_id} is an adverse authority; cite it with an adverse marker and address it")
    addressed = {source_id for adverse, source_id, _, _ in markers if adverse}
    for authority in data["authorities"]:
        if authority.get("role") == "adverse" and authority["source_id"] not in addressed:
            errors.append(f"adverse authority {authority['source_id']} ({authority['citation']}) is not addressed in the note")
    unmarked_note = MARKER.sub(" ", note_text)
    for label, text in (("note", unmarked_note), ("draft", draft_text)):
        for match in CASE_CITATION.finditer(text):
            errors.append(f"{label} contains an unsourced case citation {match.group(0)!r}; cite through a research marker")
        for match in CASE_NAME.finditer(text):
            name = collapse(f"{match.group(1)} v {match.group(2)}")
            if not any(name.lower() in cite for cite in cases):
                errors.append(f"{label} names a case {name!r} that is not in the supplied research; cite through a research marker")
        acts = [statute_name(m.group(0)) for m in ACT.finditer(text)]
        for name in acts:
            bare = re.sub(r"\s+(?:19|20)\d\d$", "", name).lower()
            if not any(bare in citation for citation in legislation):
                errors.append(f"{label} names legislation {name!r} that is not in the supplied research")
        shorts = {m.group(0) for m in SHORT_NAME.finditer(text)}
        shorts.update(m.group(1) or m.group(2) for m in SHORT_WITH_SECTION.finditer(text))
        for short in sorted(shorts):
            if not any(is_short_for(short, citation) for citation in legislation):
                errors.append(f"{label} names legislation {short!r} that is not in the supplied research")
        for match in PERHAPS_LEGISLATION.finditer(text):
            name = statute_name(match.group(0))
            if not any(name.lower() in citation for citation in legislation + [a.lower() for a in acts]):
                warnings.append(f"{label} uses {name!r}; if this is legislation it must be in the supplied research")
    if not markers:
        warnings.append("the note cites no authority; confirm that the draft needs no legal support")
    if data.get("research_coverage") != "researched":
        warnings.append(f"research coverage is {data.get('research_coverage')}; carry its limitations into the open points")
    return markers, errors, warnings


def cmd_check(args):
    run, data = Path(args.run), load(args.run)
    for key, source in (("draft", args.draft), ("note", args.note)):
        kept = run / f"{key}.md"
        if Path(source).resolve() != kept.resolve():
            shutil.copyfile(source, kept)
        data[key] = {"file": kept.name, "sha256": sha256(kept)}
    draft_text = (run / "draft.md").read_text(encoding="utf-8")
    note_text = (run / "note.md").read_text(encoding="utf-8")
    markers, errors, warnings = analyse(data, draft_text, note_text)
    if not data["review"].strip():
        warnings.append("review is empty: record who reviewed the draft before it goes to the responsible lawyer")
    save(run, data)
    result = {"status": "fail" if errors else "pass", "errors": errors, "warnings": warnings,
              "markers": len(markers), "draft_sha256": data["draft"]["sha256"], "note_sha256": data["note"]["sha256"],
              "checked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (run / "check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def current_check(run, data):
    """The saved check, only if it passed and the draft and note are unchanged since."""
    path = Path(run) / "check.json"
    if not path.is_file() or not data.get("draft") or not data.get("note"):
        raise UsageError("Run check before render, export or capture")
    result = json.loads(path.read_text(encoding="utf-8"))
    for key in ("draft", "note"):
        if sha256(Path(run) / data[key]["file"]) != result[f"{key}_sha256"]:
            raise UsageError(f"The {key} changed after the last check; run check again")
    return result


def rendered_note(data, note_text):
    authorities = {a["source_id"]: a for a in data["authorities"]}

    def render(match):
        authority = authorities.get(match.group(2))
        return f"{authority['citation']} at {match.group(3)}" if authority else match.group(0)
    return MARKER.sub(render, note_text)


def sentence_around(text, position):
    start = max(text.rfind(".", 0, position), text.rfind("\n", 0, position)) + 1
    ends = [i for i in (text.find(".", position), text.find("\n", position)) if i != -1]
    return collapse(MARKER.sub("", text[start:(min(ends) + 1 if ends else len(text))])) or "Cited in the drafting note."


def cmd_render(args):
    data = load(args.run)
    current_check(args.run, data)
    note_text = (Path(args.run) / "note.md").read_text(encoding="utf-8")
    out = Path(args.run) / "note.rendered.md"
    out.write_text(rendered_note(data, note_text), encoding="utf-8")
    return {"status": "rendered", "path": str(out)}


def cmd_export(args):
    run, data = Path(args.run), load(args.run)
    result = current_check(run, data)
    if result["status"] != "pass":
        raise RefusedError("The drafting check failed; fix the errors before exporting: " + "; ".join(result["errors"][:5]))
    draft_text = (run / "draft.md").read_text(encoding="utf-8")
    note_text = (run / "note.md").read_text(encoding="utf-8")
    markers, _, _ = analyse(data, draft_text, note_text)
    authorities = {a["source_id"]: a for a in data["authorities"]}
    used, adverse = {}, {}
    for is_adverse, source_id, pinpoint, position in markers:
        how = sentence_around(note_text, position)
        if is_adverse:
            adverse.setdefault(source_id, how)
        else:
            used.setdefault((source_id, collapse(pinpoint)), how)
    open_points = list(data["open_points"]) + [f"Research limitation: {item}" for item in data["research_limitations"]]
    return {"status": "proposal", "draft_text": draft_text, "drafting_note": rendered_note(data, note_text),
            "sources_used": [{"source_id": sid, "citation": authorities[sid]["citation"], "pinpoint": pin, "used_for": how}
                             for (sid, pin), how in used.items()],
            "adverse_addressed": [{"source_id": sid, "how": how} for sid, how in adverse.items()],
            "assumptions": list(data["assumptions"]), "open_points": open_points,
            "playbook_deviations": list(data["playbook_deviations"]),
            "check": {"status": "pass", "record": str(run.resolve())}}


class RefusedError(Exception):
    pass


def read_terms(path):
    """Known names and terms, one per line; an unreadable file is an error, so the screen fails closed."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    return [term for term in (" ".join(line.split("#", 1)[0].split()) for line in lines) if term]


def screen_fields(fields, terms):
    """Each finding names the field and category, never the matched text."""
    findings = []
    for field, text in fields.items():
        text = unicodedata.normalize("NFKC", str(text or ""))
        findings += [f"{field}: {label}" for label, pattern in IDENTIFIERS.items() if pattern.search(text)]
        for number, term in enumerate(terms, 1):
            words = r"\s+".join(map(re.escape, unicodedata.normalize("NFKC", term).split()))
            if re.search(rf"(?<!\w){words}(?!\w)", text, re.I):
                findings.append(f"{field}: matter term {number}")
    return findings


def cmd_capture(args):
    run, data = Path(args.run), load(args.run)
    result = current_check(run, data)
    if result["status"] != "pass":
        raise RefusedError("Only a draft whose check passed can be captured")
    date.fromisoformat(args.date)
    if not args.approved_by.strip() or not args.evidence.strip():
        raise RefusedError("Capture needs the approver's name and the evidence of their approval")
    if not args.consent.strip():
        raise RefusedError("Capture needs the owner's consent to keep this work for reuse; approval for the matter is not consent")
    terms = read_terms(args.matter_terms)
    library = Path(args.library)
    library.mkdir(parents=True, exist_ok=True)
    register = library / "clauses.jsonl"
    entries = [json.loads(line) for line in register.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if register.is_file() else []
    draft_sha = data["draft"]["sha256"]
    if any(entry["draft_sha256"] == draft_sha for entry in entries):
        raise RefusedError("This exact draft is already in the library")
    exported = cmd_export(argparse.Namespace(run=str(run)))
    findings = screen_fields({"topic": args.topic or data["request"], "request": data["request"],
                              "draft_text": exported["draft_text"], "drafting_note": exported["drafting_note"],
                              "research_ledger": json.dumps(data["research_ledger"])}, terms)
    if findings:
        raise RefusedError("Generalise the work before capture; the library would receive: " + "; ".join(findings))
    entry = {"entry_id": uuid.uuid4().hex, "captured_on": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "topic": args.topic or data["request"], "status": "approved-precedent", "designated_standard": False,
             "request": data["request"], "law_as_at": data["law_as_at"], "draft_text": exported["draft_text"],
             "drafting_note": exported["drafting_note"], "sources_used": exported["sources_used"],
             "adverse_addressed": exported["adverse_addressed"], "research_ledger": data["research_ledger"],
             "approval": {"actor": args.approved_by, "evidence": args.evidence, "date": args.date},
             "retention_consent": args.consent,
             "screen": {"status": "pass", "matter_terms": len(terms), "limit": SCREEN_LIMIT},
             "run_id": data["run_id"], "draft_sha256": draft_sha}
    with register.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"entry_id": entry["entry_id"], "library_location": str(register.resolve()), "status": "approved-precedent",
            "approval": entry["approval"], "draft_sha256": draft_sha, "law_as_at": data["law_as_at"]}


def parser():
    p = argparse.ArgumentParser(prog="drafting.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("init")
    s.add_argument("run")
    for name in ("--request", "--context", "--law-as-at", "--research"):
        s.add_argument(name, required=True)
    s.add_argument("--playbook")
    s.add_argument("--reviewer-comments")
    s.add_argument("--revises")
    s = sub.add_parser("check")
    s.add_argument("run")
    s.add_argument("--draft", required=True)
    s.add_argument("--note", required=True)
    for name in ("render", "export"):
        sub.add_parser(name).add_argument("run")
    s = sub.add_parser("capture")
    s.add_argument("library")
    s.add_argument("run")
    s.add_argument("--approved-by", required=True)
    s.add_argument("--evidence", required=True)
    s.add_argument("--date", required=True)
    s.add_argument("--consent", required=True, help="evidence that the owner agreed to keep this work for reuse")
    s.add_argument("--matter-terms", required=True, help="private file of the matter's names; may be empty")
    s.add_argument("--topic")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    handlers = {"init": cmd_init, "check": cmd_check, "render": cmd_render, "export": cmd_export, "capture": cmd_capture}
    try:
        result = handlers[args.command](args)
    except RefusedError as exc:
        print(json.dumps({"status": "refused", "error": str(exc)}))
        return 1
    except (UsageError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if args.command == "check" and result["status"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
