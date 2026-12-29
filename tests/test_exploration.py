"""Offline discovery checks with synthetic search and review records."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from adoption import DEFAULT, instant
from batch_pr import classify, probe
from exploration import explore, queue, sources
from review_cases import initialize
from selection import Preferences
from shortlist import run

NOW = instant("2026-12-29T22:00:00Z")
PREFS = Preferences()


def item(i, repo="example/lib", kind="pull", login="writer"):
    return dict(url=f"https://github.com/{repo}/{kind}/{i}", author=dict(login=login),
                createdAt="2026-12-29T14:00:00Z", updatedAt=NOW.isoformat())


def metadata():
    return dict(url=item(1)["url"], author=dict(login="writer"), state="OPEN",
                merged=False, isDraft=False, authorAssociation="CONTRIBUTOR",
                reviews=dict(pageInfo=dict(hasNextPage=False), nodes=[]))


class DiscoveryTests(unittest.TestCase):
    def test_sources_and_interleaving(self):
        cfg = dict(DEFAULT, rotation=[["a/lib", "b/lib"], ["c/lib"]], exclude=["b"])
        self.assertEqual(sources(cfg, 1), ["c/lib"])
        self.assertEqual(sources(cfg, 2), ["a/lib", "c/lib"])
        items = [item(1), item(2), item(3, "example/other", login="y"),
                 item(4, "other/a", login="z"), item(1), item(5, "b/lib")]
        rows, rejected = queue(items, "review", cfg, "me", NOW, PREFS)
        self.assertEqual([r["index"] for r in rows], [1, 4, 3, 2])
        self.assertEqual([r["reason"] for r in rejected], ["duplicate", "excluded project"])
        self.assertEqual([r["index"] for r in queue(items, "review", cfg, "me", NOW,
                         PREFS, visited={(items[0]["url"], NOW.isoformat())})[0]], [2, 4, 3, 1])

    def test_help_is_priority_only(self):
        issues = [item(i, kind="issues") for i in range(1, 4)]
        issues[1]["labels"] = [dict(name="Help Wanted")]
        issues[2]["assignees"] = ["other"]
        cfg = dict(DEFAULT, demand_labels=["help wanted"])
        rows, rejected = queue(issues, "submit", cfg, "me", NOW, PREFS)
        self.assertEqual([r["index"] for r in rows], [2, 1])
        self.assertEqual(rows[0]["status"], "pending")
        self.assertEqual(rejected[0]["reason"], "assigned")

    def test_review_equivalence_and_partial_data(self):
        p = metadata()
        def status():
            return classify(p, item(1)["url"], "writer", PREFS)[0]
        p["authorAssociation"] = "NONE"
        self.assertEqual(status(), "excluded")
        p["authorAssociation"] = "MEMBER"
        for login, kind in [("writer", "User"), ("ci", "Bot"), ("other", "User")]:
            review = dict(author=dict(login=login, __typename=kind), state="COMMENTED",
                          body="<!-- empty -->" if login == "other" else "ok", url="r",
                          comments=dict(pageInfo=dict(hasNextPage=False), nodes=[]))
            p["reviews"]["nodes"].append(review)
        self.assertEqual(status(), "pending")
        p["reviews"]["pageInfo"]["hasNextPage"] = True
        self.assertEqual(status(), "unknown")
        review["comments"]["nodes"].append(dict(author=review["author"], body="fix", url="i"))
        self.assertEqual(status(), "excluded")

    def test_duplicate_authors_do_not_fill_the_help_queue(self):
        cfg = dict(DEFAULT, demand_labels=["help wanted"])
        issues = [item(i, kind="issues") for i in range(1, 4)]
        for issue in issues[:2]:
            issue["labels"] = [dict(name="Help Wanted")]
        issues[2]["author"]["login"] = "someone"
        rows, _ = queue(issues, "submit", cfg, "me", NOW, PREFS)
        self.assertEqual([r["index"] for r in rows], [1, 3, 2])

    @patch("batch_pr.subprocess.check_output")
    def test_bounded_reads(self, read):
        rows = [dict(url=item(i)["url"], author="writer") for i in range(1, 17)]
        read.side_effect = [json.dumps(dict(data=dict(x0=dict(pr=metadata())))), OSError()]
        self.assertEqual(probe(rows, PREFS), 2)
        self.assertEqual(rows[0]["status"], "pending")
        self.assertEqual({r["status"] for r in rows[1:]}, {"unknown"})

    def test_stop_is_derived_from_the_whole_pool(self):
        with TemporaryDirectory() as tmp:
            ws = initialize(Path(tmp).resolve() / "private")
            ws.create_json("raw", [item(1), item(2)])
            pool = dict(inputs=["raw"], limit=1, complete=True)
            manifest = dict(viewer="me", pools=dict(review=pool))
            batch = dict(mode="review", viewer="me", items=[])
            def stop():
                return run(ws, batch, False)["coverage"]["stop"]
            self.assertEqual(stop(), "coverage_unknown")
            pool["complete"] = False
            ws.create_json("partial", explore(ws, manifest, DEFAULT, NOW, set()))
            batch["exploration"] = "partial"
            self.assertEqual(stop(), "incomplete_search")
            pool["complete"] = True
            for limit in (1, 2):
                pool["limit"] = limit
                result = explore(ws, manifest, DEFAULT, NOW, set())
                self.assertEqual(result["queries"], 0)
                batch["exploration"] = f"capture{limit}"
                ws.create_json(batch["exploration"], result)
                self.assertEqual(stop(), "continue")
                batch["checks"] = [dict(url=item(i)["url"], stage="value",
                                        reason="already covered", source="test") for i in range(1, limit+1)]
                self.assertEqual(stop(), "budget_reached" if limit == 1 else "no_added_value")
            batch["checks"][1]["stage"] = "deferred"
            self.assertEqual(stop(), "missing_evidence")
            for check in batch["checks"]:
                check["stage"] = "prior"
            self.assertEqual(stop(), "scope_exhausted")
            batch["checks"].append(batch["checks"][0])
            with self.assertRaises(ValueError):
                stop()
