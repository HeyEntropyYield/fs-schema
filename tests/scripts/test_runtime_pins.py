# pyright: reportPrivateUsage=false
from pathlib import Path

import pytest
import sh
from scripts.runtime_pins import (
    _cache,
    _env,
    _export,
    _freeze,
    _install,
    _lock,
    _project,
    _show,
    _uv,
    _version,
    apply,
    dist_name,
    harness_specs,
    main,
    mini_project,
    pin,
    pins_from_export,
)

from scripts import runtime_pins


def _failed() -> sh.ErrorReturnCode:
    try:
        sh.Command("false")()
    except sh.ErrorReturnCode as error:
        return error
    raise AssertionError("false exited 0")


def test_dist_name_stops_at_the_specifier() -> None:
    assert dist_name("typing-extensions>=4.10") == "typing-extensions"
    assert dist_name("mashumaro[orjson]>=3.11") == "mashumaro"
    assert dist_name("typing_extensions>=4.10") == "typing-extensions"


def test_mini_project_is_runtime_deps_only() -> None:
    text = mini_project(">=3.10", ["attrs>=24.1", "parse>=1.22.4"])
    assert 'requires-python = ">=3.10"' in text
    assert '"attrs>=24.1"' in text
    assert "package = false" in text
    assert "dev" not in text


def test_pins_keep_direct_deps_and_ignore_the_rest() -> None:
    export = "attrs==24.1.0\nbeartype==0.15.0\nparse==1.22.4\n# comment\n"
    assert pins_from_export(export, ["parse>=1.22.4", "attrs>=24.1"]) == [
        "parse==1.22.4",
        "attrs==24.1.0",
    ]


def test_harness_pins_stay_and_runtime_pins_move() -> None:
    freeze = "attrs==26.1.0\nfs-schema==0.8.0\nmashumaro==3.22\n-e file:///tmp/x\n"
    assert harness_specs(freeze, {"attrs", "fs-schema"}) == ["mashumaro==3.22"]


def test_lock_resolution_does_not_resolve() -> None:
    assert main(["apply", "--interpreter", "missing", "--resolution", "lock"]) == 0


def test_apply_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    assert main(["apply"]) == 2
    assert main(["apply", "--interpreter", "x", "--resolution", "middle"]) == 1

    def boom(*_args: object) -> sh.ErrorReturnCode:
        return _failed()

    monkeypatch.setattr(runtime_pins, "apply", boom)
    assert main(["apply", "--interpreter", "x", "--resolution", "lowest"]) == 1


def test_pins_reject_a_missing_export_row() -> None:
    error = pins_from_export("attrs==24.1.0\n", ["parse>=1.22.4"])
    assert isinstance(error, ValueError)
    assert "parse" in str(error)


def test_env_clears_project_vars(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UV_PROJECT", "old")
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", "venv")
    cleared = _env(None)
    assert "UV_PROJECT" not in cleared
    assert "UV_PROJECT_ENVIRONMENT" not in cleared
    pointed = _env(tmp_path)
    assert pointed["UV_PROJECT"] == str(tmp_path)
    assert "UV_PROJECT_ENVIRONMENT" not in pointed


def test_uv_and_version_and_freeze(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    err = _failed()
    answers = iter(["", err, "3.10\n", err, "attrs==21.4.0\n"])

    def sh_out(*_args: str, **_kwargs: object) -> str | sh.ErrorReturnCode:
        return next(answers)

    monkeypatch.setattr(runtime_pins, "sh_out", sh_out)
    assert _uv("lock", dest=tmp_path) is None
    assert _uv("lock", dest=tmp_path) is err
    assert _version(Path("python")) == "3.10"
    assert _version(Path("python")) is err
    assert _freeze(Path("python")) == "attrs==21.4.0\n"


def test_project_cache_lock_and_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _project({
        "project": {"requires-python": ">=3.10", "dependencies": ["attrs>=21.4"], "name": "fs-schema"}
    }) == (
        ">=3.10",
        ["attrs>=21.4"],
        "fs-schema",
    )
    assert _project({"project": {"requires-python": ">=3.10", "dependencies": []}})[2] is None
    monkeypatch.setattr(runtime_pins, "ROOT", tmp_path)
    body = mini_project(">=3.10", ["attrs>=21.4"])
    dest = _cache("lowest", body)
    assert dest.is_dir()
    calls: list[str] = []

    def sh_out(*args: str, **_kwargs: object) -> str:
        calls.append(args[1])
        return ""

    monkeypatch.setattr(runtime_pins, "sh_out", sh_out)
    assert _lock(dest, "lowest", body) is None
    assert calls == ["lock"]
    (dest / "uv.lock").write_text("lock\n")
    assert _lock(dest, "lowest", body) is None
    assert calls == ["lock"]
    assert _export(dest, Path("python"), "3.10") is None
    assert calls[-1] == "export"


def test_show_and_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    missing = ValueError("export missing")
    assert _show(missing, ["attrs==21.4.0"], "lowest", "3.10") is missing
    assert _show(["attrs==21.4.0"], missing, "lowest", "3.10") is missing
    assert _show(["attrs==21.4.0"], ["attrs==21.4.0"], "lowest", "3.10") is None
    assert "runtime pins lowest" in capsys.readouterr().out
    assert _show(["attrs==21.4.0"], ["attrs==21.3.0"], "lowest", "3.10") is None
    caught = capsys.readouterr().out
    assert "resolver lowest" in caught
    err = _failed()
    script = {"n": 0, "fail": 0}

    def sh_out(*args: str, **_kwargs: object) -> str | sh.ErrorReturnCode:
        script["n"] += 1
        if script["n"] == script["fail"]:
            return err
        if "freeze" in args:
            return "attrs==21.4.0\nmashumaro==3.11\n"
        return ""

    monkeypatch.setattr(runtime_pins, "sh_out", sh_out)
    (tmp_path / "export-3.10.txt").write_text("attrs==21.4.0\n")
    runtime = (["attrs>=21.4"], "fs-schema")
    for fail_at in (1, 2, 3, 4):
        script["n"] = 0
        script["fail"] = fail_at
        assert _install(tmp_path, Path("python"), "lowest", "3.10", runtime) is err
    script["fail"] = 0
    script["n"] = 0
    assert _install(tmp_path, Path("python"), "lowest", "3.10", runtime) is None
    assert "attrs>=21.4" in (tmp_path / "install-3.10.in").read_text()
    assert _install(tmp_path, Path("python"), "lowest", "3.10", (["attrs>=21.4"], None)) is None


def test_pin_stops_at_the_first_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runtime_pins, "ROOT", tmp_path)
    err = _failed()

    def lock_err(*_args: object) -> sh.ErrorReturnCode:
        return err

    def stage_ok(*_args: object) -> None:
        return None

    def version_err(*_args: object) -> sh.ErrorReturnCode:
        return err

    def version_ok(*_args: object) -> str:
        return "3.10"

    monkeypatch.setattr(runtime_pins, "_lock", lock_err)
    assert pin(Path("python"), "lowest", ">=3.10", ["attrs>=21.4"], None) is err
    monkeypatch.setattr(runtime_pins, "_lock", stage_ok)
    monkeypatch.setattr(runtime_pins, "_version", version_err)
    assert pin(Path("python"), "lowest", ">=3.10", ["attrs>=21.4"], None) is err
    monkeypatch.setattr(runtime_pins, "_version", version_ok)
    monkeypatch.setattr(runtime_pins, "_export", version_err)
    assert pin(Path("python"), "lowest", ">=3.10", ["attrs>=21.4"], None) is err
    monkeypatch.setattr(runtime_pins, "_export", stage_ok)
    monkeypatch.setattr(runtime_pins, "_install", stage_ok)
    assert pin(Path("python"), "lowest", ">=3.10", ["attrs>=21.4"], "fs-schema") is None


def test_apply_reads_the_project_and_pins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "pyproject.toml"
    project.write_text('[project]\nname = "fs-schema"\nrequires-python = ">=3.10"\ndependencies = ["attrs>=21.4"]\n')
    monkeypatch.setattr(runtime_pins, "ROOT", tmp_path)
    seen: dict[str, object] = {}

    def pinned(*args: object) -> None:
        seen["args"] = args

    monkeypatch.setattr(runtime_pins, "pin", pinned)
    assert apply(Path("python"), "highest") is None
    assert seen["args"] == (Path("python"), "highest", ">=3.10", ["attrs>=21.4"], "fs-schema")
