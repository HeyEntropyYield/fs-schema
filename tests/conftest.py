# pyright: reportUnusedFunction=false
import re
from pathlib import Path
from typing import Protocol

import _pytest.scope as _pytest_scope
import pytest
import sh
from scripts import release
from syrupy.assertion import SnapshotAssertion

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

_MISSING = object()
_FUNCTION = re.compile(r"<function [^<>]*(?:<[^<>]*>[^<>]*)?>")
_ADDRESS = re.compile(r" at 0x[0-9a-fA-F]+")


class Expect(Protocol):
    def __call__(self, value: object, kind: object = ...) -> None: ...


def _plain(value: object, root: str) -> str:
    text = value if isinstance(value, str) else str(value)
    return _ADDRESS.sub("", _FUNCTION.sub("<function>", text.replace(root, "<root>")))


@pytest.fixture
def expect(snapshot: SnapshotAssertion, tmp_path: Path) -> Expect:
    root = str(tmp_path)

    def check(value: object, kind: object = _MISSING) -> None:
        if kind is not _MISSING:
            assert isinstance(kind, type)
            assert isinstance(value, kind)
        assert _plain(value, root) == snapshot

    return check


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
