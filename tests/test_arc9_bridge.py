"""Exercise real pipes and subprocesses with a synthetic skill and no account."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import arc9_bridge as bridge  # noqa: E402
from materials_contract import materials_sha256  # noqa: E402

MODEL = {"model": "fake-model", "effort": "test-effort", "tier": "test-tier"}
RUNNER = """
from pathlib import Path
import subprocess
import sys

def review_answer(prompt):
    subprocess.run(['fake-codex', 'exec', '--sandbox', 'read-only', '--ignore-user-config',
                    '-c', 'model_reasoning_effort="test-effort"', '-c', 'service_tier="test-tier"',
                    '-c', 'approval_policy=never', '--model', 'fake-model', '-'], input=prompt)

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    (root / 'received').write_bytes(sys.stdin.buffer.read())
    sys.stdout.buffer.write((root / 'reply').read_bytes())
"""


class Arc9BridgeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.skill = Path(temp.name) / "skill \u6e2c\u8a66"
        self.runner = self.skill / "scripts/run_review.py"
        self.runner.parent.mkdir(parents=True)
        self.runner.write_text(RUNNER, encoding="utf-8")
        (self.skill / "references").mkdir()
        (self.skill / "references/review.md").write_bytes(b"test contract")
        materials = {"text": "synthetic", "files": {"hello.py": "caf\u00e9"}, "scope": ["hello.py"]}
        self.payload = json.dumps({"materials": materials, "request": "Review"}, ensure_ascii=False).encode()
        contract = hashlib.sha256(b"test contract").hexdigest()
        self.snapshot = {"base_contract_sha256": contract, "contract_sha256": contract,
                         "scope": ["hello.py"], "omitted_paths": [], "materials_sha256": materials_sha256(materials)}
        self.result = {"status": "completed", "answer": "Counted.", "snapshot": self.snapshot}
        (self.skill / "reply").write_text(json.dumps(self.result), encoding="utf-8")

    def test_real_stdio_and_probe_do_not_confuse_a_preview_with_a_review(self):
        self.assertEqual(MODEL, bridge.settings(self.skill))
        self.assertFalse((self.skill / "received").exists())
        self.assertEqual(self.result, bridge.review(self.skill, self.payload, MODEL))
        self.assertEqual(self.payload, (self.skill / "received").read_bytes())

    def test_unknown_settings_do_not_trigger_any_default_or_start_a_process(self):
        self.runner.write_text(RUNNER.replace("'--model', 'fake-model',", ""), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Cannot verify"):
            bridge.settings(self.skill)
        self.assertFalse((self.skill / "received").exists())

    def test_changed_contract_materials_scope_and_incomplete_responses_are_rejected(self):
        for key in self.snapshot:
            response = dict(self.result, snapshot={**self.snapshot, key: "different"})
            with self.subTest(key), patch.object(bridge, "_run", return_value=response):
                with self.assertRaisesRegex(ValueError, "snapshot"):
                    bridge.review(self.skill, self.payload, MODEL)
        for output in (b"", b"[]", b'{"status":"blocked","reason":"synthetic timeout"}',
                       json.dumps(dict(self.result, answer="  ")).encode()):
            (self.skill / "reply").write_bytes(output)
            with self.subTest(output=output[:20]), self.assertRaises(ValueError):
                bridge.review(self.skill, self.payload, MODEL)

    def test_drift_during_execution_cannot_authorize_the_result(self):
        with self.assertRaisesRegex(ValueError, "settings changed"):
            bridge.review(self.skill, self.payload, dict(MODEL, tier="another"))

    def test_timeout_is_passed_only_where_supported_and_cleanup_follows_the_deadline(self):
        for seconds in (17, 900, 1500):
            self.assertEqual((["--timeout-seconds", str(seconds)], seconds + 60),
                             bridge.review_deadline(seconds, windows=True))
            self.assertEqual(([], seconds), bridge.review_deadline(seconds, windows=False))
        with patch.object(bridge.subprocess, "Popen") as launch:
            child = launch.return_value.__enter__.return_value
            child.communicate.return_value = json.dumps(self.result).encode(), b""
            child.returncode = 0
            bridge._run(self.runner, self.payload, 900)
            options, timeout = bridge.review_deadline(900, windows=os.name == "nt")
            self.assertEqual(options, launch.call_args.args[0][5:])
            child.communicate.assert_called_once_with(self.payload, timeout=timeout)

    def test_synthetic_runner_receives_override_and_unchanged_input(self):
        self.runner.write_text(RUNNER.replace(
            "root = Path(__file__)", "(Path(__file__).parents[1] / 'args').write_text(str(sys.argv[1:]))\n"
            "    root = Path(__file__)"), encoding="utf-8")
        bridge.review(self.skill, self.payload, MODEL, timeout_seconds=47)
        self.assertEqual(str(["--timeout-seconds", "47"] if os.name == "nt" else []),
                         (self.skill / "args").read_text())
        self.assertEqual(self.payload, (self.skill / "received").read_bytes())

    def test_outer_timeout_reaps_child_without_relaunch(self):
        with patch.object(bridge.subprocess, "Popen") as launch, patch.object(bridge.os, "killpg", create=True) as killpg:
            child = launch.return_value.__enter__.return_value
            child.communicate.side_effect = subprocess.TimeoutExpired("synthetic", 9)
            with self.assertRaises(subprocess.TimeoutExpired):
                bridge._run(self.runner, self.payload, 9)
            launch.assert_called_once()
            if os.name == "nt":
                child.kill.assert_called_once()
            else:
                killpg.assert_called_once_with(child.pid, bridge.signal.SIGKILL)
            child.wait.assert_called_once()
