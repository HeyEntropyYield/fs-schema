from pathlib import Path

import pytest

import fs_schema as fss
from fs_schema import File, Schema


def test_relative_path_on_planned_and_bound_nodes(tmp_path: Path) -> None:
    class Box(Schema):
        schema = {"nest": {"body": "body.txt"}, "logs": File(fmt="{stem}.log", min=0)}

    planned = Box.relative_to(tmp_path)
    assert planned.relative_path(planned.nest.body) == "nest/body.txt"
    assert planned.relative_path(planned.nest.body.path) == "nest/body.txt"
    assert planned.relative_path(str(planned.nest.body.path)) == "nest/body.txt"
    assert planned.relative_path(planned) == "."
    assert planned.nest.relative_path(planned.nest.body) == "body.txt"

    (tmp_path / "nest").mkdir()
    (tmp_path / "nest" / "body.txt").write_text("x")
    (tmp_path / "a.log").write_text("a")
    bound = fss.raise_mismatch(Box.bind(tmp_path))
    assert bound.relative_path(bound.nest.body) == "nest/body.txt"
    assert bound.logs.relative_path(bound.logs[0]) == "a.log"
    with pytest.raises(ValueError):
        _ = planned.relative_path(Path("/etc"))
