import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from review_session import (  # noqa: E402
    ReviewStore,
    empty_registry,
    validate_registry,
)


from workspace import Workspace  # noqa: E402
from case_views import public_comments, review_state  # noqa: E402
from review_registry import active_session  # noqa: E402

PR = "https://github.com/example/project/pull/7"
BASE = "a" * 40
HEAD = "b" * 40
FILES = [{"path": "src/state.py", "status": "modified"},
         {"path": "tests/test_state.py", "status": "modified"}]


def plan(paths=None):
    return {"slices": [{
        "id": "state",
        "paths": paths or [item["path"] for item in FILES],
        "dependencies": [],
        "boundaries": {
            name: {"decision": "required", "basis": f"verify {name}"}
            for name in ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")
        },
    }]}


def result_for(export):
    return {"status": "completed", "snapshot": {"materials_sha256": export["materials_sha256"]},
            "answer": "checked"}


class ReviewSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Workspace.initialize(Path(self.temp.name), empty_registry())
        self.root = self.ws.root
        self.path = self.ws.registry
        self.store = ReviewStore(self.ws)

    def tearDown(self):
        self.temp.cleanup()

    def start(self, value=None):
        return self.store.start(PR, BASE, HEAD, FILES, value or plan())

    def export(self, slice_id="state", materials=None, name="bundle.json"):
        materials = materials or {"scope": ["src/state.py"], "files": {"src/state.py": "x"}, "text": "x"}
        output = self.root / "review-materials" / name
        item = self.store.reserve_export(PR, slice_id, materials, output)
        output.write_text(json.dumps({"materials": materials}), encoding="utf-8")
        return ReviewStore(self.ws).finalize_export(PR, slice_id, item["id"], output)

    def test_readers_do_not_load_the_case_writer_or_runner(self):
        # Other tests have already imported the writer in this interpreter.
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
import review_identity
assert "workspace" not in sys.modules
import candidate_pages, compact_output, feedback, github_pr, issue_publication
import migration, project_evidence, releases, selection_handoff, shortlist
for module in ("review_session", "review_execution", "arc9_bridge"):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", probe,
                        str(Path(__file__).resolve().parents[1] / "scripts")], check=True)

    def test_reader_is_detached_and_repeat_export_does_not_commit(self):
        with patch.object(self.ws, "read_json") as read:
            with self.assertRaisesRegex(ValueError, "Invalid GitHub PR URL"):
                active_session(self.ws, "not a PR")
            read.assert_not_called()
        self.assertIsNone(active_session(self.ws, PR, optional=True))
        self.start()
        snapshot = active_session(self.ws, PR)
        self.assertEqual(self.store.active(PR), snapshot)
        snapshot["slices"].clear()
        self.assertEqual(self.store.active(PR), active_session(self.ws, PR))
        path = self.root / "review-materials" / "bundle.json"
        materials = {"scope": ["src/state.py"], "files": {"src/state.py": "x"}, "text": "one"}
        with patch.object(self.store, "save", wraps=self.store.save) as save:
            first = self.store.reserve_export(PR, "state", materials, path)
            generation = self.store.generation
            second = self.store.reserve_export(PR, "state", materials, path)
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(generation, self.store.generation)
            save.assert_called_once()
        self.assertEqual(self.store.active(PR), active_session(self.ws, PR))
        self.store.user_stop(PR, reason="pause")
        self.assertIsNone(active_session(self.ws, PR, optional=True))
        with self.assertRaisesRegex(ValueError, "active review"):
            active_session(self.ws, PR)

    def test_planning_reads_active_review_and_drops_stopped_work(self):
        from planning import commitments

        self.start()
        self.assertEqual(commitments(self.store.data["cases"], [])["owed"][0]["url"], PR)
        self.store.user_stop(PR, reason="No remaining work")
        self.assertFalse(commitments(self.store.data["cases"], [])["owed"])
        sid = self.store.current(PR)["id"]
        for n in (1, 2):
            result = self.store.resume(PR, sid, BASE, HEAD, FILES)
            self.assertEqual(0, result["calls_used"])
            self.assertEqual(len(self.store.active(PR)["resumptions"]), n)
            self.assertEqual([PR], [c["url"] for c in commitments(self.store.data["cases"], [])["owed"]])
            self.store.user_stop(PR, reason="Pause again")

    def test_inventory_gap_and_same_identity_different_plan_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Missing changed paths"):
            self.store.start(PR, BASE, HEAD, FILES, plan(["src/state.py"]))
        self.start()
        changed = plan()
        changed["slices"][0]["boundaries"]["ordering"]["basis"] = "different"
        with self.assertRaisesRegex(ValueError, "different plan"):
            self.store.start(PR, BASE, HEAD, FILES, changed)

    def test_failed_export_cannot_ingest_and_same_input_retry_is_new_attempt(self):
        self.start()
        materials = {"scope": ["src/state.py"], "files": {"src/state.py": "x"}, "text": "x"}
        output = self.root / "review-materials" / "bundle.json"
        first = self.store.reserve_export(PR, "state", materials, output)
        ReviewStore(self.ws).abort_export(PR, "state", first["id"], "disk full")
        with self.assertRaisesRegex(ValueError, "issued bundle"):
            ReviewStore(self.ws).ingest(PR, "state", first["id"], result_for(first),
                                          [{"id": "state:success", "evidence": "fake"}])
        second_store = ReviewStore(self.ws)
        second = second_store.reserve_export(PR, "state", materials, output)
        self.assertNotEqual(first["id"], second["id"])
        output.write_text(json.dumps({"materials": materials}), encoding="utf-8")
        issued = ReviewStore(self.ws).finalize_export(PR, "state", second["id"], output)
        damaged = json.loads(self.path.read_bytes())
        part = damaged["cases"][0]["review"]["sessions"][0]["slices"][0]
        part["exports"][-1]["state"]["result_id"] = "a" * 64
        self.assertTrue(validate_registry(damaged))
        accepted = ReviewStore(self.ws).ingest(
            PR, "state", issued["id"], result_for(issued),
            [{"id": "state:success", "evidence": "fixed-version observation"}],
        )

        # A consumed export may not survive after its only result disappears.
        damaged = json.loads(self.path.read_bytes())
        part = damaged["cases"][0]["review"]["sessions"][0]["slices"][0]
        part["results"].clear()
        part["obligations"][0]["state"] = {"kind": "pending"}
        self.assertTrue(validate_registry(damaged))

        repeated = ReviewStore(self.ws).finalize_export(PR, "state", issued["id"], output)
        self.assertEqual("consumed", repeated["state"]["kind"])
        self.assertEqual(accepted["id"], repeated["state"]["result_id"])

    def test_finalize_rejects_output_that_differs_from_reserved_materials(self):
        self.start()
        output = self.root / "review-materials" / "bundle.json"
        reserved = self.store.reserve_export(
            PR, "state", {"scope": ["src/state.py"], "files": {}, "text": "reserved"}, output
        )
        output.write_text(json.dumps({"materials": {
            "scope": ["src/state.py"], "files": {}, "text": "substituted"
        }}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs from reservation"):
            ReviewStore(self.ws).finalize_export(PR, "state", reserved["id"], output)
        current = ReviewStore(self.ws).case(PR)["review"]["sessions"][0]
        self.assertEqual("pending_export", current["slices"][0]["exports"][0]["state"]["kind"])

    def test_same_session_other_slice_bundle_cannot_settle(self):
        boundaries = {name: {"decision": "required", "basis": name} for name in
                      ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")}
        split = {"slices": [
            {"id": "source", "paths": ["src/state.py"], "boundaries": boundaries},
            {"id": "tests", "paths": ["tests/test_state.py"], "boundaries": boundaries},
        ]}
        self.start(split)
        issued = self.export("source", {"scope": ["src/state.py"], "files": {}, "text": "same"})
        with self.assertRaisesRegex(ValueError, "issued bundle"):
            ReviewStore(self.ws).ingest(PR, "tests", issued["id"], result_for(issued),
                                          [{"id": "tests:success", "evidence": "wrong"}])

    def test_later_slice_rejection_preserves_the_entire_plan(self):
        original = plan([FILES[0]["path"]])
        other = plan([FILES[1]["path"]])["slices"][0]
        other["id"] = "tests"
        original["slices"].append(other)
        self.start(original)
        self.export("tests")
        store = ReviewStore(self.ws)
        before = store.data
        revised = deepcopy(original)
        for part in revised["slices"]:
            part["boundaries"]["success"]["basis"] = "new evidence"
        with self.assertRaisesRegex(ValueError, "tests has issued materials"):
            store.revise_plan(PR, revised)
        self.assertEqual(before, store.data)
        self.assertEqual(before, ReviewStore(self.ws).data)
        revised["slices"][1] = other
        self.assertEqual([{"slice_id": "state", "revision": 2}], store.revise_plan(PR, revised)["changed"])

    def test_plan_revision_changes_only_unissued_slice_and_keeps_versions(self):
        categories = ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")
        def boundaries(label):
            return {name: {"decision": "required", "basis": f"{label}-{name}"}
                    for name in categories}
        original = {"slices": [
            {"id": "source", "paths": ["src/state.py"], "dependencies": [],
             "boundaries": boundaries("source")},
            {"id": "tests", "paths": ["tests/test_state.py"], "dependencies": [],
             "boundaries": boundaries("tests")},
        ]}
        self.start(original)
        self.export("source", {"scope": ["src/state.py"], "files": {}, "text": "issued"})
        revised = deepcopy(original)
        revised["slices"][1]["dependencies"] = [{"path": "src/owner.py", "role": "state owner"}]
        result = ReviewStore(self.ws).revise_plan(PR, revised)
        self.assertEqual([{"slice_id": "tests", "revision": 2}], result["changed"])
        current = ReviewStore(self.ws).case(PR)
        tests_slice = next(item for item in current["review"]["sessions"][0]["slices"]
                           if item["id"] == "tests")
        self.assertEqual([1, 2], [item["revision"] for item in tests_slice["versions"]])
        forbidden = deepcopy(revised)
        forbidden["slices"][0]["boundaries"]["error"]["basis"] = "changed after issuance"
        with self.assertRaisesRegex(ValueError, "has issued materials"):
            ReviewStore(self.ws).revise_plan(PR, forbidden)

    def test_bounded_material_rejects_whole_slice(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "without truncating"):
            self.store.reserve_export(PR, "state", {"scope": [], "files": {}, "text": "x" * 100},
                                      self.root / "review-materials" / "bundle.json", max_bytes=10)
        session = ReviewStore(self.ws).case(PR)["review"]["sessions"][0]
        self.assertEqual([], session["slices"][0]["exports"])

    def test_prepare_is_not_approval_and_exact_approved_bytes_publish(self):
        self.check_publication(stop=False)

    def test_stopped_publication_still_needs_reconciliation(self):
        self.check_publication(stop=True)

    def check_publication(self, stop):
        from planning import commitments

        self.start()
        issued = self.export()
        settlements = [{"id": f"state:{name}", "evidence": name} for name in
                       ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")]
        accepted = ReviewStore(self.ws).ingest(PR, "state", issued["id"], result_for(issued), settlements)
        report, snapshot = {"finding": 1}, {"head": HEAD}
        draft = "line 1\nline 2\n\n*AI-assisted review and testing.*"
        finding = ReviewStore(self.ws).add_finding(
            PR, "state", accepted["id"], ["state:error"], report=report, channel="public"
        )
        artifact = ReviewStore(self.ws).prepare(
            PR, finding["id"], report=report, draft=draft, snapshot=snapshot, replay={"verified": True}
        )
        with self.assertRaisesRegex(ValueError, "Missing explicit approval"):
            ReviewStore(self.ws).begin_publish(PR, finding["id"], snapshot=snapshot, author="reviewer")
        ReviewStore(self.ws).approve_prepared(
            PR, finding["id"], artifact["id"],
            user_event={"kind": "explicit_user_instruction", "reference": "chat-turn-1"},
        )
        with self.assertRaisesRegex(ValueError, "PR changed"):
            ReviewStore(self.ws).begin_publish(PR, finding["id"], snapshot={"head": "c" * 40},
                                                 author="reviewer")
        ReviewStore(self.ws).begin_publish(PR, finding["id"], snapshot=snapshot, author="reviewer")
        if stop:
            ReviewStore(self.ws).user_stop(PR, reason="Stop after interruption")
            owed = commitments(ReviewStore(self.ws).data["cases"], [])["owed"]
            self.assertIn("Reconcile", owed[0]["task"])
        ReviewStore(self.ws).confirm_publish(PR, finding["id"], PR + "#issuecomment-12")
        case = ReviewStore(self.ws).case(PR)
        self.assertFalse(commitments([case], [])["owed"])
        self.assertEqual(1, len(public_comments(case)))
        self.assertEqual("user_stopped" if stop else "completed", review_state(case))
        published = case["review"]["sessions"][0]["findings"][0]["state"]
        self.assertEqual(draft, published["artifact"]["draft"])

    def test_private_finding_never_enters_public_states(self):
        self.start()
        issued = self.export()
        accepted = ReviewStore(self.ws).ingest(
            PR, "state", issued["id"], result_for(issued),
            [{"id": "state:error", "evidence": "reproduced"}],
        )
        with self.assertRaisesRegex(ValueError, "official private reporting"):
            ReviewStore(self.ws).add_finding(
                PR, "state", accepted["id"], ["state:error"], report={}, channel="private_security"
            )

    def test_completion_and_reload_require_consistent_evidence(self):
        self.start()
        issued = self.export()
        store = ReviewStore(self.ws)
        accepted = store.ingest(PR, "state", issued["id"], result_for(issued), [
            {"id": f"state:{name}", "evidence": name} for name in plan()["slices"][0]["boundaries"]
        ])
        with self.assertRaisesRegex(ValueError, "Unfinished review"):
            store.complete(PR)
        store.triage_no_finding(PR, "state", accepted["id"], basis="no actionable defect")
        saved = self.path.read_bytes()
        self.assertEqual("completed", review_state(ReviewStore(self.ws).case(PR)))
        # Views cannot change the stored decision, even if the caller edits a nested list.
        view = store.current(PR)
        view["slices"][0]["obligations"].clear()
        view["status"]["kind"] = "reviewing"
        self.assertEqual(json.loads(saved)["cases"][0]["review"]["sessions"][0], store.current(PR))
        # Each mutation starts from a valid snapshot and breaks one boundary.
        for label, corrupt in {
            "settlements": lambda part: part["results"][0]["settlements"].clear(),
            "evidence": lambda part: part["obligations"][0]["state"].pop("evidence"),
            "digest": lambda part: part["results"][0].update(result_digest="0" * 64),
            "bundle": lambda part: part["exports"].clear(),
            "plan coverage": lambda part: part["obligations"].pop(),
            "pending result": lambda part: part["results"][0].update(triage={"kind": "untriaged"}),
        }.items():
            with self.subTest(label=label):
                raw = json.loads(saved)
                part = raw["cases"][0]["review"]["sessions"][0]["slices"][0]
                corrupt(part)
                self.path.write_text(json.dumps(raw), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid registry"):
                    ReviewStore(self.ws)

    def test_exempt_checks_do_not_replace_independent_review(self):
        exempt = plan()
        for item in exempt["slices"][0]["boundaries"].values():
            item["decision"] = "not_applicable"
        self.start(exempt)
        with self.assertRaisesRegex(ValueError, "Unfinished review"):
            self.store.complete(PR)
        premature = self.store.data
        premature["cases"][0]["review"]["sessions"][0]["status"] = {
            "kind": "completed", "at": "2030-01-01T00:00:00+00:00"}
        self.assertTrue(validate_registry(premature))
        issued = self.export()
        store = ReviewStore(self.ws)
        result = store.ingest(PR, "state", issued["id"], result_for(issued), [])
        store.triage_no_finding(PR, "state", result["id"], basis="Reviewed the documentation")
        self.assertEqual("completed", review_state(ReviewStore(self.ws).case(PR)))

    def test_new_revision_keeps_only_the_previous_sessions_stop(self):
        self.start()
        stopped = self.store.user_stop(PR, reason="pause")
        self.store.start(PR, BASE, "c" * 40, FILES, plan())
        case = ReviewStore(self.ws).case(PR)
        self.assertNotIn("stop", case)
        self.assertEqual(stopped, case["review"]["sessions"][0])
        self.assertEqual("active", review_state(case))

    def test_generation_prevents_lost_update(self):
        first, second = ReviewStore(self.ws), ReviewStore(self.ws)
        first.screen_out(PR, reason="duplicate", stage="dedup", reviewed_at="2030-01-01T00:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "Concurrent registry update"):
            second.screen_out("https://github.com/example/project/pull/8", reason="duplicate", stage="dedup",
                              reviewed_at="2030-01-01T00:00:00+00:00")
