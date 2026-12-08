import io
import subprocess
from pathlib import Path

from scripts.pyproject_mvp import PyprojectError, extract
from scripts.pyproject_mvp import main as mvp_main

PROJECT_ROOT = Path(__file__).parents[2]


def test_pyproject_mvp_extracts_dependency_tables() -> None:
    reduced = extract({
        "project": {
            "name": "fs-schema",
            "version": "1.0",
            "requires-python": ">=3.10",
            "dependencies": ["beartype"],
            "readme": "README.md",
        },
        "dependency-groups": {"dev": ["pytest"]},
        "build-system": {"requires": ["uv_build"]},
        "tool": {"uv": {"required-version": ">=0.11"}, "ruff": {"line-length": 120}},
    })
    assert reduced == {
        "project": {
            "name": "fs-schema",
            "version": "1.0",
            "requires-python": ">=3.10",
            "dependencies": ["beartype"],
        },
        "dependency-groups": {"dev": ["pytest"]},
        "build-system": {"requires": ["uv_build"]},
        "tool": {"uv": {"required-version": ">=0.11"}},
    }


def test_pyproject_mvp_main_roundtrip(tmp_path: Path) -> None:
    source = tmp_path / "pyproject.toml"
    source.write_text(
        "\n".join([
            "[project]",
            'name = "x"',
            'version = "1"',
            'requires-python = ">=3.10"',
            "dependencies = []",
            'readme = "README.md"',
            "[tool.uv]",
            'required-version = ">=0.11"',
            "[tool.ruff]",
            "line-length = 80",
            "",
        ])
    )
    stdout = io.StringIO()
    assert mvp_main(["-i", str(source), "-o", "-"], stdout=stdout) == 0
    text = stdout.getvalue()
    assert 'name = "x"' in text
    out = tmp_path / "out.toml"
    assert mvp_main(["-i", str(source), "-o", str(out)], stdout=io.StringIO()) == 0
    text = out.read_text()
    assert "readme" not in text
    assert "[tool.ruff]" not in text
    assert "[tool.uv]" in text


def test_pyproject_mvp_rejects_bad_toml() -> None:
    stderr = io.StringIO()
    assert mvp_main(["-i", "-", "-o", "-"], stdin=io.StringIO("[[["), stdout=io.StringIO(), stderr=stderr) == 1
    assert stderr.getvalue().startswith("error:")
    assert not PyprojectError("x")


def test_beartype_launcher_runs_pyproject_mvp(tmp_path: Path) -> None:
    source = tmp_path / "in.toml"
    source.write_text('[project]\nname = "x"\nversion = "1"\n')
    result = subprocess.run(
        [
            str(PROJECT_ROOT / "scripts" / "beartype"),
            str(PROJECT_ROOT / "scripts" / "pyproject_mvp.py"),
            "-i",
            str(source),
            "-o",
            "-",
        ],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert 'name = "x"' in result.stdout
    assert result.returncode == 0
