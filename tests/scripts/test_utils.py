import os
from pathlib import Path

import pytest
from scripts.utils import is_err, sh_out


def test_sh_out_captures_runs_and_prints_stderr(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    echoed = sh_out("echo", "hi")
    assert not is_err(echoed)
    assert echoed.strip() == "hi"
    assert sh_out("echo", "hi", fg=True) == ""
    ran = sh_out("pwd", cwd=tmp_path, env=os.environ.copy())
    assert not is_err(ran)
    assert ran.strip() == str(tmp_path)
    failed = sh_out("sh", "-c", "echo boom >&2; exit 3")
    assert is_err(failed)
    assert failed.exit_code == 3
    assert "boom" in capsys.readouterr().err
    assert is_err(sh_out("false"))
    assert is_err(sh_out("false", fg=True))
