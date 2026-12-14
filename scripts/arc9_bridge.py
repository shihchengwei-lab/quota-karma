"""Read the installed arc9 launch settings and run one authorized review."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib


DEFAULT_TIMEOUT_SECONDS = 900
WINDOWS_CLEANUP_SECONDS = 60


def validate_timeout(seconds: int) -> None:
    # Windows waits take a DWORD in milliseconds. Reserve INFINITE and the cleanup window.
    if type(seconds) is not int or seconds < 1 or (seconds + WINDOWS_CLEANUP_SECONDS) * 1000 >= 0xFFFFFFFF:
        raise ValueError("Choose a positive whole-second arc9 timeout within the process wait limit.")


def review_deadline(seconds: int, *, windows: bool) -> tuple[list[str], int]:
    """Windows arc9 owns its worker deadline. POSIX uses the process group deadline."""
    validate_timeout(seconds)
    if windows:
        return ["--timeout-seconds", str(seconds)], seconds + WINDOWS_CLEANUP_SECONDS
    return [], seconds


def skill_path(directory: Path | None) -> Path:
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (directory or home / "skills/arc9").expanduser().resolve()


def _launch_settings(command: list[str]) -> dict:
    """Read the arguments selected by arc9. There are no Quota Karma model defaults."""
    if not isinstance(command, list) or command[1:2] != ["exec"]:
        raise ValueError("Unrecognized arc9 command.")
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("-m", "--model", action="append")
    parser.add_argument("-c", "--config", action="append", default=[])
    parser.add_argument("--sandbox")
    parser.add_argument("--ignore-user-config", action="store_true")
    options, _ = parser.parse_known_args(command[2:])
    if not options.ignore_user_config or options.sandbox != "read-only" or len(options.model or []) != 1:
        raise ValueError("arc9 must select an explicit model and a read-only review.")
    # Other CLI overrides may be unquoted values, not TOML documents.
    keys = {"model", "model_reasoning_effort", "service_tier"}
    config = tomllib.loads("\n".join(entry for entry in options.config if entry.partition("=")[0].strip() in keys))
    settings = {"model": options.model[0], "effort": config.get("model_reasoning_effort"),
                "tier": config.get("service_tier")}
    if "model" in config or not all(isinstance(value, str) and value.strip() for value in settings.values()):
        raise ValueError("Cannot establish a single set of arc9 model settings.")
    return settings


def _inspect_only(runner: Path) -> None:
    """Disposable interpreter only. arc9 currently has no settings subcommand."""
    def no_execution(event, args):
        if event in {"subprocess.Popen", "os.system", "os.exec", "socket.connect"}:
            raise RuntimeError("The settings probe cannot launch processes or connect to services.")

    sys.addaudithook(no_execution)

    class Captured(BaseException):
        pass

    def capture(command, **kwargs):
        raise Captured(_launch_settings(command))

    # Stop at the point where this version of arc9 would start Codex. Never
    # install this replacement in the review process or in the caller.
    subprocess.run = capture
    module = runpy.run_path(str(runner))
    try:
        module["review_answer"]("Settings check only.")
    except Captured as call:
        print(json.dumps(call.args[0]))
    else:
        raise ValueError("No arc9 launch command was observed.")


def settings(skill: Path) -> dict:
    runner = skill / "scripts/run_review.py"
    if not runner.is_file() or not (skill / "references/review.md").is_file():
        raise ValueError("Locate the complete installed arc9 skill with --arc9.")
    with TemporaryDirectory() as scratch:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), str(runner)],
            cwd=scratch, stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
        )
    if result.returncode:
        raise ValueError("Cannot verify arc9 settings. Check its runner and explicit Codex model before reviewing.")
    values = json.loads(result.stdout)
    if not isinstance(values, dict) or set(values) != {"model", "effort", "tier"}:
        raise ValueError("Incomplete arc9 launch settings.")
    return values


def _run(runner: Path, payload: bytes, seconds: int) -> dict:
    options, deadline = review_deadline(seconds, windows=os.name == "nt")
    with TemporaryDirectory() as scratch:
        with subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", str(runner), *options],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=scratch, start_new_session=os.name != "nt",
        ) as child:
            try:
                output, _ = child.communicate(payload, timeout=deadline)
            except BaseException:
                if os.name == "nt":
                    child.kill()
                else:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                child.wait()
                raise
    try:
        result = json.loads(output)
    except ValueError as exc:
        raise ValueError("arc9 returned no readable review. The attempt is spent.") from exc
    if not isinstance(result, dict) or child.returncode or result.get("status") != "completed":
        reason = result.get("reason") if isinstance(result, dict) else None
        raise ValueError(str(reason or "arc9 did not complete the review."))
    return result


def review(skill: Path, payload: bytes, expected: dict, *,
           timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> dict:
    """Use the unmodified skill entry point and require its answer for these materials."""
    from materials_contract import materials_sha256

    materials = json.loads(payload)["materials"]
    contract = hashlib.sha256((skill / "references/review.md").read_bytes()).hexdigest()
    result = _run(skill / "scripts/run_review.py", payload, timeout_seconds)
    snapshot = result.get("snapshot")
    if (not isinstance(snapshot, dict) or snapshot.get("materials_sha256") != materials_sha256(materials)
            or snapshot.get("scope") != sorted(set(materials["scope"])) or snapshot.get("omitted_paths") != []
            or snapshot.get("base_contract_sha256") != contract or snapshot.get("contract_sha256") != contract
            or not isinstance(result.get("answer"), str) or not result["answer"].strip()):
        raise ValueError("Incomplete arc9 response or a different material or contract snapshot.")
    if settings(skill) != expected:
        raise ValueError("arc9 settings changed during the review. Do not accept this answer.")
    return result


if __name__ == "__main__":
    _inspect_only(Path(sys.argv[1]))
