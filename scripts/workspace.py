"""Private paths have one explicit owner. Never infer a workspace from cwd."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator

CORE = Path(__file__).resolve().parents[1]
SETTINGS = "settings.json"
REGISTRY = "review-cases.json"
MARKER = "quota-karma-workspace-v1"
PENDING = ".review-state/pending-update.json"


def separate_root(directory: Path, core: Path | None = None) -> Path:
    core = core or CORE
    directory = Path(directory).expanduser()
    if not directory.is_absolute():
        raise ValueError("Supply the absolute path of a private workspace.")
    root = directory.resolve()
    if root.is_relative_to(core) or core.is_relative_to(root):
        raise ValueError("The private workspace and public core must be separate directories.")
    return root


def inside(root: Path, name: Path | str) -> Path:
    """Reject aliases, parent traversal and links before touching the target."""
    path = root / name
    if not path.is_relative_to(root) or path == root or ".." in path.parts:
        raise ValueError("Path must stay inside the private workspace.")
    relative = path.relative_to(root)
    if os.name == "nt" and any(":" in part or part.endswith((".", " ")) for part in relative.parts):
        raise ValueError("Invalid workspace path component.")
    if root.resolve() != root or path.resolve() != path or path.is_symlink():
        raise ValueError("Workspace paths must not use links or aliases.")
    if path.is_file() and path.stat().st_nlink != 1:
        raise ValueError("Workspace files cannot be shared through hard links.")
    return path


def write_file(path: Path, text: str | bytes, *, replace: bool = False) -> None:
    """Install a complete file. Never overwrite existing user content by default."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="wb", delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(text.encode("utf-8") if isinstance(text, str) else text)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if replace:
            os.replace(temp, path)
        elif os.name == "nt":
            # On Windows rename refuses an existing target, even without hard links.
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def as_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def read_settings(root: Path) -> dict:
    path = inside(root, SETTINGS)
    if not path.is_file():
        raise ValueError("Workspace not initialized. Run workspace setup first.")
    return parse_settings(path.read_bytes())


def parse_settings(raw: bytes) -> dict:
    settings = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(settings, dict) or settings.get("format") != MARKER:
        raise ValueError("Unrecognized workspace settings.")
    for key in ("core_path", "strategy"):
        if not isinstance(settings.get(key), str) or not settings[key].strip():
            raise ValueError(f"Missing {key} in workspace settings.")
    return settings


@contextmanager
def registry_lock(root: Path) -> Iterator[None]:
    """Serialize case commits and changes of the active core on the same file."""
    with inside(root, REGISTRY + ".lock").open("a+b") as handle:
        if not handle.tell():
            handle.write(b"0")
            handle.flush()
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class Workspace:
    """Resolve private data only through an initialized, explicitly selected root."""

    def __init__(self, directory: Path):
        self.root = separate_root(directory)
        self.settings = read_settings(self.root)
        if self.settings.get("core_path") != str(CORE):
            raise ValueError("This workspace belongs to a different core installation.")
        if self.path(PENDING).exists():
            raise ValueError("Interrupted update. Run setup.py recover before continuing.")
        self.strategy = self.path(self.settings["strategy"])

    @contextmanager
    def locked(self) -> Iterator[None]:
        with registry_lock(self.root):
            # A process may have opened this workspace before another core took over.
            Workspace.open(self.root)
            yield

    @classmethod
    def open(cls, directory: Path) -> Workspace:
        ws = cls(directory)
        if not ws.registry.is_file():
            raise ValueError("Registry missing. Recover it or finish initialization.")
        return ws

    @classmethod
    def initialize(cls, directory: Path, initial_registry: dict, *, release: dict | None = None) -> Workspace:
        root = separate_root(directory)
        if any((parent / SETTINGS).is_file() and (parent / REGISTRY).exists()
               for parent in root.parents):
            raise ValueError("Do not nest private workspaces.")
        root.mkdir(parents=True, exist_ok=True)
        settings = inside(root, SETTINGS)
        if not settings.exists():
            if any(root.iterdir()):
                raise ValueError("Choose an empty directory. Existing data will not be adopted.")
            initial = {"format": MARKER, "core_path": str(CORE), "strategy": "strategy.md", "language": "auto"}
            if release is not None:
                initial["release"] = release
            write_file(settings, as_json(initial))
        ws = cls(root)
        if release is not None:
            pinned = ws.settings.get("release")
            if not isinstance(pinned, dict) or any(pinned.get(k) != release[k] for k in ("repository", "tag", "commit")):
                raise ValueError("Existing workspace has a different installation. Check its active core.")
        if not ws.registry.exists():
            if any(p.name != SETTINGS for p in root.iterdir()):
                raise ValueError("Missing registry in an existing workspace. Restore a backup.")
            write_file(ws.registry, as_json(initial_registry))
        for name in ("review-materials", "repro", ".review-state", "reports"):
            ws.path(name).mkdir(exist_ok=True)
        seeds = {
            "AGENTS.md": (
                "# Quota Karma workspace\n\n"
                "At startup read core_path from settings.json and follow AGENTS.md there, "
                "including the update check. Never switch cores without a user request. "
                "Pass this workspace's absolute path to every tool. Read the user's local strategy "
                "from the strategy setting. Keep all private material here.\n"
            ),
            "strategy.md": (
                "# Personal preferences\n\nStart with the core's strategies/default.md. "
                "Add preferences here in your own language.\n"
            ),
            ".gitignore": "# Private Quota Karma data\n*\n",
        }
        for name, contents in seeds.items():
            path = ws.path(name)
            if not path.exists():
                write_file(path, contents)
            elif not path.is_file():
                raise ValueError(f"Expected a file at {name}.")
        if not ws.strategy.is_file():
            raise ValueError("The selected local strategy does not exist.")
        return ws

    def path(self, name: Path | str) -> Path:
        return inside(self.root, name)

    def material(self, name: Path | str) -> Path:
        path = self.path(name)
        area = self.path("review-materials")
        if path == area or not path.is_relative_to(area):
            raise ValueError("Material output must be a file under review-materials/.")
        return path

    @property
    def registry(self) -> Path:
        return self.path(REGISTRY)

    def read_json(self, name: Path | str):
        return json.loads(self.path(name).read_text(encoding="utf-8-sig"))

    def create_json(self, name: Path | str, data: object) -> Path:
        path = self.path(name)
        try:
            write_file(path, as_json(data))
        except FileExistsError:
            if self.read_json(path) != data:
                raise ValueError("Refusing to overwrite a different snapshot.")
        return path

    def replace_generated(self, name: Path | str, text: str) -> None:
        write_file(self.path(name), text, replace=True)
