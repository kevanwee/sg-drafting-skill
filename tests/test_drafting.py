"""The drafting check accepts only drafts grounded in the supplied research, and capture needs an approval."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "singapore-clause-drafting" / "scripts" / "drafting.py"
RESEARCH = {
    "coverage": "researched", "memo": "SYNTHETIC research memo.",
    "limitations": ["Synthetic fixture; no real authority was read."],
    "ledger": {"status": "pass-with-limits", "run_id": "0" * 32, "location": "runs/synthetic-research"},
    "authorities": [
        {"source_id": "S1", "kind": "case", "role": "supporting", "citation": "SYNTHETIC Supplier v FIXTURE Buyer",
         "locator": "Fixture", "pinpoint": "[40]-[42]", "proposition": "Synthetic proposition one.",
         "assessment": "supported", "identity_verified": True, "full_text_reviewed": True,
         "treatment": {"status": "public-search-limited", "note": "Fixture."}},
        {"source_id": "S2", "kind": "case", "role": "adverse", "citation": "SYNTHETIC Contra v FIXTURE",
         "locator": "Fixture", "pinpoint": "[12]", "proposition": "Synthetic contrary proposition.",
         "assessment": "qualified", "identity_verified": True, "full_text_reviewed": True,
         "treatment": {"status": "public-search-limited", "note": "Fixture."}},
        {"source_id": "S3", "kind": "legislation", "role": "context", "citation": "Sale of Goods Act 1979, s 55",
         "locator": "Fixture", "version": "Synthetic version", "pinpoint": "s 55", "proposition": "Synthetic statutory proposition.",
         "assessment": "supported", "identity_verified": True, "full_text_reviewed": True,
         "treatment": {"status": "not-applicable", "note": ""}},
    ],
}
DRAFT = ("SYNTHETIC CLAUSE 20. Entire agreement. This Agreement is the entire agreement between the parties. "
         "To the extent permitted by law, terms implied by the Sale of Goods Act 1979 are excluded.\n")
NOTE = ("The clause follows the approach in [[S1 at [40]-[42]]]. A court may still imply terms in some cases; "
        "see the contrary reasoning in [[adverse S2 at [12]]]. Statutory implied terms are addressed by "
        "reference to [[S3 at s 55]].\n")


class DraftingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.run_dir = self.base / "run"
        (self.base / "research.json").write_text(json.dumps(RESEARCH), encoding="utf-8")
        self.call("init", self.run_dir, "--request", "Entire agreement clause excluding implied terms",
                  "--context", "SYNTHETIC supply agreement", "--law-as-at", "2026-10-20", "--research", self.base / "research.json")

    def call(self, *args, expect=0):
        process = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
        self.assertEqual(process.returncode, expect, process.stdout + process.stderr)
        return json.loads(process.stdout)

    def check(self, draft=DRAFT, note=NOTE, expect=0):
        (self.base / "draft.md").write_text(draft, encoding="utf-8")
        (self.base / "note.md").write_text(note, encoding="utf-8")
        return self.call("check", self.run_dir, "--draft", self.base / "draft.md", "--note", self.base / "note.md", expect=expect)

    def errors(self, **changes):
        return " ".join(self.check(expect=1, **changes)["errors"])

    def test_grounded_draft_passes_and_exports(self):
        self.assertEqual(self.check()["status"], "pass")
        exported = self.call("export", self.run_dir)
        self.assertEqual(exported["status"], "proposal")
        self.assertIn("SYNTHETIC Supplier v FIXTURE Buyer at [40]-[42]", exported["drafting_note"])
        self.assertEqual([s["source_id"] for s in exported["sources_used"]], ["S1", "S3"])
        self.assertEqual(exported["adverse_addressed"][0]["source_id"], "S2")
        self.assertIn("Research limitation: Synthetic fixture; no real authority was read.", exported["open_points"])

    def test_legislation_not_in_the_research_is_refused(self):
        draft = DRAFT.replace("Sale of Goods Act 1979", "Supply of Goods Act")
        self.assertIn("names legislation 'Supply of Goods Act' that is not in the supplied research", self.errors(draft=draft))

    def test_other_ways_of_naming_unsourced_law_are_refused(self):
        for text in ("See [1893] 1 Ch 256.", "See [2020] EWCA Civ 5.", "See [2015] UKSC 67.", "See (1854) 9 Exch 341.",
                     "See [2009] 3 SLR(R) 332.", "See [1980] Ch 1."):
            with self.subTest(text):
                self.assertIn("unsourced case citation", self.errors(note=NOTE + text))
        for text in ("As held in Fixture Alpha v Fixture Beta, terms may be implied.", "See Alpha v. Beta."):
            with self.subTest(text):
                self.assertIn("names a case", self.errors(note=NOTE + text))
        for text in ("UCTA applies.", "This follows the PDPA.", "See s 3 of the XYZA.", "See XYZA s 3.",
                     "See the Rules of Court 2021.", "See the Penal Code.", "See the Fixture Safety Regulations 2019."):
            with self.subTest(text):
                self.assertIn("names legislation", self.errors(note=NOTE + text))

    def test_researched_law_and_ordinary_contract_terms_are_not_refused(self):
        for text in ("SYNTHETIC Supplier v FIXTURE Buyer is applied.", "SOGA s 55 allows this.", "See s 55 of the SOGA.",
                     "This Agreement [2026] is between the NDA parties.", "Clause 5 prevails.",
                     "The Sale of Goods Act 1979 and the Sale of Goods Act differ."):
            with self.subTest(text):
                self.assertEqual(self.check(note=NOTE + text)["status"], "pass")
        result = self.check(draft=DRAFT + "The Supplier shall follow the Site Rules and the Code of Conduct.\n")
        self.assertEqual(result["status"], "pass")
        self.assertIn("draft uses 'Site Rules'", " ".join(result["warnings"]))

    def test_unsourced_case_citation_and_wrong_pinpoint_are_refused(self):
        joined = self.errors(note=NOTE.replace("[[S1 at [40]-[42]]]", "[2013] SGCA 43 at [101]"))
        self.assertIn("unsourced case citation '[2013] SGCA 43'", joined)
        self.assertIn("at '[41]'; the research records '[40]-[42]'", self.errors(note=NOTE.replace("[[S1 at [40]-[42]]]", "[[S1 at [41]]]")))

    def test_adverse_authority_must_be_addressed_and_not_relied_on(self):
        self.assertIn("adverse authority S2", self.errors(note=NOTE.replace("[[adverse S2 at [12]]]", "other cases")))
        self.assertIn("S2 is an adverse authority", self.errors(note=NOTE.replace("[[adverse S2 at [12]]]", "[[S2 at [12]]]")))

    def test_unknown_source_is_refused(self):
        self.assertIn("S9, which is not in the supplied research", self.errors(note=NOTE + "Also [[S9 at [1]]].\n"))

    def test_failed_or_stale_check_blocks_export_and_capture(self):
        self.check(note=NOTE.replace("[[S1 at [40]-[42]]]", "[[S1 at [41]]]"), expect=1)
        self.assertEqual(self.call("export", self.run_dir, expect=1)["status"], "refused")
        self.check()
        (self.run_dir / "draft.md").write_text(DRAFT + "Edited after the check.\n", encoding="utf-8")
        self.assertIn("changed after the last check", self.call("export", self.run_dir, expect=2)["error"])

    def capture(self, library, *extra, approver="Synthetic Partner", consent="Fixture: owner agreed to reuse",
                terms="# Synthetic matter\nAcme Widgets Pte Ltd\n", expect=0):
        (self.base / "terms.txt").write_text(terms, encoding="utf-8")
        return self.call("capture", library, self.run_dir, "--approved-by", approver, "--evidence", "Fixture approval only",
                         "--date", "2026-10-20", "--consent", consent, "--matter-terms", self.base / "terms.txt",
                         *extra, expect=expect)

    def test_capture_needs_approval_and_refuses_duplicates(self):
        self.check()
        library = self.base / "library"
        captured = self.capture(library)
        self.assertEqual(captured["status"], "approved-precedent")
        entry = json.loads((library / "clauses.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertFalse(entry["designated_standard"])
        self.assertEqual(entry["approval"]["actor"], "Synthetic Partner")
        self.assertEqual(entry["research_ledger"]["run_id"], "0" * 32)
        self.assertEqual((entry["retention_consent"], entry["screen"]["matter_terms"]), ("Fixture: owner agreed to reuse", 1))
        self.assertIn("already in the library", self.capture(library, expect=1)["error"])
        self.assertIn("approver", self.capture(self.base / "other", approver=" ", expect=1)["error"])
        self.assertIn("not consent", self.capture(self.base / "other", consent=" ", expect=1)["error"])

    def test_capture_refuses_matter_details_without_echoing_them(self):
        self.check(draft=DRAFT.replace("between the parties", "between ACME  widgets pte ltd and the Buyer"))
        refused = self.capture(self.base / "library", expect=1)
        self.assertIn("draft_text: matter term 1", refused["error"])
        self.assertNotIn("acme", refused["error"].lower())
        self.check(draft=DRAFT + "Notices to legal@example.com.\n")
        self.assertIn("draft_text: email address", self.capture(self.base / "library", expect=1)["error"])
        self.check()
        topic = self.capture(self.base / "library", "--topic", "Acme Widgets Pte Ltd supply", expect=1)
        self.assertIn("topic: matter term 1", topic["error"])
        (self.base / "terms.txt").unlink()
        missing = self.call("capture", self.base / "library", self.run_dir, "--approved-by", "P", "--evidence", "E",
                            "--date", "2026-10-20", "--consent", "C", "--matter-terms", self.base / "terms.txt", expect=2)
        self.assertEqual(missing["status"], "error")  # an unreadable terms file fails closed
        self.assertFalse((self.base / "library" / "clauses.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
