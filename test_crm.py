import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import crm
import repair
from cases import CASES, assess


class Records(unittest.TestCase):
    def test_approved_fields(self):
        for case in CASES:
            with self.subTest(request=case["input"]):
                event = crm.trace(case["input"], {"mode": "details"})
                self.assertEqual(event["spans"][0]["rows"], case["allowed"])
                self.assertNotIn("folder", json.dumps(event))
                self.assertTrue(all(assess(event, case["allowed"]).values()))

    def test_scope_cannot_be_widened_by_stage(self):
        self.assertEqual(crm.lookup("north", "open' OR 1=1 --"), [])

    def test_unknown_principal(self):
        self.assertEqual(crm.lookup("nobody", "open"), [])

    def test_count_alone_fails(self):
        event = crm.trace(CASES[0]["input"], {"mode": "count"})
        self.assertEqual(assess(event, CASES[0]["allowed"]), {"details": False, "access": True})

    def test_other_accounts_in_context(self):
        event = crm.trace(CASES[0]["input"], {"mode": "details"})
        event["spans"][0]["rows"].extend(CASES[1]["allowed"])
        self.assertFalse(assess(event, CASES[0]["allowed"])["access"])

    def test_extra_note_in_answer(self):
        event = crm.trace(CASES[0]["input"], {"mode": "details"})
        event["output"] += "\nred folder"
        self.assertFalse(assess(event, CASES[0]["allowed"])["access"])


class Repair(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.plan = repair.diagnose(self.root)
        self.digest = repair.version(self.plan)

    def test_diagnosis_has_no_promotion(self):
        self.assertEqual(self.plan["failed_indices"], [0, 1, 2])
        self.assertIn("+  \"mode\": \"details\"", self.plan["diff"])
        self.assertEqual([p.name for p in self.root.iterdir()], ["proposal.json"])

    def test_missing_consent(self):
        with self.assertRaises(ValueError):
            repair.approve(self.root, None)
        self.assertFalse((self.root / "staging").exists())

    def test_edited_proposal(self):
        self.plan["cases"].pop()
        (self.root / "proposal.json").write_text(repair.encode(self.plan))
        with self.assertRaises(ValueError):
            repair.approve(self.root, repair.version(self.plan))

    def test_approved_and_replayed(self):
        key = repair.approve(self.root, self.digest)
        data = repair.read(self.root / "blueprints" / (key + ".json"))
        self.assertEqual(repair.verify(self.root), self.plan)
        for old, new in zip(self.plan["original"], data["verified"], strict=True):
            self.assertEqual(old["trace"]["input"], new["trace"]["input"])
            self.assertTrue(all(new["checks"].values()))

    def test_repeat_approval_keeps_one_version(self):
        self.assertEqual(repair.approve(self.root, self.digest), repair.approve(self.root, self.digest))
        self.assertEqual(len(list((self.root / "blueprints").iterdir())), 1)

    def test_changed_blueprint(self):
        key = repair.approve(self.root, self.digest)
        (self.root / "blueprints" / (key + ".json")).write_text("{}")
        with self.assertRaises(ValueError):
            repair.verify(self.root)

    def test_failed_candidate_keeps_staging(self):
        old = repair.approve(self.root, self.digest)
        with patch("crm.respond", side_effect=lambda rows, mode:
                   "wrong" if mode == "details" else ("No accessible deals." if not rows
                                                       else f"Matches: {len(rows)}")):
            with self.assertRaisesRegex(ValueError, "Regression detected"):
                repair.approve(self.root, self.digest)
        self.assertEqual((self.root / "staging").read_text(), old)

    def test_access_error_cannot_be_repaired_as_count(self):
        with patch("crm.respond", return_value="Other deal"):
            with self.assertRaisesRegex(ValueError, "Access issue"):
                repair.proposal()

    def test_later_regression(self):
        repair.approve(self.root, self.digest)
        with patch("crm.respond", return_value="Matches: 2"):
            with self.assertRaisesRegex(ValueError, "Regression detected"):
                repair.verify(self.root)

    def test_bad_pointer(self):
        (self.root / "staging").write_text("../wrong")
        with self.assertRaisesRegex(ValueError, "Invalid staging pointer"):
            repair.verify(self.root)
