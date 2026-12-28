"""Replay a review observation in a local, pinned Docker image.

The caller supplies an image built from the reviewed commit. No host files,
credentials, or network are made available to the case being replayed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from pathlib import Path
from finding_evidence import checked_results
from workspace import Workspace
from uuid import uuid4


IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
MAX_OUTPUT = 128 * 1024


def docker_command() -> list[str]:
    if sys.platform == "win32" and not shutil.which("docker") and shutil.which("wsl"):
        # Use the user's default WSL distribution and account.
        return ["wsl", "--exec", "docker"]
    return ["docker"]


def preflight(report: dict, *, require_image: bool = False) -> dict:
    """Derive the runner-owned replay contract before build or execution."""
    head = report.get("head_commit")
    if not isinstance(head, str) or not COMMIT.fullmatch(head):
        raise ValueError("Expected a full lowercase head commit")
    verification = report.get("verification")
    checked_results(verification)
    replay = report.get("verification", {}).get("replay")
    if not isinstance(replay, dict):
        raise ValueError("An isolated replay is required")
    image_id = replay.get("image_id")
    argv = replay.get("argv")
    timeout = replay.get("timeout_seconds", 300)
    if require_image and (not isinstance(image_id, str) or not IMAGE_ID.fullmatch(image_id)):
        raise ValueError("Expected a full Docker image ID")
    if image_id is not None and (not isinstance(image_id, str) or not IMAGE_ID.fullmatch(image_id)):
        raise ValueError("Expected a full Docker image ID")
    if not isinstance(argv, list) or not argv or any(not isinstance(arg, str) or not arg for arg in argv):
        raise ValueError("Expected a nonempty argument list")
    if type(timeout) is not int or not 1 <= timeout <= 1800:
        raise ValueError("Timeout must be between 1 and 1800 seconds")
    return {
        "valid": True, "required_revision": head, "argv": argv, "timeout_seconds": timeout,
        "runtime": {"network": "none", "pull": "never", "capabilities": "none",
                    "pids": 512, "memory": "8g", "cpus": 4, "max_output_bytes": MAX_OUTPUT},
        "output": {"encoding": "utf-8", "last_line": "json", "fields": ["expected", "actual"]},
    }


# JUnit 4 TextListener prints a duration immediately before its result summary.
_JUNIT_TIME = re.compile(
    r"^Time: ([0-9]+(?:\.[0-9]+)?)\r?\n"
    r"(?=There (?:was 1 failure|were [0-9]+ failures):\r?$|\r?\nOK \([0-9]+ tests?\)\r?$)", re.M)


def for_comparison(previous, current):
    """Compare against a pinned receipt without changing either run's evidence."""
    before, after = previous.get("stdout", ""), current.get("stdout", "")
    if before == after or not re.match(r"JUnit version 4\.[0-9.]+\r?\n", after):
        return current
    times = list(_JUNIT_TIME.finditer(after))
    original = list(_JUNIT_TIME.finditer(before))
    if len(times) != 1 or len(original) != 1:
        return current
    start, end = times[0].span(1)
    if after[:start] + original[0][1] + after[end:] != before:
        return current
    if hashlib.sha256(after.encode()).hexdigest() != current.get("stdout_sha256"):
        return current
    return {**current, "stdout": before, "stdout_sha256": hashlib.sha256(before.encode()).hexdigest()}


def verify(report: dict, *, engine: list[str] | None = None, scratch: Path | None = None) -> dict:
    """Run one assertion and return the observed result for finding approval."""
    contract = preflight(report, require_image=True)
    replay = report["verification"]["replay"]
    image_id, argv, timeout = replay["image_id"], contract["argv"], contract["timeout_seconds"]
    head = contract["required_revision"]
    docker = engine if engine is not None else docker_command()
    try:
        inspection = subprocess.run([*docker, "image", "inspect", image_id],
                                    capture_output=True, timeout=30)
        if inspection.returncode:
            detail = inspection.stderr.decode("utf-8", errors="replace").strip()[-500:]
            raise ValueError(detail or "Docker could not inspect the image")
        image = json.loads(inspection.stdout)[0]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError) as exc:
        raise ValueError(f"Image inspection failed: {exc}") from exc
    if image.get("Id") != image_id:
        raise ValueError("Image ID mismatch")
    revision = (image.get("Config") or {}).get("Labels") or {}
    if revision.get("org.opencontainers.image.revision") != head:
        raise ValueError("Image revision label does not match the reviewed commit")

    name = "pr-review-repro-" + uuid4().hex
    command = [
        *docker, "run", "--rm", "--pull", "never", "--name", name,
        "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--pids-limit", "512", "--memory", "8g", "--cpus", "4", image_id, *argv,
    ]
    with TemporaryDirectory(dir=scratch) as directory:
        stdout_path, stderr_path = Path(directory) / "stdout", Path(directory) / "stderr"
        process = None
        try:
            with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                           stdout=stdout, stderr=stderr)
                deadline = time.monotonic() + timeout
                while process.poll() is None:
                    if stdout_path.stat().st_size > MAX_OUTPUT or stderr_path.stat().st_size > MAX_OUTPUT:
                        raise ValueError("Replay exceeded 128 KiB")
                    if time.monotonic() >= deadline:
                        raise ValueError(f"Replay exceeded {timeout} seconds")
                    time.sleep(0.1)
                returncode = process.returncode
        except (OSError, ValueError) as exc:
            try:
                subprocess.run([*docker, "rm", "-f", name], capture_output=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                pass
            if process is not None and process.poll() is None:
                try:
                    process.kill()
                    process.wait(timeout=5)
                except (OSError, subprocess.SubprocessError):
                    pass
            if isinstance(exc, OSError):
                raise ValueError(f"Could not start isolated replay: {exc}") from exc
            raise
        if stdout_path.stat().st_size > MAX_OUTPUT or stderr_path.stat().st_size > MAX_OUTPUT:
            raise ValueError("Replay exceeded 128 KiB")
        stdout = stdout_path.read_bytes()
        stderr = stderr_path.read_bytes()
    if returncode != 0:
        message = stderr.decode("utf-8", errors="replace").strip()[-500:]
        raise ValueError(f"Replay exited with code {returncode}: {message}")
    try:
        lines = stdout.decode("utf-8").splitlines()
        observation = json.loads(next(line for line in reversed(lines) if line.strip()))
    except (UnicodeError, StopIteration, ValueError) as exc:
        raise ValueError("Expected a final UTF-8 JSON line with expected and actual fields") from exc
    expected, actual = report["verification"]["expected"], report["verification"]["result"]
    if (not isinstance(observation, dict) or not {"expected", "actual"} <= observation.keys()
            or json.dumps([observation["expected"], observation["actual"]], sort_keys=True, allow_nan=False)
            != json.dumps([expected, actual], sort_keys=True, allow_nan=False)):
        raise ValueError("Replay differs from the reported results")
    return {
        "verified": True, "head_commit": head, "image_id": image_id, "argv": argv,
        "expected": expected, "actual": actual,
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "stdout": stdout.decode("utf-8"), "stderr": stderr.decode("utf-8", errors="replace"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("action", choices=("preflight", "verify"))
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        ws = Workspace.open(args.workspace)
        report = ws.read_json(args.report)
        result = (preflight(report) if args.action == "preflight"
                  else verify(report, scratch=ws.path(".review-state")))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
