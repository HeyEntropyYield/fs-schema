# pyright: reportAny=false, reportUnknownVariableType=false, reportUnknownMemberType=false
# pyright: reportUnknownLambdaType=false, reportUnknownArgumentType=false
import io

import pytest
from scripts.pre_push import check_updates, parse_update
from scripts.pre_push import main as pre_push_main
from scripts.release import ZERO_SHA, ReleaseError


def test_parse_update_requires_four_fields() -> None:
    with pytest.raises(ReleaseError, match="want 4 fields"):
        parse_update("a b c")
    update = parse_update("refs/heads/master 1 refs/heads/master 0")
    assert update.local_ref == "refs/heads/master"


def test_pre_push_checks_branch_commits_and_tags() -> None:
    branch_sha = "1" * 40
    tag_sha = "2" * 40
    stdin = (
        f"refs/heads/master {branch_sha} refs/heads/master {ZERO_SHA}\n"
        f"refs/tags/v1.2 {tag_sha} refs/tags/v1.2 {ZERO_SHA}\n"
        f"refs/tags/deleted {ZERO_SHA} refs/tags/deleted {tag_sha}\n"
        f"refs/notes/x {tag_sha} refs/notes/x {tag_sha}\n"
        "\n"
    )
    commits: list[str] = []
    tags: list[tuple[str, str]] = []
    assert (
        pre_push_main(
            [],
            stdin=iter(stdin.splitlines(keepends=True)),
            range_checker=lambda base, head: commits.extend([base, head]),
            tag_checker=lambda tag, *, ref: tags.append((tag, ref)),
        )
        == 0
    )
    assert commits == [ZERO_SHA, branch_sha]
    assert tags == [("v1.2", "refs/tags/v1.2^{commit}")]


def test_pre_push_reports_invalid_tag() -> None:
    tag_sha = "2" * 40
    stderr = io.StringIO()

    def fail_tag(_tag: str, *, ref: str) -> None:
        raise ReleaseError(f"invalid {ref}")

    assert (
        pre_push_main(
            [],
            stdin=iter([f"refs/tags/wrong {tag_sha} refs/tags/wrong {ZERO_SHA}\n"]),
            stderr=stderr,
            range_checker=lambda *_: None,
            tag_checker=fail_tag,
        )
        == 1
    )
    assert "invalid refs/tags/wrong^{commit}" in stderr.getvalue()


def test_check_updates_rejects_malformed_line() -> None:
    with pytest.raises(ReleaseError, match="want 4 fields"):
        check_updates(
            ["only-three fields here"],
            range_checker=lambda *_: None,
            tag_checker=lambda *_args, **_kwargs: None,
        )


def test_pre_push_usage() -> None:
    assert pre_push_main(["--nope"]) == 2
