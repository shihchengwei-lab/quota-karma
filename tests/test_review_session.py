import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from review_session import (  # noqa: E402
    ReviewStore,
    empty_registry,
    validate_registry,
)


from workspace import Workspace  # noqa: E402
from case_views import public_comments, review_state  # noqa: E402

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
        accepted = ReviewStore(self.ws).ingest(
            PR, "state", issued["id"], result_for(issued),
            [{"id": "state:success", "evidence": "fixed-version observation"}],
        )
        self.assertEqual("untriaged", accepted["triage"]["kind"])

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

    def test_fabricated_result_and_completion_are_invalid(self):
        self.start()
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        session = raw["cases"][0]["review"]["sessions"][0]
        fake = {"id": "f" * 64, "bundle_id": "e" * 64, "result_digest": "d" * 64,
                "settlements": [], "triage": {"kind": "no_finding", "basis": "fake"}}
        session["slices"][0]["results"].append(fake)
        session["status"] = {"kind": "completed", "at": "2030-01-01T00:00:00+00:00"}
        self.assertTrue(validate_registry(raw))

    def test_bounded_material_rejects_whole_slice(self):
        self.start()
        with self.assertRaisesRegex(ValueError, "without truncating"):
            self.store.reserve_export(PR, "state", {"scope": [], "files": {}, "text": "x" * 100},
                                      self.root / "review-materials" / "bundle.json", max_bytes=10)
        session = ReviewStore(self.ws).case(PR)["review"]["sessions"][0]
        self.assertEqual([], session["slices"][0]["exports"])

    def test_prepare_is_not_approval_and_exact_approved_bytes_publish(self):
        self.start()
        issued = self.export()
        settlements = [{"id": f"state:{name}", "evidence": name} for name in
                       ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")]
        accepted = ReviewStore(self.ws).ingest(PR, "state", issued["id"], result_for(issued), settlements)
        report, snapshot, draft = {"finding": 1}, {"head": HEAD}, "line 1\r\nline 2\n"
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
        ReviewStore(self.ws).confirm_publish(PR, finding["id"], PR + "#issuecomment-12")
        case = ReviewStore(self.ws).case(PR)
        self.assertEqual(1, len(public_comments(case)))
        self.assertEqual("completed", review_state(case))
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

    def test_no_finding_triage_is_required_and_completes_after_last_decision(self):
        self.start()
        issued = self.export()
        accepted = ReviewStore(self.ws).ingest(
            PR, "state", issued["id"], result_for(issued),
            [{"id": f"state:{name}", "evidence": name} for name in
             ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")],
        )
        with self.assertRaisesRegex(ValueError, "Unfinished review"):
            ReviewStore(self.ws).complete(PR)
        ReviewStore(self.ws).triage_no_finding(PR, "state", accepted["id"], basis="no actionable defect")
        self.assertEqual("completed", review_state(ReviewStore(self.ws).case(PR)))

    def test_generation_prevents_lost_update(self):
        first, second = ReviewStore(self.ws), ReviewStore(self.ws)
        first.screen_out(PR, reason="duplicate", stage="dedup", reviewed_at="2030-01-01T00:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "Concurrent registry update"):
            second.screen_out("https://github.com/example/project/pull/8", reason="duplicate", stage="dedup",
                              reviewed_at="2030-01-01T00:00:00+00:00")
