# Docs coverage is typecheck + exec of fenced python (markdown has no coverage map).
# pyright: reportAttributeAccessIssue=false, reportCallIssue=false
# pyright: reportIndexIssue=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportAssignmentType=false

import io
import json
import re
import subprocess
import tempfile
from pathlib import Path

import pytest
from markdown import Markdown
from pytest_params import params
from scripts.docs_inputs import DocsInputError, external_inputs, main, makeExtension, require_fresh, sync

import fs_schema as fss
from quickstart import CuratedManifest, Manifest, curate

PROJECT_ROOT = Path(__file__).parents[1]
DOCS = (PROJECT_ROOT / "README.md", *sorted((PROJECT_ROOT / "docs").rglob("*.md")))

# The locked API deliberately gives dynamic generated children a broad static
# fallback. Suppress only diagnostics caused at that boundary; basedpyright still
# checks names, assignments, return values, and ordinary Python around it.
DYNAMIC_CHILD_CHECKS = """# pyright: reportAttributeAccessIssue=false, reportCallIssue=false
# pyright: reportIndexIssue=false, reportGeneralTypeIssues=false
# pyright: reportArgumentType=false, reportAssignmentType=false
# pyright: reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportRedeclaration=false
"""
PYRIGHT_CONFIG = {
    "typeCheckingMode": "standard",
    "pythonVersion": "3.10",
    "venvPath": str(PROJECT_ROOT),
    "venv": ".venv",
    "reportMissingTypeStubs": "none",
}


def _python_from(path: Path) -> str:
    chunks: list[str] = []
    for match in re.finditer(r"```python\n(.*?)\n```", path.read_text(), flags=re.DOTALL):
        source = match.group(1)
        include = re.fullmatch(r'--8<-- "([^"]+)"', source.strip())
        chunks.append((PROJECT_ROOT / include.group(1)).read_text() if include else source)
    return DYNAMIC_CHILD_CHECKS + "\n".join(chunks) + "\n"


def test_all_documented_python_typechecks() -> None:
    with tempfile.TemporaryDirectory() as directory:
        generated = Path(directory)
        config = generated / "pyrightconfig.json"
        config.write_text(json.dumps(PYRIGHT_CONFIG))
        modules: list[str] = []
        for path in DOCS:
            inline = [
                source
                for match in re.finditer(r"```python\n(.*?)\n```", path.read_text(), flags=re.DOTALL)
                if not re.fullmatch(r'--8<-- "([^"]+)"', (source := match.group(1)).strip())
            ]
            if not inline:
                continue
            module = generated / f"{path.parent.name}-{path.stem}.py"
            module.write_text(DYNAMIC_CHILD_CHECKS + "\n".join(inline) + "\n")
            modules.append(str(module))

        result = subprocess.run(
            [str(PROJECT_ROOT / ".venv/bin/basedpyright"), "--project", str(config), *modules],
            cwd=PROJECT_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr


def test_readme_embeds_the_checked_quickstart() -> None:
    assert '--8<-- "examples/quickstart.py"' in (PROJECT_ROOT / "README.md").read_text()


def test_readme_schema_declarations_construct() -> None:
    source = _python_from(PROJECT_ROOT / "README.md")
    declaration = source[: source.index("download =")]
    namespace = {"__name__": "readme_smoke"}
    exec(compile(declaration, "README.md", "exec"), namespace)  # noqa: S102  readme example


def test_embedded_quickstart_runs_end_to_end(tmp_path: Path) -> None:
    source = tmp_path / "source"
    target = tmp_path / "target"
    source_day = source / "batches" / "2026-09-17"

    fss.put(source / "manifest.json", Manifest("delivery-1", expected_parts=2))
    fss.put(source_day / "part-1.jsonl", b"first")
    fss.put(source_day / "part-2.jsonl", b"second")

    curated = fss.raise_mismatch(curate(source, target))
    manifest: CuratedManifest = fss.raise_exn(curated.manifest.load())
    assert manifest == CuratedManifest("delivery-1", partitions=1)
    assert curated.days[0].parts[0].read_bytes() == b"first\nsecond"


def test_generate_directive_writes_missing_output(tmp_path: Path) -> None:
    docs = _mini_docs(tmp_path, '<!-- generate: docs/out.txt from tool.sh -->\n--8<-- "docs/out.txt"\n')
    tool = tmp_path / "tool.sh"
    tool.write_text("#!/bin/sh\necho hello\n")
    tool.chmod(0o755)
    assert external_inputs(tmp_path) == ("tool.sh",)
    sync(tmp_path)
    assert (docs / "out.txt").read_text() == "hello\n"


def _mini_docs(tmp_path: Path, page: str, *, zensical: str = "[project]\nsite_name = 'x'\n") -> Path:
    docs = tmp_path / "docs"
    docs.mkdir()
    (tmp_path / "zensical.toml").write_text(zensical)
    (docs / "index.md").write_text(page)
    return docs


@params(("page", "match"), [
  ("empty", "<!-- generate: docs/out.txt from    -->\n", "empty generate command"),
  ("missing", '--8<-- "missing.md"\n', "snippet not found"),
])  # fmt: skip
def test_docs_input_rejected(tmp_path: Path, page: str, match: str) -> None:
    _mini_docs(tmp_path, page)
    with pytest.raises(DocsInputError, match=match):
        external_inputs(tmp_path)


def test_docs_include_cycle(tmp_path: Path) -> None:
    docs = _mini_docs(tmp_path, "hello\n")
    (docs / "a.md").write_text('--8<-- "docs/b.md"\n')
    (docs / "b.md").write_text('--8<-- "docs/a.md"\n')
    assert external_inputs(tmp_path) == ()


def test_docs_generate_outside(tmp_path: Path) -> None:
    _mini_docs(tmp_path, "<!-- generate: out.txt from tool.sh -->\n")
    (tmp_path / "tool.sh").write_text("#!/bin/sh\n")
    assert external_inputs(tmp_path) == ("out.txt", "tool.sh")


_PATHS = "on:\n\tpush:\n\t\tpaths:\n\t\t\t- docs/**\n"
_BRANCHES = "on:\n\tpush:\n\t\tbranches: [master]\n"


@params(("page", "zensical", "workflow", "readme", "match"), [
  ("stale", "hello\n", '[project]\nwatch = ["extra.txt"]\n', None, False, "not snippets"),
  ("no paths", "hello\n", "[project]\nwatch = []\n", _BRANCHES, False, "no paths list"),
  ("unwatched", '--8<-- "README.md"\n', "[project]\nwatch = []\n", _PATHS, True, r"zensical\.toml watch"),
  ("unlisted", '--8<-- "README.md"\n', '[project]\nwatch = ["README.md"]\n', _PATHS, True, r"docs\.yml paths missing"),
])  # fmt: skip
def test_require_fresh_rejects(  # noqa: PLR0913, PLR0917  param row plus tmp_path
    tmp_path: Path, page: str, zensical: str, workflow: str | None, readme: bool, match: str
) -> None:
    _mini_docs(tmp_path, page, zensical=zensical)
    if readme:
        (tmp_path / "README.md").write_text("hi\n")
    if workflow is not None:
        dest = tmp_path / ".github/workflows"
        dest.mkdir(parents=True)
        (dest / "docs.yml").write_text(workflow)
    with pytest.raises(DocsInputError, match=match):
        require_fresh(tmp_path)


def test_require_fresh_accepts_this_repo() -> None:
    require_fresh()
    assert main([]) == 0


def test_main_reports_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_root: Path = PROJECT_ROOT) -> None:
        raise DocsInputError("stale")

    stderr = io.StringIO()
    monkeypatch.setattr("scripts.docs_inputs.require_fresh", fail)
    assert main([], stderr=stderr) == 1
    assert stderr.getvalue() == "error: stale\n"


def test_extension_regenerates_included_output() -> None:
    Markdown(extensions=[makeExtension()]).convert("page")
    test_readme_embeds_current_run_help()


def test_readme_embeds_current_run_help() -> None:
    result = subprocess.run(
        [str(PROJECT_ROOT / "run.sh"), "help"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert (PROJECT_ROOT / "docs/run-help.txt").read_text() == result.stdout + result.stderr
