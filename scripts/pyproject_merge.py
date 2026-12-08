#!/usr/bin/env python3
"""\
Usage:
  pyproject_merge.py
  pyproject_merge.py --versions
  pyproject_merge.py <path>...

No args reads base, lib when present, then in
A later list or scalar replaces
A later table merges
A list of tables concatenates
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.pyproject_merge import main as run

    raise SystemExit(run())

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import tomli
import tomli_w
from glom import glom

from .utils import cli

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "pyproject.base.toml"
LIB = ROOT / "pyproject.lib.toml"
OVER = ROOT / "pyproject.in.toml"
OUT = ROOT / "pyproject.toml"

_CLASSIFIER = re.compile(r"^Programming Language :: Python :: (3\.\d+)$")
_REQUIRES = re.compile(r"^>=(3\.\d+)$")
_PYTEST_POSARGS: dict[str, object] = {"replace": "posargs", "default": ["tests"], "extend": True}
_PYTEST_COVER: list[object] = ["python", "-I", "-m", "pytest", _PYTEST_POSARGS]


def _tables(value: object) -> list[object] | None:
    if isinstance(value, list) and all(isinstance(item, Mapping) for item in value):
        return list(value)
    return None


def merge(base: Mapping[str, object], over: Mapping[str, object]) -> dict[str, object]:
    merged = dict(base)
    for key, value in over.items():
        prior = merged.get(key)
        if isinstance(prior, Mapping) and isinstance(value, Mapping):
            merged[key] = merge(prior, value)
        elif (prior_tables := _tables(prior)) is not None and (value_tables := _tables(value)) is not None:
            merged[key] = [*prior_tables, *value_tables]
        else:
            merged[key] = value
    return merged


def fold(layers: Sequence[Mapping[str, object]]) -> dict[str, object]:
    merged: dict[str, object] = {}
    for layer in layers:
        merged = merge(merged, layer)
    return merged


def python_versions(classifiers: list[str]) -> list[str]:
    found = [match.group(1) for item in classifiers if (match := _CLASSIFIER.fullmatch(item))]
    return sorted(set(found), key=lambda version: tuple(int(part) for part in version.split(".")))


def requires_floor(spec: str) -> str | None:
    if not (match := _REQUIRES.fullmatch(spec.strip())):
        return None
    return match.group(1)


def _covers(versions: Sequence[str]) -> dict[str, object]:
    labels = {versions[0]: "oldest", versions[-1]: "newest"}
    return {
        version: {"description": f"pytest + coverage ({label})", "commands": [_PYTEST_COVER]}
        for version, label in labels.items()
    }


def _derived(floor: str, versions: Sequence[str]) -> dict[str, object]:
    tool: dict[str, object] = {"ruff": {"target-version": "py" + floor.replace(".", "")}}
    if versions:
        tool["tox"] = {"env_list": list(versions), "env": _covers(versions)}
    return {"tool": tool}


def _classifiers(doc: Mapping[str, object]) -> list[str]:
    return glom(doc, "project.classifiers", default=[])


def _tox_versions(doc: Mapping[str, object]) -> list[str]:
    if glom(doc, "tool.tox", default=None) is None:
        return []
    return python_versions(_classifiers(doc))


def _floor(doc: Mapping[str, object], versions: Sequence[str]) -> str | Exception | None:
    if not (spec := glom(doc, "project.requires-python", default=None)):
        if versions:
            return ValueError("Python classifiers need requires-python")
        return None
    if not (floor := requires_floor(spec)):
        return ValueError(f"requires-python {spec!r} is not a >=3.N floor")
    if versions and versions[0] != floor:
        return ValueError(f"requires-python floor {floor} != oldest classifier {versions[0]}")
    return floor


def apply_derived(doc: dict[str, object]) -> Exception | None:
    versions = _tox_versions(doc)
    if not isinstance(floor := _floor(doc, versions), str):
        return floor
    updated = merge(doc, _derived(floor, versions))
    doc.clear()
    doc.update(updated)
    return None


def load_merged(paths: Sequence[Path]) -> dict[str, object] | Exception:
    doc: dict[str, object] = {}
    for path in paths:
        doc = merge(doc, tomli.loads(path.read_text(encoding="utf-8")))
    if error := apply_derived(doc):
        return error
    return doc


def write_merged(paths: Sequence[Path], out: Path) -> Exception | None:
    loaded = load_merged(paths)
    if isinstance(loaded, Exception):
        return loaded
    with out.open("wb") as handle:
        tomli_w.dump(loaded, handle)
    return None


def default_inputs() -> list[Path]:
    paths = [BASE]
    if LIB.is_file():
        paths.append(LIB)
    paths.append(OVER)
    return paths


@dataclass
class _Merge:
    versions: bool
    path: list[str]


def _print_versions() -> int:
    loaded = load_merged(default_inputs())
    if isinstance(loaded, Exception):
        print(loaded, file=sys.stderr)
        return 1
    print(" ".join(python_versions(_classifiers(loaded))))
    return 0


def main(argv: Sequence[str] = sys.argv) -> int:
    if not (args := cli(__doc__, argv, _Merge)):
        return 2
    if args.versions:
        return _print_versions()
    paths = [Path(item) for item in args.path]
    if len(paths) == 1:
        print(__doc__, file=sys.stderr)
        return 2
    if not paths:
        paths = [*default_inputs(), OUT]
    if error := write_merged(paths[:-1], paths[-1]):
        print(error, file=sys.stderr)
        return 1
    return 0
