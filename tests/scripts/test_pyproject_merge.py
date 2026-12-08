import io
import sys
from contextlib import redirect_stderr
from pathlib import Path

import pytest
import tomli
from scripts.pyproject_merge import (
    apply_derived,
    default_inputs,
    fold,
    load_merged,
    main,
    merge,
    python_versions,
    requires_floor,
    write_merged,
)

from scripts import pyproject_merge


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
    monkeypatch.setattr(pyproject_merge, "LIB", tmp_path / "missing.lib.toml")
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


def test_later_layer_overrides_the_earlier() -> None:
    assert fold([
        {"tool": {"tox": {"env_run_base": {"dependency_groups": ["dev"]}}}},
        {"tool": {"tox": {"env_run_base": {"dependency_groups": ["dev"], "runner": "uv"}}}},
        {"tool": {"tox": {"env_run_base": {"dependency_groups": ["dev", "test_deps"]}}}},
    ]) == {"tool": {"tox": {"env_run_base": {"dependency_groups": ["dev", "test_deps"], "runner": "uv"}}}}


def test_versions_follow_classifiers_and_the_floor() -> None:
    doc: dict[str, object] = {
        "project": {
            "requires-python": ">=3.10",
            "classifiers": [
                "Programming Language :: Python :: 3",
                "Programming Language :: Python :: 3 :: Only",
                "Programming Language :: Python :: 3.11",
                "Programming Language :: Python :: 3.10",
            ],
        },
        "tool": {"ruff": {}, "tox": {"requires": ["tox"], "env": {"pkg": {"skip_install": True}}}},
    }
    assert apply_derived(doc) is None
    cover = ["python", "-I", "-m", "pytest", {"replace": "posargs", "default": ["tests"], "extend": True}]
    oldest = {"description": "pytest + coverage (oldest)", "commands": [cover]}
    newest = {"description": "pytest + coverage (newest)", "commands": [cover]}
    assert doc == {
        "project": {
            "requires-python": ">=3.10",
            "classifiers": [
                "Programming Language :: Python :: 3",
                "Programming Language :: Python :: 3 :: Only",
                "Programming Language :: Python :: 3.11",
                "Programming Language :: Python :: 3.10",
            ],
        },
        "tool": {
            "ruff": {"target-version": "py310"},
            "tox": {
                "requires": ["tox"],
                "env": {"pkg": {"skip_install": True}, "3.10": oldest, "3.11": newest},
                "env_list": ["3.10", "3.11"],
            },
        },
    }
    assert requires_floor(">=3.10") == "3.10"
    assert python_versions([
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3 :: Only",
    ]) == ["3.10", "3.11"]


def test_floor_must_match_the_oldest_classifier() -> None:
    doc: dict[str, object] = {
        "project": {"requires-python": ">=3.11", "classifiers": ["Programming Language :: Python :: 3.10"]},
        "tool": {"tox": {}},
    }
    error = apply_derived(doc)
    assert isinstance(error, ValueError)
    assert str(error) == "requires-python floor 3.11 != oldest classifier 3.10"


def test_floor_rejects_a_missing_or_non_floor_spec() -> None:
    assert requires_floor("==3.10") is None
    missing: dict[str, object] = {
        "project": {"classifiers": ["Programming Language :: Python :: 3.10"]},
        "tool": {"tox": {}},
    }
    error = apply_derived(missing)
    assert isinstance(error, ValueError)
    assert str(error) == "Python classifiers need requires-python"
    assert apply_derived({"project": {}}) is None
    bad: dict[str, object] = {"project": {"requires-python": ">=3"}, "tool": {"tox": {}}}
    error = apply_derived(bad)
    assert isinstance(error, ValueError)
    assert str(error) == "requires-python '>=3' is not a >=3.N floor"
    bare: dict[str, object] = {"project": {"requires-python": ">=3.10"}}
    assert apply_derived(bare) is None
    assert bare["tool"] == {"ruff": {"target-version": "py310"}}


def test_load_and_write_surface_the_floor_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text(
        '[project]\nrequires-python = ">=3.11"\nclassifiers = ["Programming Language :: Python :: 3.10"]\n\n[tool.tox]\n'
    )
    loaded = load_merged([bad])
    assert isinstance(loaded, ValueError)
    written = write_merged([bad], tmp_path / "out.toml")
    assert isinstance(written, ValueError)
    assert str(written) == str(loaded)
    stderr = io.StringIO()
    with redirect_stderr(stderr):
        assert main([str(bad), str(tmp_path / "out.toml")]) == 1
    assert "floor" in stderr.getvalue()


def test_default_inputs_include_lib_when_present(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lib = tmp_path / "lib.toml"
    lib.write_text("")
    monkeypatch.setattr(pyproject_merge, "BASE", tmp_path / "base.toml")
    monkeypatch.setattr(pyproject_merge, "LIB", lib)
    monkeypatch.setattr(pyproject_merge, "OVER", tmp_path / "over.toml")
    assert lib in default_inputs()


def test_versions_flag_and_bad_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    good = tmp_path / "good.toml"
    good.write_text(
        '[project]\nrequires-python = ">=3.10"\nclassifiers = ["Programming Language :: Python :: 3.10"]\n\n[tool.tox]\n'
    )
    monkeypatch.setattr(pyproject_merge, "BASE", good)
    monkeypatch.setattr(pyproject_merge, "LIB", tmp_path / "missing.lib.toml")
    monkeypatch.setattr(pyproject_merge, "OVER", good)
    assert main(["--versions"]) == 0
    assert capsys.readouterr().out.strip() == "3.10"
    bad = tmp_path / "bad.toml"
    bad.write_text(good.read_text().replace(">=3.10", ">=3.11"))
    monkeypatch.setattr(pyproject_merge, "BASE", bad)
    monkeypatch.setattr(pyproject_merge, "OVER", bad)
    assert main(["--versions"]) == 1
    assert "floor" in capsys.readouterr().err
    assert main(["--nope"]) == 2
    assert "Usage:" in capsys.readouterr().err
