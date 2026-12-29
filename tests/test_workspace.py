"""Exercise the public commands with disposable, unrelated directories."""

import json
from pathlib import Path
import subprocess
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from review_cases import initialize, statistics, check_views  # noqa: E402
from review_session import ReviewStore, empty_registry, load_registry  # noqa: E402
from workspace import CORE, REGISTRY, Workspace  # noqa: E402

PR = "https://github.com/example/library/pull/3"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()
        self.folder = self.root / "private caf\u00e9 \u5be9\u67e5"

    def command(self, script, *args, success=True):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script),
                                 *map(str, args)], cwd=self.root, capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(success, result.returncode == 0, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_standalone_copy_needs_no_files_from_the_development_checkout(self):
        copy = self.root / "a new public core"
        copy.mkdir()
        shutil.copytree(SCRIPTS, copy / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        before = {p: p.read_bytes() for p in copy.rglob("*") if p.is_file()}
        for step in ("init", "check", "stats"):
            result = subprocess.run([sys.executable, "-B", "-X", "utf8",
                                     str(copy / "scripts" / "review_cases.py"), "--workspace",
                                     str(self.folder), step], cwd=self.root, capture_output=True,
                                    encoding="utf-8", timeout=15)
            self.assertEqual(0, result.returncode, result.stderr + result.stdout)
        settings = json.loads((self.folder / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(copy, Path(settings["core_path"]))
        self.assertEqual(before, {p: p.read_bytes() for p in copy.rglob("*") if p.is_file()})
        with self.assertRaisesRegex(ValueError, "different core"):
            Workspace.open(self.folder)

    def test_no_implicit_root_from_current_directory(self):
        for script, args in (("review_cases.py", ["init"]), ("pr_workflow.py", ["status", PR]),
                             ("check_review_report.py", [PR, "p.json"]), ("repro_runner.py", ["preflight", "p.json"])):
            result = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args],
                                    cwd=self.root, capture_output=True, timeout=15)
            self.assertNotEqual(0, result.returncode)
            self.assertIn(b"--workspace", result.stderr)
        self.assertEqual([], list(self.root.iterdir()))

    def test_commands_from_outside_both_roots(self):
        a, b = self.folder, self.root / "other"
        for folder in (a, b):
            result = self.command("review_cases.py", "--workspace", folder, "init")
            self.assertTrue(result["valid"])
            self.assertEqual(0, result["cases"])
        self.command("pr_workflow.py", "--workspace", a, "screen-out", PR, "--stage", "screen",
                     "--reason", "existing review", "--reviewed-at", "2030-01-01T00:00:00Z")
        for path, n in ((a, 1), (b, 0)):
            result = self.command("review_cases.py", "--workspace", path, "check")
            self.assertEqual(n, result["cases"])
            stats = self.command("review_cases.py", "--workspace", path, "stats")
            self.assertEqual(0, stats["included"])
            self.assertIsNone(stats["technical_confirmation_percent"])
        self.assertFalse((self.root / REGISTRY).exists())
        self.assertFalse((CORE / REGISTRY).exists())

    def test_reject_core_overlap_and_nonempty_legacy_directory(self):
        for path in (CORE, CORE.parent, CORE / "nested", Path("relative")):
            with self.subTest(path=path), self.assertRaises(ValueError):
                initialize(path)
        self.folder.mkdir()
        ledger = self.folder / REGISTRY
        ledger.write_bytes(b"original private cases")
        with self.assertRaisesRegex(ValueError, "empty directory"):
            initialize(self.folder)
        self.assertEqual([ledger], list(self.folder.iterdir()))
        self.assertEqual(b"original private cases", ledger.read_bytes())

    def test_repeat_setup_preserves_user_files_and_recovers_missing_seed(self):
        ws = initialize(self.folder)
        ws.path("strategy.md").write_text("My own choice", encoding="utf-8")
        settings = ws.read_json("settings.json")
        settings["language"] = "fr"
        ws.path("settings.json").write_text(json.dumps(settings), encoding="utf-8")
        ws.path("AGENTS.md").unlink()
        before = {p.name: p.read_bytes() for p in self.folder.iterdir() if p.is_file()}
        same = initialize(self.folder)
        self.assertTrue(same.path("AGENTS.md").is_file())
        self.assertEqual(settings, same.settings)
        for name, contents in before.items():
            self.assertEqual(contents, same.path(name).read_bytes(), name)
        with self.assertRaisesRegex(ValueError, "nest"):
            initialize(self.folder / "another")
        ws.registry.unlink()
        with self.assertRaisesRegex(ValueError, "backup"):
            initialize(self.folder)
        self.assertFalse(ws.registry.exists())

    def test_reject_escape_and_non_material_output(self):
        ws = initialize(self.folder)
        for target in (CORE / "out", self.root / "outside", "review-materials/../settings.json",
                       ".review-state/approval", "review-materials", REGISTRY):
            with self.subTest(target=target), self.assertRaises(ValueError):
                ws.material(target)
        store = ReviewStore(ws)
        with self.assertRaises(ValueError):
            store.reserve_export(PR, "state", {}, CORE / "review-materials/unsafe.json")
        self.assertEqual(0, store.generation)

    def test_alias_outside_workspace_cannot_be_written(self):
        ws = initialize(self.folder)
        link = ws.path("review-materials") / "link"
        try:
            link.symlink_to(self.root, target_is_directory=True)
        except OSError:
            # Windows runners may forbid making symlinks. Simulate a junction resolution.
            original = Path.resolve

            def resolve(path, *args, **kwargs):
                if link in path.parents:
                    return self.root / path.name
                return original(path, *args, **kwargs)

            with patch.object(Path, "resolve", resolve):
                with self.assertRaises(ValueError):
                    ws.create_json("review-materials/link/escaped", {})
        else:
            with self.assertRaises(ValueError):
                ws.create_json("review-materials/link/escaped", {})
        self.assertFalse((self.root / "escaped").exists())

    def test_handwritten_view_cannot_be_overwritten(self):
        ws = initialize(self.folder)
        path = ws.path("PR-review-log.md")
        path.write_text("handwritten", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "handwritten"):
            ReviewStore(ws).screen_out(PR, stage="screen", reason="skip", reviewed_at="2030-01-01")
        self.assertEqual(empty_registry(), load_registry(ws))
        self.assertEqual("handwritten", path.read_text(encoding="utf-8"))

    def test_generated_views_recover_and_unsolicited_registry_is_rejected(self):
        ws = initialize(self.folder)
        ws.path("PR-review-log.md").unlink()
        self.assertEqual(["PR-review-log.md"], check_views(ws, load_registry(ws)))
        ReviewStore(ws).refresh_views()
        self.assertFalse(check_views(ws, load_registry(ws)))
        settings = dict(ws.settings, core_path=str(self.root / "other"))
        ws.path("settings.json").write_text(json.dumps(settings), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different core"):
            Workspace.open(self.folder)

    def test_stats_are_aggregate_only_and_preserve_historical_uncertainty(self):
        data = empty_registry()
        for i in range(1, 4):
            case = {"pr_url": PR[:-1] + str(i), "review": {"kind": "legacy_unknown"},
                    "legacy_projection": {"note": "personal information"}}
            if i != 3:
                case["legacy_public_comments"] = [{"url": case["pr_url"] + "#issuecomment-12"}]
                case["lifecycle"] = {
                    "next_action": "author_or_maintainer", "outcome": "pending",
                    "technical_result": "confirmed" if i == 1 else "unknown",
                    "author_action": "reproduced" if i == 1 else "none", "fix_status": "unknown",
                    "pr_responsibility": "unknown",
                }
            data["cases"].append(case)
        stats = statistics(data)
        self.assertEqual(3, stats["legacy_unknown"])
        self.assertEqual(0, stats["completed"])
        self.assertEqual(50.0, stats["technical_confirmation_percent"])
        self.assertEqual(50.0, stats["author_action_percent"])
        self.assertEqual(1, stats["author_reproduced_only"])
        self.assertEqual(0, stats["author_adopted"])
        self.assertEqual(0, stats["author_adoption_percent"])
        self.assertIsNone(statistics(empty_registry())["author_adoption_percent"])
        self.assertEqual(33.3, stats["no_comment_percent"])
        self.assertEqual(0, stats["fix_verified"])
        self.assertNotIn("github.com", json.dumps(stats))
        self.assertNotIn("personal", json.dumps(stats))
