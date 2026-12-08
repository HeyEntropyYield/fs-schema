#!/usr/bin/env python3
"""\
Usage:
  bisect_req.py DIST [--low=VER] [--high=VER] [--python=PATH] -- <cmd>...

Lowest release in the range where CMD exits 0
A failing version is treated as older than every passing version
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.bisect_req import main as run

    raise SystemExit(run())

import json
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from glom import glom
from packaging.version import Version

from .utils import cli, is_err, sh_out


@dataclass
class _Bisect:
    dist: str
    low: str | None
    high: str | None
    python: str | None
    cmd: list[str]


def first_good(versions: Sequence[str], ok: Callable[[str], bool]) -> str | None:
    lo, hi = 0, len(versions) - 1
    found: str | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if ok(versions[mid]):
            found = versions[mid]
            hi = mid - 1
        else:
            lo = mid + 1
    return found


def candidates(name: str, low: str | None, high: str | None) -> list[str]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as response:
        releases = glom(json.load(response), "releases")
    floor, ceiling = Version(low) if low else None, Version(high) if high else None
    return sorted(
        (
            text
            for text in releases
            if not (version := Version(text)).is_prerelease
            and not version.is_devrelease
            and (floor is None or version >= floor)
            and (ceiling is None or version <= ceiling)
        ),
        key=Version,
    )


def bisect(dist: str, python: str, low: str | None, high: str | None, cmd: Sequence[str]) -> str | None:
    versions = candidates(dist, low, high)

    def ok(version: str) -> bool:
        print(f"bisect {dist}=={version}", flush=True)
        if is_err(sh_out("uv", "pip", "install", "--python", python, "--no-config", f"{dist}=={version}", fg=True)):  # fmt: skip
            return False
        return not is_err(sh_out(*cmd, fg=True))

    return first_good(versions, ok)


def main(argv: Sequence[str] = sys.argv) -> int:
    if not (args := cli(__doc__, argv, _Bisect)):
        return 2
    if not (found := bisect(args.dist, args.python or sys.executable, args.low, args.high, args.cmd)):
        print(f"no passing {args.dist}", file=sys.stderr)
        return 1
    print(found)
    return 0
