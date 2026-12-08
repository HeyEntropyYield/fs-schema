import io
import json
import sys
from contextlib import redirect_stderr
from urllib import request

import pytest
import sh
from scripts.bisect_req import bisect, candidates, first_good, main

from scripts import bisect_req


def test_first_good_is_the_lowest_pass() -> None:
    versions = ["1", "2", "3", "4"]
    assert first_good(versions, lambda version: int(version) >= 3) == "3"
    assert first_good(versions, lambda _version: False) is None
    assert first_good(versions, lambda _version: True) == "1"


class _Body:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def read(self) -> bytes:
        return self.payload

    def __enter__(self) -> "_Body":
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def test_candidates_drop_preleases_and_honor_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps({
        "releases": {"1.0.0": [], "1.0.0a1": [], "1.0.0.dev0": [], "0.9.0": [], "2.0.0": []}
    }).encode()

    def open_url(*_args: object, **_kwargs: object) -> _Body:
        return _Body(payload)

    monkeypatch.setattr(request, "urlopen", open_url)
    assert candidates("attrs", "1.0.0", "1.5.0") == ["1.0.0"]
    assert candidates("attrs", None, None) == ["0.9.0", "1.0.0", "2.0.0"]


def test_bisect_and_main(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    try:
        sh.Command("false")()
    except sh.ErrorReturnCode as error:
        failed = error
    else:
        raise AssertionError("false exited 0")

    def versions(*_args: object) -> list[str]:
        return ["1.0.0", "1.1.0"]

    monkeypatch.setattr(bisect_req, "candidates", versions)

    def sh_out(*args: str, **_kwargs: object) -> str | sh.ErrorReturnCode:
        if args[-1].endswith("==1.0.0"):
            return failed
        return ""

    monkeypatch.setattr(bisect_req, "sh_out", sh_out)
    assert bisect("attrs", sys.executable, None, None, ["python", "-c", "pass"]) == "1.1.0"

    def always_fail(*_args: object, **_kwargs: object) -> sh.ErrorReturnCode:
        return failed

    def no_pass(*_args: object) -> None:
        return None

    monkeypatch.setattr(bisect_req, "sh_out", always_fail)
    assert bisect("attrs", sys.executable, None, None, ["python", "-c", "pass"]) is None
    assert main(["--nope"]) == 2
    monkeypatch.setattr(bisect_req, "bisect", no_pass)
    stderr = io.StringIO()
    with redirect_stderr(stderr):
        assert main(["attrs", "--", "python", "-c", "pass"]) == 1
    assert "no passing attrs" in stderr.getvalue()

    def found(*_args: object) -> str:
        return "1.1.0"

    monkeypatch.setattr(bisect_req, "bisect", found)
    assert main(["attrs", "--", "python", "-c", "pass"]) == 0
    assert capsys.readouterr().out.strip().endswith("1.1.0")
