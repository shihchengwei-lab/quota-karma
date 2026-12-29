"""Offline evidence revision, history and author-response checks."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_feedback import observation
from test_review_session import BASE, FILES, HEAD, PR, plan, result_for
from adoption import cooperation
from case_views import project_case
from pr_workflow import parser, run
from review_cases import check_views, initialize, statistics
from review_session import ReviewStore, load_registry, validate_registry
from shortlist import cooperation_history


class RevisionTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.ws = initialize(Path(scratch.name).resolve() / "private")
        self.cli = parser()
        self.n = 0
        self.start(HEAD)

    def start(self, head, *, leave_error=False):
        store = ReviewStore(self.ws)
        self.sid = store.start(PR, BASE, head, FILES, plan())["id"]
        names = [name for name in plan()["slices"][0]["boundaries"] if not (leave_error and name == "error")]
        self.rid = self.result(head, names)
        self.data = dict(observation(), pr_url=PR, head_commit=head, base_commit=BASE, security_basis="Row counts")

    def result(self, name, names):
        store = ReviewStore(self.ws)
        output = self.ws.path(f"review-materials/{name}.json")
        materials = {"scope": ["src/state.py"], "files": {"src/state.py": "x"}, "text": "Check rows"}
        bundle = store.reserve_export(PR, "state", materials, output)
        self.ws.create_json(output, {"materials": materials})
        issued = store.finalize_export(PR, "state", bundle["id"], output)
        checks = [{"id": "state:" + key, "evidence": key} for key in names]
        return store.ingest(PR, "state", issued["id"], result_for(issued), checks)["id"]

    def call(self, command, *args):
        return run(self.cli.parse_args(["--workspace", str(self.ws.root), command, PR, *args]))

    def record(self, report, *args):
        self.n += 1
        name = f"review-materials/observation-{self.n}.json"
        self.ws.create_json(name, report)
        return self.call("finding", "--slice", "state", "--result", self.rid, "--report", name,
                         "--obligation", "state:success", *args)

    def keep(self, record):
        self.call("dispose", "--finding", record["id"], "--disposition", "kept_private")

    def test_another_result_can_refine_the_same_problem_without_losing_either_source(self):
        self.start("d"*40, leave_error=True)
        first = self.record(self.data)
        old = ReviewStore(self.ws).active(PR)["slices"][0]["results"][0]
        other = self.result("error", ["error"])
        store = ReviewStore(self.ws)
        updated = store.add_finding(PR, "state", other, ["state:error"], channel="technical",
                                    report=dict(self.data, impact="The missing row also hides this error."),
                                    revises=first["id"], basis="The error explains the original missing row.")
        self.keep(updated)
        session = ReviewStore(self.ws).current(PR)
        results = session["slices"][0]["results"]
        self.assertEqual(old, results[0])
        self.assertEqual([updated["id"]], results[1]["triage"]["finding_ids"])
        self.assertEqual("completed", session["status"]["kind"])
        self.assertEqual(1, statistics(load_registry(self.ws))["technical_findings"])

    def test_repeat_revision_and_distinct_problem_have_different_semantics(self):
        initial = self.record(self.data)
        changed = dict(self.data, attribution="promised_fix", verification=dict(expected=1, result=0))
        saved = self.ws.registry.read_bytes()
        self.assertEqual(initial, self.record(self.data))
        for flags in ((), ("--distinct",), ("--revises", initial["id"]),
                      ("--revises", "unknown", "--basis", "Guess")):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.record(changed, *flags)
        self.assertEqual(saved, self.ws.registry.read_bytes())
        flags = ("--revises", initial["id"], "--basis", "Count the missing row directly.")
        second = self.record(changed, *flags)
        saved = self.ws.registry.read_bytes()
        self.assertEqual(second, self.record(changed, *flags))
        with self.assertRaisesRegex(ValueError, "current version"):
            self.record(self.data)
        with self.assertRaisesRegex(ValueError, "current version"):
            self.record(dict(changed, impact="Stale branch"), *flags)
        self.assertEqual(saved, self.ws.registry.read_bytes())

        # A trigger and its source alone cannot tell us whether two effects are the same.
        extra = self.record(dict(self.data, impact="The same query also changes ordering."),
                            "--distinct", "--basis", "Ordering still changes with the count fixed.")
        changed["verification"]["confirmation_basis"] = "Matched the control"
        third = self.record(changed, "--revises", second["id"], "--basis", "Independent control")
        self.assertEqual(initial["id"], third["lineage"]["root_id"])
        self.assertEqual(3, third["lineage"]["versions"])
        self.assertNotEqual(extra["lineage"]["root_id"], third["lineage"]["root_id"])
        self.assertEqual(2, len(self.call("status")["current_findings"]))
        self.keep(third)
        self.keep(extra)
        data = load_registry(self.ws)
        stats = statistics(data)
        self.assertEqual((2, 1, 1, 0), tuple(stats[k] for k in
                         ("technical_findings", "confirmed_observations", "included", "commented")))
        self.assertEqual([], check_views(self.ws, data))
        session = data["cases"][0]["review"]["sessions"][0]
        self.assertEqual(4, len(session["findings"]))
        self.assertEqual(initial["evidence"], session["findings"][0]["evidence"])
        self.assertEqual("completed", session["status"]["kind"])
        self.assertEqual(2, len(session["finding_revisions"]))
        self.assertIn("Technical findings: 2 (1 confirmed)", self.ws.path("PR-review-no-comment.md").read_text())
        self.assertEqual("2.5", data["workflow_version"])
        self.assertTrue(validate_registry(dict(data, workflow_version="2.4")))
        for key, value in (("previous", extra["id"]), ("previous_session", "other"), ("basis", "Changed")):
            damaged = deepcopy(data)
            damaged["cases"][0]["review"]["sessions"][0]["finding_revisions"][0][key] = value
            self.assertTrue(validate_registry(damaged))

    def test_history_link_is_explicit_idempotent_and_local_to_one_pr(self):
        first = self.record(self.data)
        next_version = self.record(dict(self.data, attribution_basis="Updated"), "--distinct", "--basis", "Initial split")
        self.keep(first)
        self.keep(next_version)
        raw = load_registry(self.ws)
        raw["workflow_version"] = "2.4"
        self.ws.registry.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(2, statistics(load_registry(self.ws))["technical_findings"])
        store = ReviewStore(self.ws)
        saved = self.ws.registry.read_bytes()
        for a, b in [(first, first), (next_version, first), ({"id": "unknown"}, next_version)]:
            with self.assertRaises(ValueError):
                store.link_revision(PR, self.sid, a["id"], b["id"], "Compare")
        self.assertEqual(saved, self.ws.registry.read_bytes())
        args = (PR, self.sid, first["id"], next_version["id"], "Correct the split after tracing the result")
        record = store.link_revision(*args)
        saved = self.ws.registry.read_bytes()
        self.assertEqual(record, ReviewStore(self.ws).link_revision(*args))
        self.assertEqual(saved, self.ws.registry.read_bytes())
        data = load_registry(self.ws)
        self.assertEqual("2.5", data["workflow_version"])
        self.assertEqual(1, statistics(data)["technical_findings"])
        old, new = [d["cases"][0]["review"]["sessions"][0] for d in (raw, data)]
        self.assertEqual(old, {k: v for k, v in new.items() if k != "finding_revisions"})

    def test_cross_session_revision_keeps_sources_and_groups_responses_by_root(self):
        sid = self.sid
        first = self.record(dict(self.data, verification=dict(expected=[1], result=[], confirmation_basis="control")))
        self.keep(first)
        old = ReviewStore(self.ws).current(PR)
        self.start("c" * 40)
        with self.assertRaisesRegex(ValueError, "Inspect status"):
            self.record(self.data)
        with self.assertRaises(ValueError):
            self.record(self.data, "--revises", first["id"], "--basis", "Missing source session")
        second = self.record(self.data, "--revises", first["id"], "--previous-session", sid,
                             "--basis", "Same writer and filter on the next revision")
        extra = self.record(dict(self.data, trigger="Other operation"), "--distinct", "--basis", "Independent")
        self.keep(second)
        self.keep(extra)
        case = ReviewStore(self.ws).case(PR)
        self.assertEqual(old, case["review"]["sessions"][0])
        self.assertEqual((2, 0), tuple(project_case(case)[k] for k in ("technical_findings", "confirmed_observations")))
        self.assertEqual(sid, second["lineage"]["root_session"])
        self.assertEqual(2, second["lineage"]["versions"])
        now = datetime.now(timezone.utc)

        def response(session, finding, result):
            return dict(url=PR, at=now.isoformat(), mode="review", result=result,
                        session_id=session, finding_id=finding["id"])

        events = [response(sid, first, "reproduced"), response(self.sid, second, "fixed"),
                  response(self.sid, extra, "reproduced")]
        report = cooperation(cooperation_history([case], events + events, now), "review", "example/project", now)
        self.assertEqual("positive", report["partnership"])
        self.assertEqual(1, report["cooperation"]["adopted"])
        self.assertEqual(0, report["cooperation"]["reproduced_only"])
        self.assertEqual(1, report["finding_outcomes"]["adopted"])
        self.assertEqual(1, report["finding_outcomes"]["reproduced_only"])
        with self.assertRaisesRegex(ValueError, "scoped response"):
            cooperation_history([case], [response(self.sid, first, "fixed")], now)
        future = dict(response(self.sid, first, "fixed"), at=(now+timedelta(days=1)).isoformat())
        self.assertEqual([], cooperation_history([case], [future], now))

    def test_cross_session_link_preserves_the_earlier_public_comment(self):
        sid = self.sid
        first = self.record(self.data)
        ReviewStore(self.ws).record_manual_comment(
            PR, PR+"#issuecomment-10", author="reader", body_digest="a"*64, discussion_digest="b"*64,
            finding_ids=[first["id"]], close=True)
        original = ReviewStore(self.ws).current(PR)
        self.start("d"*40)
        second = self.record(self.data, "--revises", first["id"], "--previous-session", sid,
                             "--basis", "Same filter on the updated head")
        self.keep(second)
        latest = ReviewStore(self.ws).case(PR)
        self.assertEqual(original, latest["review"]["sessions"][0])
        self.assertEqual(1, project_case(latest)["technical_findings"])
        self.assertEqual(1, statistics(load_registry(self.ws))["commented"])
        self.assertEqual(1, len(project_case(latest)["public_comments"]))
