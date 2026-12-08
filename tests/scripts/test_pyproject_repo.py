from pathlib import Path

from scripts.pyproject_merge import default_inputs, main

PROJECT_ROOT = Path(__file__).parents[2]


def test_committed_pyproject_equals_fresh_merge(tmp_path: Path) -> None:
    out = tmp_path / "pyproject.toml"
    layers = [
        PROJECT_ROOT / "pyproject.base.toml",
        PROJECT_ROOT / "pyproject.lib.toml",
        PROJECT_ROOT / "pyproject.in.toml",
        out,
    ]
    assert main([str(path) for path in layers]) == 0
    assert out.read_text() == (PROJECT_ROOT / "pyproject.toml").read_text(), (
        "run scripts/beartype scripts/pyproject_merge.py"
    )
    text = out.read_text()
    base_env = text.split("[tool.tox.env_run_base]", 1)[1].split("[tool.tox.env.", 1)[0]
    assert "runtime_pins.py" in base_env
    assert "doc_deps" in base_env
    assert "beartype" not in base_env


def test_default_inputs_include_the_repo_lib() -> None:
    assert PROJECT_ROOT / "pyproject.lib.toml" in default_inputs()
