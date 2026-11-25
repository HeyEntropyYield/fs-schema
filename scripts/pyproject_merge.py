#!/usr/bin/env python3
"""Merge pyproject.base.toml and pyproject.in.toml into pyproject.toml

Usage:
  pyproject_merge.py [BASE OVER OUT]

Tables merge recursively. A list of tables concatenates. Any other list or scalar replaces
"""

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import tomli
import tomli_w

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "pyproject.base.toml"
OVER = ROOT / "pyproject.in.toml"
OUT = ROOT / "pyproject.toml"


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


def write_merged(base: Path, over: Path, out: Path) -> None:
    merged = merge(tomli.loads(base.read_text(encoding="utf-8")), tomli.loads(over.read_text(encoding="utf-8")))
    with out.open("wb") as hdl:
        tomli_w.dump(merged, hdl)


def _args(argv: Sequence[str]) -> list[str]:
    if argv is sys.argv:
        return list(argv[1:])
    return list(argv)


def main(argv: Sequence[str] = sys.argv) -> int:
    args = _args(argv)
    if len(args) not in (0, 3):
        print(__doc__, file=sys.stderr)
        return 2
    paths = [Path(arg) for arg in args] if args else [BASE, OVER, OUT]
    write_merged(paths[0], paths[1], paths[2])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
