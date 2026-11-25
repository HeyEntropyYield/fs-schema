import fs_schema as fss
from fs_schema import Path, PathIsh, Schema


class Delivery(Schema):
    schema = {
        "manifest": fss.File("manifest.json"),
        "inbox": {"note": fss.File("note.txt")},
        "parts": fss.File(fmt="part-{n:d}.txt", min=1),
    }


def _bind(root: Path) -> Delivery:
    (root / "inbox").mkdir()
    (root / "manifest.json").write_text("{}")
    (root / "inbox" / "note.txt").write_text("hi")
    (root / "part-1.txt").write_text("1")
    (root / "part-2.txt").write_text("2")
    return fss.raise_mismatch(Delivery.bind(root))


def test_bound_file_path_operations(tmp_path: Path) -> None:
    node = _bind(tmp_path).manifest
    assert node.is_file()
    assert not node.is_dir()
    joined = node / "x"
    assert isinstance(joined, Path)
    assert joined == node.path / "x"


def test_bound_directory_is_dir(tmp_path: Path) -> None:
    inbox = _bind(tmp_path).inbox
    assert inbox.is_dir()
    assert not inbox.is_file()


def test_collection_is_pathlike(tmp_path: Path) -> None:
    parts = _bind(tmp_path).parts
    assert Path(parts) == Path(parts.path) == tmp_path
    assert fss.exists_opt(parts) == tmp_path


def test_string_and_node_pass_as_pathish(tmp_path: Path) -> None:
    bound = _bind(tmp_path)
    as_text: PathIsh = str(tmp_path)
    assert Delivery.relative_to(as_text).path == tmp_path
    assert Delivery.relative_to(bound.inbox).path == tmp_path / "inbox"
    assert isinstance(Delivery.bind(as_text), Delivery)
    assert isinstance(Delivery.bind(bound), Delivery)
