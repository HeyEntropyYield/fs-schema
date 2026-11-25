# ruff: noqa: E402, I001  beartype claw runs, then the public imports
import warnings
from importlib.metadata import version as _version
from pathlib import Path as Path

from beartype.claw import beartype_this_package as _beartype_this_package
from beartype.roar import BeartypeDecorHintPep613DeprecationWarning as _Pep613Warning

__version__ = _version("fs-schema")

# TypeAlias until the minimum is 3.12.
warnings.filterwarnings("ignore", category=_Pep613Warning)

_beartype_this_package()

from ._fmt import captures as captures, dt as dt
from ._ops import (
    MismatchErr as MismatchErr,
    exists_opt as exists_opt,
    is_mismatch as is_mismatch,
    put as put,
    link_to as link_to,
    copy_to as copy_to,
    raise_exn as raise_exn,
    raise_mismatch as raise_mismatch,
)
from ._decl import (
    FILES as FILES,
    Dir as Dir,
    File as File,
    Layout as Layout,
    Match as Match,
)
from ._schema import Schema as Schema, SchemaRoot as SchemaRoot, xor as xor
from ._types import Loadable as Loadable, Located as Located, Pathish as Pathish

from . import _create  # noqa: F401  # pyright: ignore[reportUnusedImport]
