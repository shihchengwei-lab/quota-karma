import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from repro_runner import preflight, verify  # noqa: E402


HEAD = "a" * 40
IMAGE = "sha256:" + "1" * 64


def report():
    return {
        "head_commit": HEAD,
        "verification": {
            "expected": "one row", "result": "two rows",
            "replay": {"image_id": IMAGE, "argv": ["python", "/work/repro.py"]},
        },
    }


class FakeProcess:
    def __init__(self, command, *, stdout, stderr, stdin=None, line=b'', returncode=0):
        self.command = command
        self.returncode = returncode
        stdout.write(line)
        stdout.flush()

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class ReproRunnerTest(unittest.TestCase):
    def test_windows_uses_existing_docker_before_default_wsl(self):
        from repro_runner import docker_command
        with patch("repro_runner.sys.platform", "win32"):
            with patch("repro_runner.shutil.which", return_value="docker.exe"):
                self.assertEqual(["docker"], docker_command())
            with patch("repro_runner.shutil.which", side_effect=lambda tool: tool == "wsl"):
                self.assertEqual(["wsl", "--exec", "docker"], docker_command())

    def test_preflight_rejects_missing_oracle_before_docker(self):
        case = report()
        case["verification"]["result"] = case["verification"]["expected"]
        with patch("repro_runner.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "oracle"):
                verify(case, engine=["docker"])
        run.assert_not_called()

    def test_preflight_derives_fixed_runtime_contract_without_image(self):
        case = report()
        del case["verification"]["replay"]["image_id"]
        contract = preflight(case)
        self.assertEqual("none", contract["runtime"]["network"])
        self.assertEqual(HEAD, contract["required_revision"])
        self.assertEqual(["expected", "actual"], contract["output"]["fields"])

    def test_runs_only_pinned_image_without_host_mount_or_network(self):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            inspection = [{"Id": IMAGE, "Config": {"Labels": {
                "org.opencontainers.image.revision": HEAD,
            }}}]
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(inspection).encode())

        def popen(command, **kwargs):
            calls.append(command)
            return FakeProcess(command, **kwargs, line=b'{"expected":"one row","actual":"two rows"}\n')

        with patch("repro_runner.subprocess.run", side_effect=run), patch("repro_runner.subprocess.Popen", side_effect=popen):
            result = verify(report(), engine=["docker"])
        self.assertTrue(result["verified"])
        self.assertEqual(IMAGE, result["image_id"])
        command = calls[1]
        self.assertIn("--network", command)
        self.assertEqual("none", command[command.index("--network") + 1])
        self.assertIn("--pull", command)
        self.assertEqual("never", command[command.index("--pull") + 1])
        self.assertNotIn("--volume", command)
        self.assertNotIn("--mount", command)
        self.assertEqual([IMAGE, "python", "/work/repro.py"], command[-3:])

    def test_wrong_revision_stops_before_execution(self):
        inspection = [{"Id": IMAGE, "Config": {"Labels": {
            "org.opencontainers.image.revision": "b" * 40,
        }}}]
        with patch("repro_runner.subprocess.run", return_value=subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(inspection).encode(),
        )) as run:
            with self.assertRaisesRegex(ValueError, "revision label"):
                verify(report(), engine=["docker"])
        run.assert_called_once()

    def test_output_mismatch_does_not_verify_the_claim(self):
        def run(command, **kwargs):
            if command[1:3] == ["image", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=json.dumps([{
                    "Id": IMAGE, "Config": {"Labels": {"org.opencontainers.image.revision": HEAD}},
                }]).encode())
            self.fail("Docker run should use Popen")

        def popen(command, **kwargs):
            return FakeProcess(command, **kwargs, line=b'{"expected":"one row","actual":"one row"}\n')

        with patch("repro_runner.subprocess.run", side_effect=run), patch("repro_runner.subprocess.Popen", side_effect=popen):
            with self.assertRaisesRegex(ValueError, "differs from"):
                verify(report(), engine=["docker"])

    def test_replay_preserves_zero_and_rejects_missing_or_differently_typed_values(self):
        case = report()
        case["verification"].update(expected=0, result=3)
        inspection = [{"Id": IMAGE, "Config": {"Labels": {"org.opencontainers.image.revision": HEAD}}}]
        with patch("repro_runner.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, stdout=json.dumps(inspection).encode())):
            for value in (0, False, "0", None):
                row = {"expected": value, "actual": 3}
                with self.subTest(value=value), patch("repro_runner.subprocess.Popen",
                        side_effect=lambda cmd, **kw: FakeProcess(cmd, **kw, line=json.dumps(row).encode())):
                    if type(value) is int:
                        self.assertTrue(verify(case, engine=["docker"])["verified"])
                    else:
                        with self.assertRaisesRegex(ValueError, "differs"):
                            verify(case, engine=["docker"])
            del case["verification"]["expected"]
            with self.assertRaisesRegex(ValueError, "Missing"):
                preflight(case)

    def test_timeout_stops_container(self):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            if command[1:3] == ["image", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=json.dumps([{
                    "Id": IMAGE, "Config": {"Labels": {"org.opencontainers.image.revision": HEAD}},
                }]).encode())
            return subprocess.CompletedProcess(command, 0)

        def popen(command, **kwargs):
            calls.append(command)
            return FakeProcess(command, **kwargs, returncode=None)

        case = report()
        case["verification"]["replay"]["timeout_seconds"] = 1
        with patch("repro_runner.subprocess.run", side_effect=run), patch("repro_runner.subprocess.Popen", side_effect=popen):
            with self.assertRaisesRegex(ValueError, "exceeded"):
                verify(case, engine=["docker"])
        self.assertEqual(["docker", "rm", "-f"], calls[-1][:3])

    def test_excess_output_stops_container(self):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            if command[1:3] == ["image", "inspect"]:
                return subprocess.CompletedProcess(command, 0, stdout=json.dumps([{
                    "Id": IMAGE, "Config": {"Labels": {"org.opencontainers.image.revision": HEAD}},
                }]).encode())
            return subprocess.CompletedProcess(command, 0)

        def popen(command, **kwargs):
            calls.append(command)
            return FakeProcess(command, **kwargs, line=b"x" * (128 * 1024 + 1), returncode=None)

        with patch("repro_runner.subprocess.run", side_effect=run), patch("repro_runner.subprocess.Popen", side_effect=popen):
            with self.assertRaisesRegex(ValueError, "exceeded 128 KiB"):
                verify(report(), engine=["docker"])
        self.assertEqual(["docker", "rm", "-f"], calls[-1][:3])


if __name__ == "__main__":
    unittest.main()
