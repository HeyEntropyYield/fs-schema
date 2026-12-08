import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TypeVar

import sh
from docopt2 import DocoptExit, docopt
from typing_extensions import TypeIs

SchemaT = TypeVar("SchemaT")


def argv_tail(argv: Sequence[str]) -> list[str]:
    return list(argv[1:] if argv is sys.argv else argv)


def is_err(value: object) -> TypeIs[sh.ErrorReturnCode]:
    return isinstance(value, sh.ErrorReturnCode)


def sh_out(
    *args: str, fg: bool = False, cwd: Path | None = None, env: dict[str, str] | None = None
) -> str | sh.ErrorReturnCode:
    try:
        if fg:
            sh.Command(args[0])(*args[1:], _fg=True)
            return ""
        ran = sh.Command(args[0])(*args[1:], _cwd=None if cwd is None else str(cwd), _env=env, _tty_out=False)
    except sh.ErrorReturnCode as error:
        if not fg:
            err = error.stderr
            text = err.decode("utf-8", "replace") if isinstance(err, bytes) else str(err)
            if text.strip():
                print(text, file=sys.stderr, end="" if text.endswith("\n") else "\n")
        return error
    return str(ran)


def cli(doc: str | None, argv: Sequence[str], schema: type[SchemaT]) -> SchemaT | None:
    try:
        return docopt(doc or "", argv_tail(argv), schema=schema, complete=False)
    except DocoptExit as error:
        print(error, file=sys.stderr)
        return None
