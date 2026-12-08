#!/usr/bin/env python3
"""\
Usage:
  runtime_pins.py apply --interpreter=PATH --resolution=RESOLUTION
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.runtime_pins import main as run

    raise SystemExit(run())

import hashlib
import json
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

import sh
import tomli
from glom import glom

from .utils import cli, is_err, sh_out

ROOT = Path(__file__).resolve().parent.parent
_NAME = re.compile(r"^([A-Za-z0-9_.-]+)==([^ ;\t]+)")
_DIST = re.compile(r"^([A-Za-z0-9_.-]+)")


@dataclass
class _Apply:
    interpreter: str
    resolution: str


def dist_name(spec: str) -> str:
    match = _DIST.match(spec.strip())
    assert match
    return match.group(1).replace("_", "-").lower()


def mini_project(requires: str, deps: Sequence[str]) -> str:
    listed = "\n".join(f"  {json.dumps(dep)}," for dep in deps)
    return f"""\
[project]
name = "runtime-pins"
version = "0"
requires-python = "{requires}"
dependencies = [
{listed}
]

[tool.uv]
package = false
"""


def _rows(text: str) -> Iterator[tuple[str, str, str]]:
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line.startswith("-e ") and (match := _NAME.match(line)):
            yield line, match.group(1).replace("_", "-").lower(), match.group(2)


def harness_specs(freeze: str, skip: set[str]) -> list[str]:
    return [line for line, name, _version in _rows(freeze) if name not in skip]


def pins_from_export(text: str, specs: Sequence[str]) -> list[str] | ValueError:
    found = {name: version for _line, name, version in _rows(text)}
    if missing := [spec for spec in specs if dist_name(spec) not in found]:
        return ValueError(f"export missing {missing}")
    return [f"{dist_name(spec)}=={found[dist_name(spec)]}" for spec in specs]


def _env(dest: Path | None) -> dict[str, str]:
    env = os.environ.copy()
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    if dest is None:
        env.pop("UV_PROJECT", None)
    else:
        env["UV_PROJECT"] = str(dest)
    return env


def _uv(*args: str, dest: Path, project: bool = False) -> sh.ErrorReturnCode | None:
    out = sh_out("uv", *args, cwd=dest, env=_env(dest if project else None))
    return out if is_err(out) else None


def _project(doc: Mapping[str, object]) -> tuple[str, list[str], str | None]:
    return (
        glom(doc, "project.requires-python"),
        glom(doc, "project.dependencies"),
        glom(doc, "project.name", default=None),
    )


def _cache(resolution: str, body: str) -> Path:
    dest = ROOT / ".cache" / "runtime-pins" / hashlib.sha256(f"{resolution}\n{body}".encode()).hexdigest()[:16]
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def _lock(dest: Path, resolution: str, body: str) -> sh.ErrorReturnCode | None:
    project = dest / "pyproject.toml"
    if project.is_file() and project.read_text(encoding="utf-8") == body and (dest / "uv.lock").is_file():
        return None
    project.write_text(body, encoding="utf-8")
    return _uv("lock", "--directory", str(dest), "--resolution", resolution, dest=dest, project=True)  # fmt: skip


def _version(interpreter: Path) -> str | sh.ErrorReturnCode:
    got = sh_out(str(interpreter), "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')")
    if is_err(got):
        return got
    return got.strip()


def _export(dest: Path, interpreter: Path, version: str) -> sh.ErrorReturnCode | None:
    target = dest / f"export-{version}.txt"
    return _uv("export", "--directory", str(dest), "--python", str(interpreter), "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--no-header", "--no-annotate", "--output-file", str(target), dest=dest, project=True)  # fmt: skip


def _freeze(interpreter: Path) -> str | sh.ErrorReturnCode:
    return sh_out("uv", "pip", "freeze", "--python", str(interpreter), "--no-config", env=_env(None))


def _show(
    installed: list[str] | ValueError, isolated: list[str] | ValueError, resolution: str, version: str
) -> ValueError | None:
    if isinstance(installed, ValueError):
        return installed
    if isinstance(isolated, ValueError):
        return isolated
    print(f"runtime pins {resolution} python {version}: {' '.join(installed)}")
    if installed != isolated:
        print(f"resolver {resolution} python {version}: {' '.join(isolated)}")
    return None


def _install(
    dest: Path, interpreter: Path, resolution: str, version: str, runtime: tuple[list[str], str | None]
) -> Exception | None:
    deps, name = runtime
    frozen = _freeze(interpreter)
    if is_err(frozen):
        return frozen
    skip = {dist_name(spec) for spec in deps}
    if name is not None:
        skip.add(dist_name(name))
    requested, compiled = dest / f"install-{version}.in", dest / f"install-{version}.txt"
    # exact == pins downgrade a newer install; a bare >= spec does not
    requested.write_text("\n".join([*deps, *harness_specs(frozen, skip)]) + "\n", encoding="utf-8")
    if is_err(error := _uv("pip", "compile", "--python", str(interpreter), "--resolution", resolution, "--no-header", "--no-annotate", "--output-file", str(compiled), str(requested), dest=dest)):  # fmt: skip
        return error
    if is_err(error := _uv("pip", "install", "--python", str(interpreter), "--no-config", "--requirement", str(compiled), dest=dest)):  # fmt: skip
        return error
    frozen = _freeze(interpreter)
    if is_err(frozen):
        return frozen
    return _show(
        pins_from_export(frozen, deps),
        pins_from_export((dest / f"export-{version}.txt").read_text(encoding="utf-8"), deps),
        resolution,
        version,
    )


def pin(interpreter: Path, resolution: str, requires: str, deps: list[str], name: str | None) -> Exception | None:
    body = mini_project(requires, deps)
    dest = _cache(resolution, body)
    if is_err(error := _lock(dest, resolution, body)):
        return error
    version = _version(interpreter)
    if is_err(version):
        return version
    if is_err(error := _export(dest, interpreter, version)):
        return error
    return _install(dest, interpreter, resolution, version, (deps, name))


def apply(interpreter: Path, resolution: str) -> Exception | None:
    if resolution == "lock":
        return None
    if resolution not in {"lowest", "highest"}:
        return ValueError(f"resolution {resolution!r} is not lowest, highest, or lock")
    requires, deps, name = _project(tomli.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8")))
    return pin(interpreter, resolution, requires, deps, name)


def main(argv: Sequence[str] = sys.argv) -> int:
    if not (args := cli(__doc__, argv, _Apply)):
        return 2
    if not (error := apply(Path(args.interpreter), args.resolution)):
        return 0
    if is_err(error):
        return error.exit_code
    print(error, file=sys.stderr)
    return 1
