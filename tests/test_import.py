import re
import subprocess
import sys

import pytest
from beartype.roar import BeartypeClawDecorWarning

import fs_schema
from fs_schema import (
    FILES,
    Dir,
    File,
    Layout,
    Loadable,
    Located,
    Match,
    MismatchErr,
    Path,
    PathIsh,
    Schema,
    SchemaRoot,
    __version__,
    captures,
    dt,
    exists_opt,
    is_mismatch,
    put,
    raise_exn,
    raise_mismatch,
    xor,
)


def test_public_exports_are_explicit_end_user_api() -> None:
    explicit_exports = {
        "FILES": FILES,
        "Dir": Dir,
        "File": File,
        "Layout": Layout,
        "Loadable": Loadable,
        "Located": Located,
        "Match": Match,
        "MismatchErr": MismatchErr,
        "Path": Path,
        "PathIsh": PathIsh,
        "Schema": Schema,
        "SchemaRoot": SchemaRoot,
        "__version__": __version__,
        "captures": captures,
        "dt": dt,
        "exists_opt": exists_opt,
        "is_mismatch": is_mismatch,
        "put": put,
        "raise_exn": raise_exn,
        "raise_mismatch": raise_mismatch,
        "xor": xor,
    }
    assert all(value is vars(fs_schema)[name] for name, value in explicit_exports.items())
    assert "__all__" not in vars(fs_schema)


def test_private_runtime_names_are_not_reexported() -> None:
    private_names = (
        "DirMatch",
        "FileMatch",
        "_Fixed",
        "FixedDir",
        "FixedFile",
        "_LoadableFile",
        "_LoadableFileMatch",
        "_TemplateCollection",
        "Captures",
        "load",
    )
    assert not any(hasattr(fs_schema, name) for name in private_names)


def test_bootstrap_helpers_are_private_aliases() -> None:
    private_aliases = (
        "_beartype_this_package",
        "_version",
    )
    public_spellings = (
        "BeartypeConf",
        "BeartypeStrategy",
        "beartype_this_package",
        "version",
    )
    assert all(hasattr(fs_schema, name) for name in private_aliases)
    assert not any(hasattr(fs_schema, name) for name in public_spellings)


def test_version() -> None:
    semver_pattern = re.compile(r"^\d+\.\d+\.\d+(rc\d+(-.+)?)?$")
    assert bool(semver_pattern.match(__version__))


def test_imported_from_install() -> None:
    parts = Path(fs_schema.__file__).resolve().parts
    assert "tests" not in parts
    assert "src" in parts or "site-packages" in parts


def test_dt_names_the_capture_ts() -> None:
    assert fs_schema.dt("%Y-%m-%d") == "{ts:%Y-%m-%d}"
    assert fs_schema.dt("%Y-%m-%d", "day") == "{day:%Y-%m-%d}"
    assert fs_schema.dt("%Y-%m-%d", "") == "{:%Y-%m-%d}"


PACKAGE_HOOK_PROBE = """
import sys
import warnings

from beartype.roar import BeartypeCallHintParamViolation, BeartypeClawDecorWarning

warnings.simplefilter("error", BeartypeClawDecorWarning)

modules = (
    "fs_schema._fmt",
    "fs_schema._mashumaro_json",
    "fs_schema._ops",
    "fs_schema._schema",
    "fs_schema._selector",
    "fs_schema._types",
)
assert not any(module in sys.modules for module in modules)
import fs_schema

assert all(module in sys.modules for module in modules)
assert fs_schema.dt.__module__ == "fs_schema._fmt"
try:
    fs_schema.dt(1)
except BeartypeCallHintParamViolation:
    pass
else:
    raise AssertionError("fs_schema._fmt was not instrumented")
"""


def test_ordinary_import_installs_package_hook_before_api_modules() -> None:
    assert issubclass(BeartypeClawDecorWarning, Warning)
    result = subprocess.run(
        [sys.executable, "-I", "-c", PACKAGE_HOOK_PROBE],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_suite_refuses_another_checkouts_install(tmp_path: Path) -> None:
    from tests.conftest import refuse_foreign_install

    this = tmp_path / "src" / "fs_schema"
    with pytest.raises(pytest.UsageError, match="loaded from"):
        refuse_foreign_install(tmp_path / "other" / "src" / "fs_schema" / "__init__.py", this)
    refuse_foreign_install(this / "__init__.py", this)
    refuse_foreign_install(tmp_path / "site-packages" / "fs_schema" / "__init__.py", this)
