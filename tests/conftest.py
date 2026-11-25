# pyright: reportUnusedFunction=false
import re
from contextvars import ContextVar
from pathlib import Path
from typing import Protocol

import _pytest.scope as _pytest_scope
import pytest
import sh
from scripts import release
from syrupy.assertion import SnapshotAssertion
from syrupy.extensions.amber import AmberSnapshotExtension
from typing_extensions import override

import fs_schema

setattr(_pytest_scope, "_ScopeName", str)  # noqa: B010  pytest-params 0.3.0, removed in pytest 9

PROJECT_ROOT = Path(__file__).resolve().parents[1]
git_root = sh.git.bake(_tty_out=False, _cwd=str(PROJECT_ROOT))


def refuse_foreign_install(installed: Path, this_src: Path) -> None:
    # Editable install lives in src/fs_schema. A wheel does not
    package = installed.parent
    if package.name == "fs_schema" and package.parent.name == "src" and package != this_src:
        raise pytest.UsageError(f"fs_schema loaded from {package}, this checkout is {this_src}")


refuse_foreign_install(Path(fs_schema.__file__).resolve(), PROJECT_ROOT / "src" / "fs_schema")

snapshot_root: ContextVar[str] = ContextVar("snapshot_root", default="")
_MISSING = object()


class Expect(Protocol):
    def __call__(self, value: object, kind: object = ...) -> None: ...


class StablePathExtension(AmberSnapshotExtension):
    @override
    def serialize(self, data: object, **kwargs: object) -> str:
        rendered = str(super().serialize(data, **kwargs))
        root = snapshot_root.get()
        if root:
            rendered = rendered.replace(root, "<root>")
        rendered = re.sub(r"<function [^<>]*(?:<[^<>]*>[^<>]*)?>", "<function>", rendered)
        return re.sub(r" at 0x[0-9a-fA-F]+", "", rendered)


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    return snapshot.use_extension(StablePathExtension)


@pytest.fixture
def expect(snapshot: SnapshotAssertion) -> Expect:
    def check(value: object, kind: object = _MISSING) -> None:
        if kind is not _MISSING:
            assert isinstance(kind, type)
            assert isinstance(value, kind)
        if not isinstance(value, str | list | tuple | dict):
            value = str(value)
        assert value == snapshot

    return check


@pytest.fixture(autouse=True)
def _snapshot_path_root(tmp_path: Path):
    token = snapshot_root.set(str(tmp_path))
    yield
    snapshot_root.reset(token)


@pytest.fixture
def git_repo(tmp_path: Path) -> tuple[Path, object]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git = sh.git.bake(_tty_out=False, _cwd=str(repo))
    git("init", "-q", "-b", "master")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    return repo, git


@pytest.fixture(autouse=True)
def _isolate_release_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Default release paths point at an empty tmp dir, never the checkout."""
    root = tmp_path / "isolated-project-root"
    root.mkdir()
    monkeypatch.setattr(release, "PROJECT_ROOT", root)
    monkeypatch.setattr(release, "PYPROJECT", root / "pyproject.toml")
    monkeypatch.setattr(release, "LOCKFILE", root / "uv.lock")
    (root / "pyproject.toml").write_text('[project]\nname = "isolated"\nversion = "0"\ndependencies = ["beartype"]\n')
    return root
