import io
import sys
from contextlib import redirect_stderr
from pathlib import Path

import pytest
import tomli
from scripts import pyproject_merge
from scripts.pyproject_merge import main, merge

PROJECT_ROOT = Path(__file__).parents[1]


def test_table_keeps_base_keys_and_replaces_scalars() -> None:
    base = {"tool": {"ruff": {"line-length": 88, "target-version": "py310"}}}
    over = {"tool": {"ruff": {"line-length": 120}}}
    assert merge(base, over) == {"tool": {"ruff": {"line-length": 120, "target-version": "py310"}}}


def test_list_of_scalars_replaces_instead_of_concat() -> None:
    base = {"tool": {"ruff": {"lint": {"select": ["E", "F"], "ignore": ["E501"]}}}}
    over = {"tool": {"ruff": {"lint": {"select": ["I"]}}}}
    assert merge(base, over) == {"tool": {"ruff": {"lint": {"select": ["I"], "ignore": ["E501"]}}}}


def test_array_of_tables_concatenates() -> None:
    base = {"tool": {"basedpyright": {"executionEnvironments": [{"root": "tests"}]}}}
    over = {"tool": {"basedpyright": {"executionEnvironments": [{"root": "src"}]}}}
    assert merge(base, over) == {
        "tool": {"basedpyright": {"executionEnvironments": [{"root": "tests"}, {"root": "src"}]}}
    }


def test_list_of_mixed_items_replaces() -> None:
    assert merge({"k": [{"a": 1}]}, {"k": ["x"]}) == {"k": ["x"]}
    assert merge({"k": ["x"]}, {"k": [{"a": 1}]}) == {"k": [{"a": 1}]}


def test_scalar_replaces_table() -> None:
    assert merge({"k": {"a": 1}}, {"k": 2}) == {"k": 2}


def test_merge_does_not_mutate_inputs() -> None:
    base = {"tool": {"ruff": {"line-length": 88}}}
    merge(base, {"tool": {"ruff": {"line-length": 120}}})
    assert base == {"tool": {"ruff": {"line-length": 88}}}


def test_cli_merges_snippet_files(tmp_path: Path) -> None:
    base = tmp_path / "base.toml"
    over = tmp_path / "over.toml"
    out = tmp_path / "out.toml"
    base.write_text('[tool.ruff]\nline-length = 88\n\n[[tool.basedpyright.executionEnvironments]]\nroot = "tests"\n')
    over.write_text('[tool.ruff]\nline-length = 120\n\n[[tool.basedpyright.executionEnvironments]]\nroot = "src"\n')
    assert main([str(base), str(over), str(out)]) == 0
    got = tomli.loads(out.read_text())
    assert got["tool"]["ruff"]["line-length"] == 120
    assert got["tool"]["basedpyright"]["executionEnvironments"] == [{"root": "tests"}, {"root": "src"}]


def test_cli_defaults_to_repo_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "pyproject.toml"
    (tmp_path / "base.toml").write_text("[a]\nx = 1\n")
    (tmp_path / "in.toml").write_text("[a]\ny = 2\n")
    monkeypatch.setattr(pyproject_merge, "BASE", tmp_path / "base.toml")
    monkeypatch.setattr(pyproject_merge, "OVER", tmp_path / "in.toml")
    monkeypatch.setattr(pyproject_merge, "OUT", out)
    assert main([]) == 0
    assert tomli.loads(out.read_text()) == {"a": {"x": 1, "y": 2}}


def test_script_argv_drops_the_program_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["pyproject_merge.py", "only-one"])
    assert main(sys.argv) == 2


def test_cli_rejects_wrong_arg_count() -> None:
    stderr = io.StringIO()
    with redirect_stderr(stderr):
        assert main(["only-one"]) == 2
    assert "Usage:" in stderr.getvalue()


def test_committed_pyproject_equals_fresh_merge(tmp_path: Path) -> None:
    out = tmp_path / "pyproject.toml"
    base = PROJECT_ROOT / "pyproject.base.toml"
    over = PROJECT_ROOT / "pyproject.in.toml"
    assert main([str(base), str(over), str(out)]) == 0
    assert out.read_text() == (PROJECT_ROOT / "pyproject.toml").read_text(), (
        "run scripts/beartype scripts/pyproject_merge.py"
    )
