"""Offline decision examples. No personal ledger or live GitHub access."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from planning import issue_demand, plan
from adoption import instant
from pr_workflow import parser, run
from review_cases import initialize

REPO = "https://github.com/example/project/"
NEW = REPO + "issues/99"
POLICY = dict(review="allowed", comment="allowed", compatibility="compatible",
              source="CONTRIBUTING.md", basis="AI assistance allowed throughout.")
ASSESSMENT = dict(issue=NEW, policy=dict(POLICY, submit="allowed"))


class PlanningTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.ws = initialize(Path(scratch.name).resolve() / "private")
        self.cli = parser()
        self.ws.create_json("issue.json", ASSESSMENT)
        self.ws.create_json("pr.json", dict(pr=REPO + "pull/99", policy=POLICY))

    def args(self, *flags):
        return self.cli.parse_args(["--workspace", str(self.ws.root), "plan", *flags])

    def proposal(self, **changes):
        args = self.args("--candidate", NEW, "--capacity", "available", "--project", "clear",
                         "--impact", "material", "--cost", "check",
                         "--benefit", "Verify a release on a missing platform", "--simplest", "Install wheel")
        vars(args).update(changes)
        if "policy" not in changes:
            args.policy = Path("pr.json" if "/pull/" in args.candidate else "issue.json")
        return args

    def test_demand_window_and_evidence_quality(self):
        now = instant("2026-12-30T00:00:00Z")
        old = "2025-12-30T00:00:00Z"
        signal = dict(kind="user_impact", author={"login": "reader", "__typename": "User"},
                      createdAt="2025-12-30T00:00:01Z", url=NEW+"#issuecomment-2",
                      basis="Downstream exports still lose rows")
        def decision(**change):
            data = dict(createdAt=old, signals=[dict(signal, **change)])
            return issue_demand(dict(demand=data), 365, now)[0]
        self.assertEqual(decision(), "consider")
        for change in [dict(basis=" "), dict(url=""), dict(author={}), dict(createdAt="undated")]:
            with self.subTest(change=change):
                self.assertEqual(decision(**change), "clarify")
        for change in [dict(kind="technical_gap"), dict(kind="volunteer"),
                       dict(createdAt=old), dict(createdAt="2027-01-01T00:00:00Z"),
                       dict(author={"login":"triage", "__typename":"Bot"}),
                       dict(author={"login":"test-bot", "__typename":"User"})]:
            with self.subTest(change=change):
                self.assertEqual(decision(**change), "skip")
        self.assertEqual(issue_demand({}, 365, now, signal["createdAt"])[0], "consider")
        mismatch = dict(demand=dict(createdAt=signal["createdAt"]))
        self.assertEqual(issue_demand(mismatch, 365, now, old)[0], "clarify")

    def test_direct_plan_uses_strategy_and_keeps_prior_requests(self):
        self.ws.create_json("commitments.json", [])
        self.ws.strategy.write_text('```adoption\n{"demand_days":365}\n```\n', encoding="utf8")
        self.assertEqual(run(self.proposal())["decision"], "clarify")
        self.ws.create_json("old", dict(ASSESSMENT, demand=dict(createdAt="2001-01-01T00:00:00Z", signals=[])))
        self.assertEqual(run(self.proposal(policy="old"))["decision"], "skip")
        self.assertEqual(run(self.proposal(candidate=REPO+"pull/99"))["decision"], "consider")
        task = dict(url=NEW, state="requested", task="Answer the existing question")
        self.assertEqual(plan([], [task], self.proposal(), demand_days=365)["decision"], "follow_up")

    def test_issue_plan_requires_submission_evidence_for_new_work_only(self):
        for policy in (POLICY, dict(POLICY, submit="blocked")):
            assessment = dict(issue=NEW, policy=policy)
            self.assertEqual(plan([], [], self.proposal(), assessment=assessment)["decision"], "defer")
            request = dict(url=NEW, state="requested", task="Answer existing question")
            self.assertEqual(plan([], [request], self.proposal(), assessment=assessment)["decision"], "follow_up")

    def test_new_work_needs_candidate_specific_compatibility(self):
        self.ws.create_json("commitments.json", [])
        for field, url in (("pr", REPO + "pull/99"), ("issue", NEW)):
            for fit in ("compatible", "conditional", "incompatible", None):
                path = f"{field}-{fit}.json"
                policy = ASSESSMENT["policy"] if field == "issue" else POLICY
                self.ws.create_json(path, {field: url, "policy": dict(policy, compatibility=fit)})
                result = run(self.proposal(candidate=url, policy=Path(path)))
                self.assertEqual("consider" if fit == "compatible" else "defer", result["decision"])
            self.assertEqual("defer", run(self.proposal(candidate=url, policy=None))["decision"])
        self.assertEqual("defer", run(self.proposal(candidate=REPO + "pull/98"))["decision"])

    def test_assess_run_uses_prospective_evidence_without_changing_tracking(self):
        pr = REPO + "pull/9"
        before = self.ws.registry.read_bytes()
        example = dict(pr=pr, path="plausible", responsibility="regression", value="actionable",
                       trigger="A supported cast can reuse the aggregate name",
                       basis="The changed rule adds a column of that name",
                       benefit="The author can preserve queries without aliases",
                       outcomes={"Only head fails": "comment", "Both succeed": "silent"})
        for i, (changes, expected) in enumerate([
            ({}, "recommend"), (dict(responsibility="promised"), "recommend"),
            (dict(path="excluded", cost="low", coverage="missing"), "skip"),
            (dict(responsibility="unrelated"), "skip"), (dict(value="low"), "skip"),
            (dict(responsibility="unknown"), "clarify"), (dict(path="unknown"), "clarify"),
            (dict(value="unknown"), "clarify"), (dict(basis="  "), "clarify"),
            (dict(outcomes={"A": "silent", "B": "silent"}), "skip"),
            (dict(outcomes={"A": "silent", "B": "silent"}, benefit="", basis=""), "skip"),
            (dict(outcomes={"A": "comment", "B": "comment"}), "skip"),
            (dict(outcomes={"A": "comment"}), "clarify"),
            (dict(outcomes={"A": "comment", "a": "silent"}), "recommend"),
        ]):
            with self.subTest(changes=changes):
                path = f"review-materials/check-{i}.json"
                self.ws.create_json(path, {**example, **changes})
                args = self.cli.parse_args(["--workspace", str(self.ws.root), "assess-run",
                                            pr, "--assessment", path])
                self.assertEqual(expected, run(args)["decision"])
        self.assertEqual(before, self.ws.registry.read_bytes())

    def test_inventory_is_local_and_read_only(self):
        before = self.ws.registry.read_bytes()
        with self.assertRaises(FileNotFoundError):
            run(self.args())
        entries = [{"state": "waiting", "task": "Scope", "url": REPO + "issues/5"}]
        self.ws.create_json("commitments.json", entries)
        self.assertEqual(run(self.args())["commitments"]["waiting"], entries_without_state(entries))
        self.assertEqual(run(self.proposal())["decision"], "consider")
        self.assertEqual(self.ws.registry.read_bytes(), before)
        self.assertEqual(self.ws.read_json("commitments.json"), entries)

    def test_review_actions_and_conflicting_sources(self):
        url = REPO + "pull/1"
        cases = [{"pr_url": url, "lifecycle": {"next_action": "reviewer", "outcome": "pending"}}]
        self.assertEqual(plan(cases, [], self.args())["commitments"]["owed"][0]["url"], url)
        with self.assertRaises(ValueError):
            plan(cases, [{"url": url.upper() + "#reply", "state": "waiting", "task": "Scope"}], self.args())

    def test_old_review_is_not_new_work(self):
        url = REPO + "pull/9"
        case = {"pr_url": url, "review": {"kind": "legacy_unknown"},
                "legacy_projection": {"tracking_state": "tracking"}}
        result = plan([case], [], self.proposal(candidate=url))
        self.assertEqual(result["decision"], "defer")
        self.assertEqual(result["commitments"]["recent"][0]["url"], url)
        self.assertFalse(result["commitments"]["waiting"])
        case["legacy_projection"]["tracking_state"] = "archived"
        archived = plan([case], [], self.proposal(candidate=url))
        self.assertEqual(archived["decision"], "defer")
        self.assertEqual(archived["prior_review"], {"url": url, "tracking": "archived"})
        self.assertFalse(any(archived["commitments"].values()))

    def test_cli_reuses_screen_preferences_and_direct_warning(self):
        entries = [{"url": REPO + f"pull/{i}", "state": "waiting", "task": "Review patch"}
                   for i in (1, 2, 3)]
        self.ws.create_json("commitments.json", entries)
        self.ws.create_json("prefs.json", {"waiting_limit": 4})
        url = REPO + "pull/99"
        self.assertEqual(run(self.proposal(candidate=url))["decision"], "defer")
        self.assertEqual(run(self.proposal(candidate=url, preferences=Path("prefs.json")))["decision"], "consider")
        direct = run(self.proposal(candidate=url, direct=True))
        self.assertEqual(direct["decision"], "consider")
        self.assertIn("3 PRs", direct["warnings"][0])
        self.assertEqual(run(self.proposal(candidate=url, direct=True, capacity="tight"))["decision"], "defer")

    def test_issue_pressure_keeps_specific_request_without_opening_new_work(self):
        items = [{"url": REPO + f"issues/{i}?q=/pull/", "state": "waiting", "task": "Scope"}
                 for i in (1, 2, 3)]
        request = {"url": REPO + "pull/4#issuecomment-7", "state": "requested", "task": "Repeat benchmark"}
        result = plan([], items + [request], self.proposal(project="crowded"))
        self.assertEqual(result["decision"], "defer")
        self.assertEqual(result["commitments"]["requested"], entries_without_state([request]))
        self.assertEqual(len(result["project_contacts"]), 4)
        follow = plan([], items + [request], self.proposal(candidate=REPO + "pull/4", capacity="tight"))
        self.assertEqual(follow["decision"], "follow_up")
        self.assertEqual(follow["task"]["task"], "Repeat benchmark")
        self.assertEqual(plan([], items, self.proposal(), assessment=ASSESSMENT)["decision"], "consider")

    def test_distinct_waiting_pr_limit_combines_sources(self):
        cases = [{"pr_url": REPO + f"pull/{i}",
                  "lifecycle": {"next_action": "author_or_maintainer", "outcome": "pending"}}
                 for i in (1, 2)]
        item = {"url": REPO + "pull/3", "state": "waiting", "task": "Review patch"}
        self.assertEqual(plan(cases, [item], self.proposal(), assessment=ASSESSMENT)["decision"], "defer")
        item["state"] = "owed"
        self.assertEqual(plan(cases, [item], self.proposal(), assessment=ASSESSMENT)["decision"], "consider")

    def test_capacity_and_budget(self):
        for changes, expected in [
            ({"capacity": "tight"}, "defer"), ({"capacity": None}, "defer"),
            ({"project": None}, "defer"), ({"benefit": " "}, "clarify"),
            ({"cost": "ongoing", "impact": "minor", "extra": "Faster display"}, "narrow"),
            ({"cost": "change"}, "narrow"),
            ({"cost": "change", "extra": "Reproduced on supported system"}, "consider"),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(plan([], [], self.proposal(**changes), assessment=ASSESSMENT)["decision"], expected)

    def test_bad_inventory_cannot_look_empty(self):
        for entries in ({}, [None], [{"state": "done", "url": NEW, "task": "x"}],
                        [{"state": "owed", "url": NEW, "task": ""}]):
            with self.assertRaises(ValueError):
                plan([], entries, self.proposal())

    def test_archived_evidence_is_history_only_and_reopens_once(self):
        url = REPO + "pull/1"
        case = {"pr_url": url, "review": {"kind": "legacy_unknown"},
                "legacy_public_comments": [{"url": url + "#issuecomment-1", "recorded_at": "2026-12-20"},
                                           {"url": url + "#issuecomment-2"}],
                "lifecycle": {"next_action": "none", "outcome": "closed",
                              "author_action": "acknowledged", "fix_status": "proposed"}}
        other = dict(case, pr_url=url.replace("project", "other"))
        result = plan([case, other], [], self.proposal())
        self.assertFalse(any(result["commitments"].values()))
        self.assertEqual(0, result["waiting_prs"])
        self.assertEqual(1, len(result["archived_contacts"]))
        history = result["archived_contacts"][0]
        self.assertEqual("acknowledged", history["author_action"])
        self.assertEqual("proposed", history["fix_status"])
        self.assertEqual(["2026-12-20", None], [c["recorded_at"] for c in history["comments"]])
        case["lifecycle"].update(next_action="author_or_maintainer", outcome="pending")
        reopened = plan([case], [], self.proposal())
        self.assertEqual([], reopened["archived_contacts"])
        self.assertEqual(1, reopened["waiting_prs"])


    def test_reported_fix_can_close_without_verification_or_merge(self):
        url = REPO + "pull/8"
        case = {"pr_url": url, "review": {"kind": "legacy_unknown"},
                "legacy_public_comments": [{"url": url + "#issuecomment-1"}],
                "lifecycle": {"technical_result": "confirmed", "pr_responsibility": "accepted",
                              "next_action": "none", "outcome": "closed",
                              "author_action": "fixed", "fix_status": "committed"}}
        result = plan([case], [], self.proposal())
        self.assertFalse(any(result["commitments"].values()))
        self.assertEqual(0, result["waiting_prs"])
        self.assertEqual("committed", result["archived_contacts"][0]["fix_status"])
        for state, basis in (("requested", "Author explicitly requested a bounded replay"),
                             ("owed", "Reviewer already promised to verify the correction"),
                             ("owed", "New evidence shows the original input still fails")):
            with self.subTest(basis=basis):
                pending = plan([case], [{"url": url, "state": state, "task": basis}], self.proposal())
                self.assertEqual(basis, pending["commitments"][state][0]["task"])


def entries_without_state(entries):
    return [{"url": e["url"], "task": e["task"]} for e in entries]
