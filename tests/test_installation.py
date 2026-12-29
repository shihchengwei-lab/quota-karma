"""Drive the installer with isolated roots and synthetic CLI responses."""

from contextlib import ExitStack, contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

import migration  # noqa: E402
import readiness  # noqa: E402
import releases  # noqa: E402
import setup  # noqa: E402
import workspace  # noqa: E402
from review_cases import check_views  # noqa: E402
from review_session import ReviewStore, load_registry  # noqa: E402
from workspace import PENDING, REGISTRY, SETTINGS, Workspace, as_json, read_settings  # noqa: E402

REPO = "example/quota-karma"
OLD, NEW = "v0.9.9", "v0.10.0"
COMMIT = "a" * 40
PR = "https://github.com/example/library/pull/1"
START = datetime.now(timezone.utc) + timedelta(days=8)


def metadata(tag=NEW, **overrides):
    return json.dumps({
        "draft": False, "prerelease": False, "tag_name": tag, "published_at": "2030-02-01T00:00:00Z",
        "html_url": f"https://github.com/{REPO}/releases/tag/{tag}", **overrides,
    })


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@contextmanager
def using(core):
    """Model a command launched from a different installed release."""
    with ExitStack() as stack:
        for module in (workspace, setup, releases, migration, readiness):
            stack.enter_context(patch.object(module, "CORE", core))
        yield


def begin(ws):
    plan = {"slices": [{"id": "one", "paths": ["file.py"], "boundaries": {
        key: {"decision": "required", "basis": "synthetic evidence"} for key in
        ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")
    }}]}
    ReviewStore(ws).start(PR, "a" * 40, "b" * 40, [{"path": "file.py", "status": "modified"}], plan)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.skill = self.base / "trusted skill"
        for name in ("SKILL.md", "references/review.md", "references/output.md"):
            path = self.skill / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic")
        self.runner = self.skill / "scripts/run_review.py"
        self.runner.parent.mkdir()
        self.runner.write_text(
            "import hashlib, json, subprocess\n"
            "def review_answer(prompt):\n"
            "    subprocess.run(['synthetic-only', 'exec', '--ignore-user-config', '--sandbox', 'read-only',\n"
            "                    '--model', 'fixture', '-c', 'model_reasoning_effort=\"one\"',\n"
            "                    '-c', 'service_tier=\"two\"', '-'])\n"
            "def review_materials(data):\n"
            "    data['omitted_paths'] = []\n"
            "    fp = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()\n"
            "    return data, {'materials_sha256': fp}\n"
            "def review(*args): raise AssertionError('unexpected review')\n"
            "if __name__ == '__main__': raise AssertionError('unexpected model call')\n",
            encoding="utf-8",
        )

    def test_defaults_do_not_create_anything_and_honor_xdg_or_macos(self):
        with patch.object(Path, "home", return_value=self.base), \
                patch.dict(os.environ, XDG_DATA_HOME=str(self.base / "My Data")):
            for system, expected in (("win32", ".local/share"), ("linux", "My Data"),
                                     ("darwin", "Library/Application Support")):
                with patch.object(sys, "platform", system):
                    self.assertEqual(str(self.base / expected / "quota-karma"), readiness.defaults()["core_home"])
                    self.assertEqual(str(self.base / "Documents/Quota Karma"), readiness.defaults()["workspace"])
        self.assertEqual([self.skill], list(self.base.iterdir()))

    def test_synthetic_skill_contract_is_checked_without_reviewing(self):
        before = snapshot(self.skill)
        self.assertTrue(readiness._arc9_compatible(self.skill, self.base))
        self.assertEqual(before, snapshot(self.skill))
        self.runner.write_text("def review(): pass\ndef review_materials(data): return data, {'materials_sha256':'wrong'}\n",
                               encoding="utf-8")
        self.assertFalse(readiness._arc9_compatible(self.skill, self.base))
        self.assertFalse(readiness._arc9_compatible(self.base / "missing", self.base))

    def test_ready_checks_only_read_tool_state_and_write_a_disposable_case(self):
        allowed = {
            ("git", "--version"), ("gh", "--version"), ("codex", "--version"),
            ("codex", "login", "status"), ("gh", "auth", "status", "--active", "--hostname", "github.com"),
            ("docker", "info", "--format", "{{.ServerVersion}}"),
        }
        local_probe = readiness._probe

        def probe(*args):
            if args[0] == sys.executable and args[-1] == "--help":
                return local_probe(*args)
            self.assertIn(args, allowed)
            allowed.remove(args)
            return True

        before = snapshot(self.base)
        with patch.dict(os.environ, CODEX_APP_RUNTIME_CLI_PATH="codex"), \
                patch.object(readiness, "docker_command", return_value=["docker"]), \
                patch.object(readiness, "_probe", side_effect=probe):
            report = readiness.doctor(self.skill)
            self.assertTrue(report["ready"], report)
            self.assertTrue(report["checks"]["arc9_settings"]["ok"])
        self.assertEqual(set(), allowed)
        self.assertEqual(before, snapshot(self.base))

    def test_missing_tools_produce_actions_and_never_attempt_installation(self):
        with patch.object(readiness, "_probe", return_value=False) as probe:
            report = readiness.doctor(self.base / "missing")
        self.assertFalse(report["ready"])
        for key in ("git", "github", "codex", "docker", "arc9_materials"):
            self.assertTrue(report["checks"][key]["action"])
        for key in ("codex_account", "github_account"):
            self.assertNotIn(key, report["checks"])
        for call in probe.call_args_list:
            self.assertNotIn("install", call.args)
            self.assertNotIn("auth", call.args)

    def test_account_checks_are_separate_from_cli_availability(self):
        def probe(*args):
            return "login" not in args and "auth" not in args

        with patch.dict(os.environ, CODEX_APP_RUNTIME_CLI_PATH="codex"), \
                patch.object(readiness, "_probe", side_effect=probe):
            report = readiness.doctor(self.skill)
        self.assertFalse(report["ready"])
        for name in ("github", "codex"):
            self.assertTrue(report["checks"][name]["ok"])
            self.assertFalse(report["checks"][name + "_account"]["ok"])

    def test_development_cli_from_separate_checkout_preserves_every_core_file(self):
        copy = self.base / "Checkout \u958b\u767c"
        ws = self.base / "Personal \u5be9\u67e5"
        copy.mkdir()
        for name in ("scripts", "strategies"):
            shutil.copytree(SOURCE / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("VERSION", "AGENTS.md", "WORKFLOW.md", "WORKFLOW-issue.md", "PR-comment-template.md",
                     "docs/setup.md"):
            (copy / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(SOURCE / name, copy / name)
        before = snapshot(copy)
        # Replace installed tools only. The synthetic material probe and core smoke test run normally.
        code = (
            "import os, sys\n"
            "sys.path.insert(0, sys.argv.pop(1))\n"
            "import readiness, setup\n"
            "os.environ['CODEX_APP_RUNTIME_CLI_PATH'] = 'codex'\n"
            "probe = readiness._probe\n"
            "readiness._probe = lambda *a: probe(*a) if a[0] == sys.executable else True\n"
            "raise SystemExit(setup.main())\n"
        )
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code, str(copy / "scripts"),
                                 "develop", "--workspace", str(ws), "--arc9", str(self.skill)],
                                capture_output=True, encoding="utf-8", cwd=self.base, timeout=30)
        self.assertEqual(0, result.returncode, result.stderr + result.stdout)
        self.assertEqual("development", json.loads(result.stdout)["status"])
        self.assertEqual(str(copy), read_settings(ws)["core_path"])
        with using(copy):
            self.assertEqual([], load_registry(Workspace.open(ws))["cases"])
        self.assertEqual(before, snapshot(copy))


class InstallationTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(TemporaryDirectory())).resolve()
        self.root = self.base / "Private caf\u00e9 \u500b\u4eba"
        self.home = self.base / "Core \u7248\u672c"
        self.old, self.new = self.home / OLD, self.home / NEW
        for core in (self.old, self.new):
            core.mkdir(parents=True)
            (core / "VERSION").write_text(core.name[1:] + "\n", encoding="utf-8")
        stack.enter_context(using(self.old))
        self.probe = stack.enter_context(patch.object(setup, "doctor", return_value={"ready": True}))
        self.services = stack.enter_context(patch.object(releases, "_output", side_effect=self.output))
        stack.enter_context(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.latest = OLD
        self.dirty = ""
        self.head = COMMIT
        self.branch = "HEAD"

    def output(self, *args):
        if args[:4] == ("gh", "api", "--hostname", "github.com"):
            if args[4:] == (f"repos/{REPO}/releases/latest",):
                return metadata(self.latest)
            if args[4:] == (f"repos/{REPO}/commits/{self.latest}", "--jq", ".sha"):
                return COMMIT
        core = releases.CORE
        if args[:4] == ("git", "--no-optional-locks", "-C", str(core)):
            return {
                ("rev-parse", "--show-toplevel"): str(core),
                ("config", "--get", "remote.origin.url"): f"https://github.com/{REPO}.git",
                ("rev-parse", "--abbrev-ref", "HEAD"): self.branch,
                ("rev-parse", "HEAD"): self.head,
                ("rev-parse", f"refs/tags/{core.name}^{{commit}}"): COMMIT,
                ("status", "--porcelain", "--untracked-files=all", "--ignored"): self.dirty,
            }[args[4:]]
        self.fail(f"Unexpected external command {args}")

    def cli(self, name, *args, ok=True):
        stream = StringIO()
        with redirect_stdout(stream):
            code = setup.main([name, "--workspace", str(self.root), *args])
        self.assertEqual(code, 0 if ok else 1, stream.getvalue())
        return json.loads(stream.getvalue())

    def install(self):
        result = self.cli("install", "--repo", REPO)
        self.assertEqual("installed", result["status"])
        self.assertEqual((OLD, 3), (result["current"], result["schema_version"]))
        self.services.reset_mock()
        return Workspace.open(self.root)

    def update(self, ok=True):
        self.latest = NEW
        with using(self.new):
            return self.cli("update", ok=ok)

    def legacy(self):
        ws = self.install()
        ledger = load_registry(ws)
        ledger.pop("generation")
        ledger["cases"] = [{
            "pr_url": PR, "review": {"kind": "legacy_unknown"},
            "legacy_projection": {"history": ["unresolved", "follow up"]},
            "legacy_public_comments": [{"url": PR + "#issuecomment-7"}],
            "lifecycle": {"outcome": "pending", "technical_result": "unknown", "next_action": "reviewer",
                          "author_action": "unknown", "pr_responsibility": "disputed", "fix_status": "unknown"},
            "evidence": ["review-materials/result.txt"], "draft": {"status": "unapproved"},
        }]
        ws.registry.write_bytes(b"\xef\xbb\xbf" + json.dumps(ledger).encode())
        ws.path("review-materials/result.txt").write_bytes(b"synthetic evidence")
        ReviewStore(ws).refresh_views()
        return ws

    def test_repeat_release_install_preserves_workspace_and_resumes_missing_seeds(self):
        ws = self.install()
        self.assertEqual(REPO, ws.settings["release"]["repository"])
        self.assertEqual(str(self.old), ws.settings["core_path"])
        ws.strategy.write_bytes(b"custom")
        ws.path("AGENTS.md").unlink()
        self.install()
        self.assertTrue(ws.path("AGENTS.md").exists())
        self.assertEqual(b"custom", ws.strategy.read_bytes())
        before = snapshot(self.root)
        self.install()
        self.assertEqual(before, snapshot(self.root))

    def test_setup_interrupted_after_settings_resumes_without_replacing_them(self):
        original = workspace.write_file

        def fail_registry(path, *args, **kwargs):
            if path.name == REGISTRY:
                raise OSError("disk full")
            return original(path, *args, **kwargs)

        with patch.object(workspace, "write_file", side_effect=fail_registry):
            self.cli("install", "--repo", REPO, ok=False)
        before = (self.root / SETTINGS).read_bytes()
        self.install()
        self.assertEqual(before, (self.root / SETTINGS).read_bytes())

    def test_development_is_never_switched_or_checked_online(self):
        result = self.cli("develop")
        self.assertEqual("development", result["status"])
        before = snapshot(self.root)
        self.assertEqual("development", self.cli("startup")["status"])
        self.assertIn("Development", self.update(ok=False)["error"])
        self.services.assert_not_called()
        self.assertEqual(before, snapshot(self.root))

    def test_empty_source_cannot_fall_back_to_development_or_relabel_a_release(self):
        self.cli("install", "--repo", "", ok=False)
        self.probe.assert_not_called()
        self.assertFalse(self.root.exists())
        self.install()
        before = snapshot(self.root)
        self.cli("develop", ok=False)
        self.assertEqual(before, snapshot(self.root))

    def test_release_home_and_private_data_cannot_overlap(self):
        for target in (self.home, self.home / "private", self.old / "private", self.base):
            with self.subTest(target), patch.object(self, "root", target):
                before = snapshot(self.base)
                self.cli("install", "--repo", REPO, ok=False)
                self.assertEqual(before, snapshot(self.base))
        self.probe.assert_not_called()

    def test_no_workspace_or_install_on_prerequisite_failure_or_nonrelease_source(self):
        self.probe.return_value = {"ready": False, "checks": {"git": {"ok": False}}}
        self.assertEqual("blocked", self.cli("install", "--repo", REPO, ok=False)["status"])
        self.services.assert_not_called()
        self.probe.return_value = {"ready": True}
        for key, value in (("latest", NEW), ("head", "f" * 40), ("dirty", " M WORKFLOW.md"), ("branch", "main")):
            with self.subTest(key), patch.object(self, key, value):
                self.cli("install", "--repo", REPO, ok=False)
        self.assertFalse(self.root.exists())

    def test_bad_metadata_never_selects_a_release(self):
        for overrides in ({"draft": True}, {"prerelease": True}, {"published_at": None},
                          {"html_url": "https://github.com/another/quota-karma/releases/tag/" + NEW}):
            with self.subTest(overrides), patch.object(releases, "_output", return_value=metadata(**overrides)):
                with self.assertRaises(ValueError):
                    releases.latest(REPO)
        for tag in ("v1.2.3-rc.1", "v01.2.3", "v1.2", "main", "1.2.3", None):
            with self.subTest(tag), self.assertRaises(ValueError):
                releases.version(tag)
        self.services.assert_not_called()

    def test_version_notification_is_due_at_seven_days_without_installing(self):
        ws = self.install()
        before = snapshot(self.root)
        self.assertEqual("not_due", self.cli("startup")["status"])
        self.services.assert_not_called()
        self.assertEqual("no_upgrade", releases.check_update(ws, now=START)["status"])
        self.latest = NEW
        boundary = START + timedelta(days=7)
        result = releases.check_update(ws, now=boundary - timedelta(microseconds=1))
        self.assertEqual("not_due", result["status"])
        self.assertEqual(boundary.isoformat(), result["next_check"])
        self.assertEqual(1, self.services.call_count)
        self.assertEqual("available", releases.check_update(ws, now=boundary)["status"])
        self.assertEqual(2, self.services.call_count)
        self.assertEqual("available", self.cli("check-update")["status"])
        after = snapshot(self.root)
        del after[Path(releases.CHECK_STATE)]
        self.assertEqual(before, after)

    def test_offline_is_unverified_and_never_claims_the_installed_version_is_current(self):
        ws = self.install()
        with patch.object(releases, "latest", side_effect=subprocess.TimeoutExpired("gh", 10)):
            self.assertEqual("unverified", releases.check_update(ws, now=START)["status"])
        self.assertEqual("unverified", releases.check_update(ws, now=START + timedelta(days=1))["last_check"])
        self.services.assert_not_called()
        self.assertEqual("no_upgrade", releases.check_update(ws, requested=True, now=START)["status"])
        self.assertFalse(check_views(ws, load_registry(ws)))

    def test_active_review_skips_network_and_defers_switch(self):
        ws = self.install()
        begin(ws)
        before = snapshot(self.root)
        self.assertEqual("deferred", self.cli("startup")["status"])
        self.assertEqual("deferred", self.cli("check-update")["status"])
        self.assertIn("Review in progress", self.update(ok=False)["error"])
        self.services.assert_not_called()
        self.assertEqual(before, snapshot(self.root))

    def test_new_review_during_lookup_suppresses_the_reminder(self):
        ws = self.install()

        def lookup(repo):
            begin(ws)
            return NEW

        with patch.object(releases, "latest", side_effect=lookup):
            result = releases.check_update(ws, requested=True)
        self.assertEqual("deferred", result["status"])
        self.assertNotIn("latest", result)
        ReviewStore(ws).active(PR)

    def test_downgrade_and_replacement_by_another_repository_are_rejected(self):
        ws = self.install()
        with self.assertRaisesRegex(ValueError, "newer release"):
            migration.activate(self.root, dict(ws.settings["release"], tag="v0.8.0"))
        with using(self.new), self.assertRaisesRegex(ValueError, "installed repository"):
            migration.activate(self.root, dict(ws.settings["release"], repository="other/quota-karma", tag=NEW))
        self.assertEqual(ws.settings, read_settings(self.root))

    def test_review_start_during_preflight_prevents_activation(self):
        ws = self.install()

        def start_in_old_core(*args):
            with using(self.old):
                begin(ws)
            return {"ready": True}

        self.probe.side_effect = start_in_old_core
        self.assertIn("Review in progress", self.update(ok=False)["error"])
        self.assertEqual(self.old, Path(read_settings(self.root)["core_path"]))
        ReviewStore(ws).active(PR)

    def test_switch_keeps_custom_strategy_unknown_settings_and_case_bytes_blocks_old_writer(self):
        ws = self.install()
        ws.path("custom.md").write_bytes(b"custom strategy")
        settings = dict(ws.settings, strategy="custom.md", language="fr", custom={"unknown": ["keep"]})
        ws.path(SETTINGS).write_text(as_json(settings), encoding="utf-8")
        begin(ws)
        ReviewStore(ws).user_stop(PR, reason="Break")
        stale = ReviewStore(ws)
        before = snapshot(self.root)
        result = self.update()
        self.assertIsNone(result["backup"])
        self.assertEqual((OLD, NEW), (result["previous"], result["current"]))
        with self.assertRaisesRegex(ValueError, "different core"):
            stale.save()
        with self.assertRaisesRegex(ValueError, "different core"):
            stale.refresh_views()
        with using(self.new):
            current = Workspace.open(self.root)
            self.assertEqual("not_due", self.cli("startup")["status"])
            self.assertEqual("fr", current.settings["language"])
            self.assertEqual(settings["custom"], current.settings["custom"])
            self.assertEqual(b"custom strategy", current.strategy.read_bytes())
            self.assertEqual("user_stopped", ReviewStore(current).current(PR)["status"]["kind"])
            self.assertFalse(check_views(current, load_registry(current)))
        after = snapshot(self.root)
        self.assertNotEqual(before.pop(Path(SETTINGS)), after.pop(Path(SETTINGS)))
        self.assertEqual(before, after)

    def test_migration_preserves_history_pending_state_and_links_with_byte_exact_backup(self):
        ws = self.legacy()
        before = snapshot(self.root)
        result = self.update()
        backup = Path(result["backup"])
        self.assertTrue(backup.is_relative_to(self.root))
        for name in (REGISTRY, SETTINGS):
            self.assertEqual(before[Path(name)], (backup / name).read_bytes())
        with using(self.new):
            new = Workspace.open(self.root)
            expected = json.loads(before[Path(REGISTRY)])
            self.assertEqual(dict(expected, generation=0), load_registry(new))
            self.assertFalse(check_views(new, load_registry(new)))
        for name, content in before.items():
            if name.name not in (REGISTRY, SETTINGS):
                self.assertEqual(content, ws.path(name).read_bytes())
        self.assertFalse(ws.path(PENDING).exists())

    def test_follow_up_only_migration_backs_up_and_preserves_confirmation(self):
        ws = self.legacy()
        ledger = load_registry(ws)
        ledger["generation"] = 17
        life = ledger["cases"][0]["lifecycle"]
        life.update(next_action="none", outcome="confirmed", technical_result="confirmed")
        original = as_json(ledger).encode()
        ws.registry.write_bytes(original)
        ReviewStore(ws).refresh_views()
        result = self.update()
        self.assertEqual(original, (Path(result["backup"]) / REGISTRY).read_bytes())
        life["outcome"] = "closed"
        with using(self.new):
            new = Workspace.open(self.root)
            self.assertEqual(ledger, json.loads(new.registry.read_bytes()))
            self.assertFalse(check_views(new, load_registry(new)))

    def test_reject_changed_history_even_if_it_still_validates(self):
        self.legacy()
        before = snapshot(self.root)

        def lose_history(data):
            data["cases"][0]["legacy_projection"]["history"].clear()
            return dict(data, generation=0)

        with patch.object(migration, "_migrate", side_effect=lose_history):
            self.assertIn("changed case history", self.update(ok=False)["error"])
        self.assertEqual(before, snapshot(self.root))

    def test_preserve_a_manual_settings_edit_during_validation(self):
        ws = self.legacy()
        changed = dict(ws.settings, language="es")
        original = ws.registry.read_bytes()
        render = migration.render_views

        def edit_preferences(data):
            ws.path(SETTINGS).write_text(as_json(changed), encoding="utf-8")
            return render(data)

        with patch.object(migration, "render_views", side_effect=edit_preferences):
            self.assertIn("changed during validation", self.update(ok=False)["error"])
        self.assertEqual(changed, read_settings(self.root))
        self.assertEqual(original, ws.registry.read_bytes())

    def test_unsupported_schema_or_handwritten_list_is_left_alone(self):
        ws = self.install()
        original = ws.registry.read_bytes()
        ws.registry.write_bytes(as_json(dict(load_registry(ws), schema_version=400)).encode())
        before = snapshot(self.root)
        self.assertIn("schema", self.update(ok=False)["error"])
        self.assertEqual(before, snapshot(self.root))
        ws.registry.write_bytes(original)
        ws.path("PR-review-log.md").write_bytes(b"custom")
        before = snapshot(self.root)
        self.assertIn("PR-review-log.md", self.update(ok=False)["error"])
        self.assertEqual(before, snapshot(self.root))

    def fail_activation(self, ws):
        def fail_switch(path, contents, **kwargs):
            if path == ws.path(SETTINGS):
                self.assertTrue(ws.path(PENDING).is_file())
                self.assertIn("generation", ws.read_json(REGISTRY))
                raise OSError("cannot switch")
            workspace.write_file(path, contents, **kwargs)

        with patch.object(migration, "write_file", side_effect=fail_switch):
            return self.update(ok=False)

    def test_activation_failure_restores_the_previous_pair_and_leaves_a_backup(self):
        ws = self.legacy()
        before = snapshot(self.root)
        self.assertIn("cannot switch", self.fail_activation(ws)["error"])
        for name, content in before.items():
            self.assertEqual(content, ws.path(name).read_bytes())
        self.assertTrue(ws.path("backups").is_dir())
        self.assertFalse(check_views(ws, load_registry(Workspace.open(self.root))))
        self.assertEqual("updated", self.update()["status"])

    def test_backup_failure_leaves_authoritative_files_and_workspace_usable(self):
        ws = self.legacy()
        before = snapshot(self.root)

        def fail_backup(path, contents, **kwargs):
            if path.name == REGISTRY and (self.root / "backups") in path.parents:
                raise OSError("backup disk full")
            workspace.write_file(path, contents, **kwargs)

        with patch.object(migration, "write_file", side_effect=fail_backup):
            self.assertIn("disk full", self.update(ok=False)["error"])
        for name, content in before.items():
            self.assertEqual(content, ws.path(name).read_bytes())
        self.assertFalse(ws.path(PENDING).exists())
        self.assertFalse(check_views(ws, load_registry(Workspace.open(self.root))))

    def test_recovery_after_switch_requires_the_previous_core_and_original_bytes(self):
        ws = self.legacy()
        before = snapshot(self.root)

        def interrupted(path, contents, **kwargs):
            workspace.write_file(path, contents, **kwargs)
            if path == ws.path(SETTINGS):
                raise OSError("interrupted after switch")

        with patch.object(migration, "write_file", side_effect=interrupted), \
                patch.object(migration, "_restore_locked", side_effect=OSError("interrupted")):
            self.update(ok=False)
        self.assertEqual(str(self.new), read_settings(self.root)["core_path"])
        with using(self.new):
            with self.assertRaisesRegex(ValueError, "recover"):
                Workspace.open(self.root)
            (self.old / "VERSION").write_text("0.0.0", encoding="utf-8")
            self.cli("recover", ok=False)
            self.assertTrue(ws.path(PENDING).is_file())
            self.assertEqual(str(self.new), read_settings(self.root)["core_path"])
            (self.old / "VERSION").write_text(OLD[1:], encoding="utf-8")
            self.assertEqual("restored", self.cli("recover")["status"])
        self.assertEqual(before[Path(REGISTRY)], Workspace.open(self.root).registry.read_bytes())
        self.assertEqual(before[Path(SETTINGS)], ws.path(SETTINGS).read_bytes())

    def test_interrupted_migration_requires_recovery_and_detects_later_edits(self):
        ws = self.legacy()
        before = snapshot(self.root)
        with patch.object(migration, "_restore_locked", side_effect=OSError("interrupted")):
            self.fail_activation(ws)
        with self.assertRaisesRegex(ValueError, "recover"):
            Workspace.open(self.root)
        saved = ws.registry.read_bytes()
        ws.registry.write_bytes(b"unexpected edit")
        self.assertIn("manual recovery", self.cli("recover", ok=False)["error"])
        self.assertEqual(b"unexpected edit", ws.registry.read_bytes())
        ws.registry.write_bytes(saved)
        self.assertEqual("restored", self.cli("recover")["status"])
        self.assertEqual(before[Path(REGISTRY)], Workspace.open(self.root).registry.read_bytes())
        self.assertFalse(ws.path(PENDING).exists())
        self.cli("recover", ok=False)
