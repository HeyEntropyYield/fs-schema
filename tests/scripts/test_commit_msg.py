# pyright: reportAny=false, reportUnknownVariableType=false, reportUnknownMemberType=false
# pyright: reportUnknownLambdaType=false, reportUnknownArgumentType=false
import io
from pathlib import Path

from scripts.commit_msg import first_subject
from scripts.commit_msg import main as commit_msg_main
from scripts.release import ReleaseError


def test_first_subject_skips_comments_and_trailers() -> None:
    assert first_subject("# comment\n\nCo-authored-by: A <a@b>\nv1.2\nbody\n") == "v1.2"
    assert first_subject("# only comments\n") == ""


def test_commit_msg_enforces_release_provenance(tmp_path: Path) -> None:
    message = tmp_path / "COMMIT_EDITMSG"
    message.write_text("v1.2\n\nbody\n")
    checked: list[str] = []
    assert commit_msg_main([str(message)], checker=checked.append) == 0
    assert checked == ["v1.2"]
    assert message.read_text() == "v1.2\n"


def test_commit_msg_reports_empty_non_ascii_and_checker_error(tmp_path: Path) -> None:
    message = tmp_path / "COMMIT_EDITMSG"
    stderr = io.StringIO()
    message.write_text("# empty\n")
    assert commit_msg_main([str(message)], stderr=stderr) == 1
    assert "empty commit subject" in stderr.getvalue()

    message.write_text("caf\u00e9\n")
    stderr = io.StringIO()
    assert commit_msg_main([str(message)], stderr=stderr) == 1
    assert "must be ASCII" in stderr.getvalue()

    message.write_text("v1.2\n")
    stderr = io.StringIO()
    assert commit_msg_main([str(message)], stderr=stderr, checker=lambda _: ReleaseError("bad version commit")) == 1
    assert stderr.getvalue() == "error: bad version commit\n"


def test_commit_msg_usage_and_missing_file(tmp_path: Path) -> None:
    assert commit_msg_main(["--nope"]) == 2
    stderr = io.StringIO()
    assert commit_msg_main([str(tmp_path / "missing")], stderr=stderr) == 1
    assert stderr.getvalue().startswith("error:")
