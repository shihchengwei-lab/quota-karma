"""Offline selection contracts, using invented evidence only."""
from datetime import timedelta
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from value_fixture import value

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from adoption import DEFAULT, compare, cooperation, instant, partnership, responses
from exploration import explore
from review_cases import initialize
from shortlist import cooperation_history, run

NOW = instant("2026-12-20T00:00:00Z")
ROOT = "https://github.com/example/lib/"
USER = {"login": "writer", "__typename": "User"}


def pr(i, days=30, role="NONE"):
    return dict(url=ROOT+"pull/"+str(i), author=USER, authorAssociation=role,
                createdAt=(NOW-timedelta(days=days)).isoformat(),
                comments=dict(totalCount=0, nodes=[]), reviews=dict(totalCount=0, nodes=[]))


def reply(row, day, login="reader", text="Please add a regression test"):
    event = dict(url=row["url"]+"#comment", author=dict(USER, login=login), bodyText=text,
                 createdAt=(instant(row["createdAt"])+timedelta(days=day)).isoformat())
    row["comments"]["nodes"].append(event)
    row["comments"]["totalCount"] += 1
    return event


def stats(rows, mode="submit"):
    return responses(dict(nodes=rows), mode, "me", "writer", NOW, DEFAULT)


class AdoptionTests(unittest.TestCase):
    def test_maturity_and_denominator(self):
        rows = [pr(i) for i in range(5)]
        for row, day in zip(rows, [1, 2, 14, 15]):
            reply(row, day)
        result = stats(rows+[pr(6, 13), pr(7, 91), pr(8, role="MEMBER"), rows[0]])
        self.assertEqual((result["sample"], result["percent"], result["median_days"],
                          result["level"], result["unanswered"]), (5, 60, 8, "ungraded", 1))
        self.assertEqual(stats(rows[:4])["level"], "unknown")
        self.assertEqual(stats([pr(i) for i in range(30)])["sample"], 20)

    def test_no_false_credit(self):
        row = pr(1)
        for actor in ["writer", "me", "istio-testing", "build-bot"]:
            reply(row, 2, actor)
        for text in ["/ok-to-test", "I have read the CLA Document", "Automated adversarial review"]:
            reply(row, 2, text=text)
        reply(row, 32)
        reply(row, 1)["lastEditedAt"] = NOW.isoformat()
        reply(row, 3)["author"]["__typename"] = "Bot"
        self.assertEqual(stats([row])["unanswered"], 1)
        row["comments"]["totalCount"] += 1
        self.assertEqual(stats([row])["sample"], 0)

    def test_separate_clocks(self):
        row = pr(1)
        reply(row, 1, "writer")
        reply(row, 6)
        reply(row, 8, "writer", "Fixed")
        self.assertEqual(stats([row])["median_days"], 6)
        self.assertEqual(stats([row], "review")["median_days"], 2)
        self.assertEqual(stats([pr(2)], "review")["sample"], 0)

    def test_separate_experience_and_no_lookahead(self):
        event = dict(url=ROOT+"pull/1", mode="submit", result="accepted",
                     at=(NOW-timedelta(days=1)).isoformat())
        evidence = [event, event, dict(event, url=ROOT+"pull/2", at=(NOW+timedelta(seconds=1)).isoformat())]
        for mode, repo, expected in [("submit","example/lib","positive"),
                                     ("review","example/lib","new"), ("submit","example/other","new")]:
            self.assertEqual(partnership(evidence, mode, repo, NOW), expected)

    def test_priority_and_stable_ties(self):
        data = [dict(candidate=ROOT+"issues/"+str(i), kind=k)
                for i,k in enumerate(["example", "tests", "performance", "correctness"], 1)]
        custom = dict(DEFAULT, submit=[["performance", "correctness"], ["tests"], ["example"]])
        order = compare(data, "submit", [], NOW, custom, "me", lambda *_: dict(nodes=[]))
        self.assertEqual([r["kind"] for r in order], ["performance","correctness","tests","example"])

    def test_response_without_adoption_does_not_promote_a_new_task(self):
        items = [dict(candidate=f"https://github.com/{owner}/lib/pull/8", author="writer")
                 for owner in ("first", "example")]
        for action, fix, label in (("reproduced", "not_applicable", "responded"),
                                   ("reproduced", "merged", "responded"),
                                   ("acknowledged", "proposed", "responded"),
                                   ("acted", "proposed", "responded"),
                                   ("acted", "committed", "positive"), ("fixed", "unknown", "positive")):
            life = dict(author_action=action, fix_status=fix, pr_responsibility="accepted")
            cases = [dict(pr_url=ROOT+"pull/2", lifecycle=life)]
            history = cooperation_history(cases, [], NOW)
            self.assertEqual(action, history[0]["result"])
            for prefer in (False, True):
                with self.subTest(action=action, fix=fix, prefer=prefer):
                    rows = compare(items, "review", history, NOW, dict(DEFAULT, prefer_partnership=prefer),
                                   "me", lambda *_: dict(nodes=[]))
                    self.assertEqual(items[int(prefer and label == "positive")]["candidate"], rows[0]["candidate"])
                    row = next(item for item in rows if item["candidate"] == items[1]["candidate"])
                    self.assertEqual(label, row["partnership"])
                    self.assertEqual(int(action == "reproduced"), row["cooperation"]["reproduced_only"])
                    self.assertEqual(0, row["sample"])
                    self.assertIsNone(row["percent"])

    def test_request_is_task_specific_and_a_pr_counts_once(self):
        for mode in ("submit", "review"):
            event = dict(url=ROOT+"pull/1", mode=mode, result="requested", at=NOW.isoformat())
            history = [event, dict(event, url=ROOT+"pull/2")]
            result = cooperation(history, mode, "example/lib", NOW)
            self.assertEqual(("new", 2, 0), (result["partnership"], result["cooperation"]["requests"],
                                            result["cooperation"]["adopted"]))
            history.extend(dict(event, url=ROOT+path, result="accepted")
                           for path in ("pull/1/", "pull/1#issuecomment-1", "pull/1?view=1"))
            self.assertEqual("positive", partnership(history, mode, "example/lib", NOW))
            history.append(dict(event, url=ROOT+"pull/2", result="accepted"))
            self.assertEqual("established", partnership(history, mode, "example/lib", NOW))

    def test_later_reply_removes_silence_without_adding_an_adoption(self):
        silent = [dict(url=ROOT+f"pull/{k}", mode="review", result="silent", at=(NOW-timedelta(days=30)).isoformat())
                  for k in (1, 2)]
        self.assertEqual("low", partnership(silent, "review", "example/lib", NOW))
        reply = dict(silent[0], result="reproduced", at=NOW.isoformat())
        for history in (silent+[reply], [reply]+silent):
            result = cooperation(history, "review", "example/lib", NOW)
            self.assertEqual(1, result["cooperation"]["silent_30d"])
            self.assertEqual("responded", result["partnership"])
            self.assertEqual(0, result["cooperation"]["adopted"])

    def paired(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        ws = initialize(Path(temp.name).resolve()/"private")
        pools = {}
        for mode, path, field in [("submit", "issues", "issue"), ("review", "pull", "pr")]:
            url = ROOT+path+"/12"
            policy = dict(review="allowed", comment="silent", compatibility="compatible",
                          source="Guide", basis="verified", submit="allowed")
            ws.create_json(mode, {field: url, "policy": policy})
            item = dict(candidate=url, policy=mode, excluded=False, author="writer",
                        capacity="available", project="clear", impact="material", benefit="avoid missing rows",
                        simplest="compare two rows", cost="check", follow_up="bounded",
                        value="material", uptake="uncertain", basis="reproducer, no maintainer request")
            pools[mode] = dict(search="searched example/lib "+path, items=[item])
            if mode == "review":
                item["review_value"] = value(url, "a" * 40, "b" * 40)
        return ws, dict(viewer="me", pools=pools)

    @patch("shortlist.sample", return_value=({"nodes":[]}, 1))
    def test_old_issue_needs_demand_before_sampling_even_when_edited_today(self, sample):
        ws, batch = self.paired()
        ws.strategy.write_text('```adoption\n{"demand_days":365}\n```\n', encoding="utf8")
        pool = batch["pools"]["submit"]
        item = pool["items"][0]
        url = item["candidate"]
        ws.create_json("search", [dict(url=url, author=USER, createdAt="2020-01-01T00:00:00Z",
                                      updatedAt=NOW.isoformat(), labels=[{"name": "help wanted"}])])
        manifest = dict(viewer="me", pools=dict(submit=dict(inputs=["search"], complete=True)))
        ws.create_json("snapshot", explore(ws, manifest, DEFAULT, NOW, set()))
        pool["exploration"] = "snapshot"
        assessment = ws.read_json("submit")
        with patch("shortlist.datetime") as clock:
            clock.now.return_value = NOW
            self.assertEqual(run(ws, batch, False)["pools"]["submit"]["coverage"]["stop"], "missing_evidence")
            ws.create_json("empty", dict(assessment, demand=dict(signals=[])))
            item["policy"] = "empty"
            result = run(ws, batch, False)
            self.assertEqual(result["pools"]["submit"]["skipped"][0][1], "skip")
            self.assertEqual(result["recommendation"], ROOT+"pull/12")
            self.assertTrue(all(c.args[2] == "writer" for c in sample.call_args_list))
            request = dict(kind="maintainer_request", createdAt=NOW.isoformat(), author=USER,
                           url=url+"#issuecomment-2", basis="A maintainer reopened the call for help")
            ws.create_json("renewed", dict(assessment, demand=dict(signals=[request])))
            item.update(policy="renewed", value="high")
            self.assertEqual(run(ws, batch, False)["recommendation"], url)

    @patch("shortlist.sample", return_value=({"nodes":[]}, 1))
    def test_dual_selection_preserves_both_orders_and_compares_only_winners(self, sample):
        ws, batch = self.paired()
        submit, review = (batch["pools"][key]["items"] for key in ("submit", "review"))
        submit[0].update(value="high", cost="change", extra="durable fix")
        result = run(ws, batch, False)
        self.assertEqual(result["recommendation"], submit[0]["candidate"])
        self.assertEqual(result["alternative"], review[0]["candidate"])
        self.assertEqual(result["queries"], 2)
        self.assertEqual([c.args[2] for c in sample.call_args_list], ["", "writer"])
        self.assertTrue(result["warnings"])
        for mode, pool in batch["pools"].items():
            single = run(ws, dict(mode=mode, viewer="me", items=pool["items"]), False)
            self.assertEqual(result["pools"][mode]["order"], single["order"])
        review[0].update(value="high", uptake="supported")
        self.assertIn("uptake", run(ws, batch, False)["reason"])
        review[0]["uptake"] = "uncertain"
        self.assertEqual(run(ws, batch, False)["recommendation"], review[0]["candidate"])
        submit[0].update(cost="check", follow_up="light")
        self.assertIn("follow_up", run(ws, batch, False)["reason"])
        submit[0]["follow_up"] = "bounded"
        self.assertIsNone(run(ws, batch, False)["recommendation"])
        batch["tie"] = dict(candidate=review[0]["candidate"], basis="maintainer decision tomorrow")
        self.assertEqual(run(ws, batch, False)["recommendation"], review[0]["candidate"])
        batch["tie"]["candidate"] = ROOT+"issues/77"
        with self.assertRaisesRegex(ValueError, "finalist"):
            run(ws, batch, False)

    @patch("shortlist.sample", return_value=({"nodes":[]}, 0))
    def test_missing_scope_empty_search_and_blocked_candidates(self, sample):
        ws, batch = self.paired()
        pool = batch["pools"].pop("submit")
        with self.assertRaisesRegex(ValueError, "both"):
            run(ws, batch, False)
        batch["pools"]["submit"] = dict(search="searched issues", items=[])
        with self.assertRaisesRegex(ValueError, "empty_reason"):
            run(ws, batch, False)
        sample.assert_not_called()
        batch["pools"]["submit"]["empty_reason"] = "already assigned"
        self.assertEqual(len(run(ws, batch, False)["finalists"]), 1)
        batch["pools"]["submit"] = pool
        only_review = ws.read_json("submit")
        del only_review["policy"]["submit"]
        ws.create_json("limited", only_review)
        pool["items"][0]["policy"] = "limited"
        batch["pools"]["review"]["items"][0]["project"] = "crowded"
        result = run(ws, batch, False)
        self.assertEqual(result["queries"], 0)
        self.assertIsNone(result["recommendation"])
        self.assertTrue(all(g["skipped"] for g in result["pools"].values()))
        sample.assert_called_once()

    @patch("shortlist.sample", return_value=({"nodes":[]}, 0))
    def test_paired_checks_before_sampling_and_private_priority(self, sample):
        ws, batch = self.paired()
        ws.strategy.write_text('\x60\x60\x60adoption\n{"priority":["value","uptake","follow_up","cost"]}'
                               '\n\x60\x60\x60\n\x60\x60\x60cooldown\n'
                               '{"ledger":"contacts.json","hours":72,"days":10,"limit":2}\n\x60\x60\x60\n', "utf8")
        ws.create_json("contacts.json", [dict(login="blocked", target=ROOT+"issues/2",
                       source=ROOT+"issues/2", kind="pending", at="2020-01-01T00:00:00Z")])
        submit = batch["pools"]["submit"]["items"]
        submit[0].update(follow_up="light", cost="change", extra="durable fix")
        review = batch["pools"]["review"]["items"]
        for i, author in enumerate(["blocked", "other"], 1):
            url = ROOT+"pull/"+str(i)
            record = ws.read_json("review")
            record["pr"] = url
            if author == "other":
                record["policy"]["compatibility"] = "conditional"
            ws.create_json(author, record)
            review.insert(0, dict(review[-1], candidate=url, policy=author, author=author, value="high"))
        result = run(ws, batch, False)
        self.assertEqual(len(result["pools"]["review"]["skipped"]), 2)
        self.assertEqual(result["alternative"], review[-1]["candidate"])
        self.assertEqual(result["recommendation"], submit[0]["candidate"])
        self.assertEqual(sample.call_count, 2)

    @patch("shortlist.sample", return_value=({"nodes": []}, 1))
    def test_activity_eligibility_is_independent_of_search_mode(self, sample):
        ws, batch = self.paired()
        for activity in ("submit", "review"):
            pool = batch["pools"][activity]
            other = "review" if activity == "submit" else "submit"
            empty = dict(search="other activity checked", items=[], empty_reason="no candidates")
            paired = dict(viewer="me", pools={activity: pool, other: empty})
            single = dict(viewer="me", mode=activity, items=pool["items"])
            for permission in (None, "blocked", "unknown", "allowed", "silent"):
                with self.subTest(activity=activity, permission=permission):
                    record = ws.read_json(activity)
                    if permission is None:
                        del record["policy"]["submit"]
                    else:
                        record["policy"]["submit"] = permission
                    name = f"{activity}-{permission}.json"
                    ws.create_json(name, record)
                    pool["items"][0]["policy"] = name
                    sample.reset_mock()
                    one = run(ws, single, False)
                    both = run(ws, paired, False)["pools"][activity]
                    allowed = activity == "review" or permission in ("allowed", "silent")
                    self.assertEqual(len(one["order"]), int(allowed))
                    self.assertEqual(one["skipped"], both["skipped"])
                    if not allowed:
                        self.assertEqual(one["skipped"][0][1], "defer")
                        self.assertIn("submitting code", one["skipped"][0][2][0])
                    self.assertEqual(len(both["order"]), int(allowed))
                    self.assertEqual(sample.call_count, 2 if allowed else 0)

    def test_plan_before_sampling(self):
        with TemporaryDirectory() as folder, patch("shortlist.sample", return_value=({"nodes":[]},0)) as read:
            ws = initialize(Path(folder).resolve()/"private")
            ws.create_json("commitments.json", [])
            items = []
            for i,fit in enumerate(["conditional","compatible","compatible"], 1):
                url = ROOT+"issues/"+str(i)
                policy = dict(review="allowed", comment="allowed", submit="allowed", compatibility=fit,
                              source="CONTRIBUTING.md", basis="example evidence")
                ws.create_json(str(i), dict(issue=url, policy=policy))
                items.append(dict(candidate=url, kind="guide", policy=str(i), excluded=False,
                                  capacity="available", project="crowded" if i==2 else "clear",
                                  impact="material", cost="check", benefit="test", simplest="example"))
            result = run(ws, dict(viewer="me", mode="submit", items=items), False)
            self.assertEqual(len(result["skipped"]), 2)
            self.assertEqual(result["order"][0]["candidate"], ROOT+"issues/3")
            read.assert_called_once()

    def test_cache_reuse_and_isolation(self):
        from response_sample import sample
        with TemporaryDirectory() as folder, patch("response_sample.subprocess.check_output") as call:
            ws = initialize(Path(folder).resolve()/"private")
            call.return_value = b'{"data":{"search":{"nodes":[],"issueCount":0}}}'
            with self.assertRaises(FileNotFoundError):
                sample(ws, "example/lib", "", NOW, "me")
            self.assertEqual(sample(ws, "example/lib", "", NOW, "me", True)[1], 1)
            self.assertEqual(sample(ws, "example/lib", "", NOW, "me")[1], 0)
            with self.assertRaises(FileNotFoundError):
                sample(ws, "example/lib", "writer", NOW, "me")
            with self.assertRaises(FileNotFoundError):
                sample(ws, "example/lib", "", NOW+timedelta(days=1), "me")
            call.assert_called_once()

    def test_live_review_uses_registry_not_submission_credit(self):
        with TemporaryDirectory() as folder, patch("shortlist.sample", return_value=({"nodes":[]},0)):
            ws = initialize(Path(folder).resolve()/"private")
            ws.create_json("commitments.json", [])
            url = ROOT+"pull/90"
            policy = dict(review="allowed", comment="allowed", compatibility="compatible",
                          source="Policy", basis="Example evidence")
            ws.create_json("policy.json", dict(pr=url, policy=policy))
            item = dict(candidate=url, kind="integration", author="writer", policy="policy.json",
                        excluded=False, capacity="available", project="clear", impact="material",
                        cost="check", benefit="verify", simplest="check")
            batch = dict(viewer="me", mode="review", items=[item])
            item["review_value"] = value(url, "a" * 40, "b" * 40)
            ledger = ws.read_json("review-cases.json")
            previous = ROOT+"pull/5"
            ledger["cases"].append(dict(
                pr_url=previous, review=dict(kind="legacy_unknown"),
                legacy_public_comments=[dict(url=previous+"#issuecomment-8")],
                lifecycle=dict(author_action="fixed", fix_status="committed", technical_result="confirmed",
                               pr_responsibility="accepted", next_action="none", outcome="closed")))
            with patch.object(ws, "read_json", side_effect=[ledger, [], dict(pr=url, policy=policy)]):
                self.assertEqual(run(ws, batch, False)["order"][0]["partnership"], "positive")
            ledger["cases"][0]["lifecycle"]["outcome"] = "pending"
            with patch.object(ws, "read_json", return_value=ledger), self.assertRaisesRegex(ValueError, "Conflicting"):
                run(ws, batch, False)
            self.assertEqual(run(ws, batch, False)["order"][0]["partnership"], "new")

    def test_no_worthwhile_finalist_stops_before_response_lookup(self):
        ws, batch = self.paired()
        batch["pools"]["submit"]["items"] = []
        batch["pools"]["submit"]["empty_reason"] = "No unmet demand in the searched scope."
        item = batch["pools"]["review"]["items"][0]
        item["review_value"]["worth_cost"] = False
        with patch("shortlist.sample", side_effect=AssertionError("No lookup needed")):
            result = run(ws, batch, False)
        self.assertIsNone(result["recommendation"])

    def test_new_user_both_modes_without_external_files(self):
        with TemporaryDirectory() as folder, patch("shortlist.sample", return_value=({"nodes":[]},0)):
            ws = initialize(Path(folder).resolve()/"private")
            for mode, path, field in [("review", "pull", "pr"), ("submit", "issues", "issue")]:
                items = []
                for i, kind in enumerate(["tutorial", "performance"], 1):
                    url = ROOT + path + "/" + str(i)
                    policy = dict(review="allowed", comment="allowed", compatibility="compatible",
                                  source="Policy", basis="Example evidence")
                    if mode == "submit":
                        policy["submit"] = "silent"
                    name = mode + str(i) + ".json"
                    ws.create_json(name, {field: url, "policy": policy})
                    items.append(dict(candidate=url, author="other", kind=kind, policy=name,
                                      excluded=False, capacity="available", project="clear",
                                      impact="material", cost="check", benefit="test", simplest="check"))
                if mode == "review":
                    for item in items:
                        item["review_value"] = value(item["candidate"], "a" * 40, "b" * 40)
                result = run(ws, dict(viewer="me", mode=mode, items=items), False)
                self.assertEqual([r["kind"] for r in result["order"]], ["tutorial", "performance"])
                self.assertTrue(result["warnings"])
                self.assertFalse(ws.path("commitments.json").exists())
                self.assertEqual(ws.read_json("review-cases.json")["cases"], [])

    def test_default_response_tie_breaker_and_optional_bands(self):
        rows = [dict(candidate=f"https://github.com/{owner}/lib/issues/1")
                for owner in ("first", "second")]
        def lookup(repo, author):
            items = [pr(i) for i in range(5)]
            for row in items[:3 if repo.startswith("first/") else 4]:
                reply(row, 1)
            return dict(nodes=items)
        result = compare(rows, "submit", [], NOW, DEFAULT, "me", lookup)
        self.assertEqual([r["percent"] for r in result], [80, 60])
        self.assertEqual([r["level"] for r in result], ["ungraded", "ungraded"])
        config = dict(DEFAULT, normal=50, active=75)
        result = compare(rows, "submit", [], NOW, config, "me", lookup)
        self.assertEqual([r["level"] for r in result], ["active", "normal"])

    def test_partnership_is_evidence_until_enabled(self):
        rows = [dict(candidate=f"https://github.com/{owner}/lib/issues/1")
                for owner in ("first", "second")]
        history = [dict(mode="submit", url="https://github.com/second/lib/pull/2",
                        at=NOW.isoformat(), result="accepted")]
        for cfg, top in [(DEFAULT, "new"), (dict(DEFAULT, prefer_partnership=True), "positive")]:
            ordered = compare(rows, "submit", history, NOW, cfg, "me", lambda *_: dict(nodes=[]))
            self.assertEqual(ordered[0]["partnership"], top)
