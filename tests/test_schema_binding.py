# pyright: reportPrivateUsage=false, reportUnknownMemberType=false, reportUnknownArgumentType=false
# pyright: reportAttributeAccessIssue=false
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path as P

import pytest
from pytest import MonkeyPatch as MP
from tests.conftest import Expect as E

import fs_schema._bind as bind_mod
from fs_schema import FILES, Match, MismatchErr, is_mismatch
from fs_schema._bind import bind_children
from fs_schema._decl import Defn, Dir, DirDefn, DirLayout, File, OneDefn
from fs_schema._fmt import CaptureMap, dt
from fs_schema._schema import (
    BoundChild,
    FileMatch,
    FixedDir,
    FixedFile,
    Matches,
    Schema,
    Template,
)


def _bind(root: P, defns: Sequence[Defn], *, fast: bool = False) -> FixedDir | MismatchErr:
    layout = DirLayout(defns)  # raises
    if is_mismatch(children := bind_children(root, layout, {}, fast=fast)):
        return children
    return FixedDir(root, children, OneDefn(Dir(name="."), layout))


def _touch(parent: P, *names: str) -> None:
    parent.mkdir(parents=True, exist_ok=True)
    for name in names:
        _ = (parent / name).write_text(name)


def test_file_is_a_defn_and_directory_copies_children() -> None:
    child = File(name="child")
    source = [child]
    defn = DirDefn(Dir(name="directory"), source)
    source.clear()
    (layout,) = defn.layouts
    assert layout.defns == (child,)
    assert layout.child_type is None
    assert isinstance(child, File) and not hasattr(child, "children")


def test_nested_note_txt_is_expected_file(tmp_path: P, expect: E) -> None:
    missing = _bind(tmp_path / "missing", ())
    assert isinstance(missing, MismatchErr)
    root = tmp_path / "root"
    (root / "nested").mkdir(parents=True)
    nested = DirDefn(Dir("nested"), (File("note.txt"),))
    mismatch = _bind(root, (nested,))
    expect(mismatch, MismatchErr)


def test_fixed_basename_does_not_match_other(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.txt")
    expect(_bind(root, (File(name="fixed.txt", match=r"other"),)), MismatchErr)


def test_fixed_name_binds_exact_path(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.txt")
    defn = File(name="fixed.txt")
    bound = _bind(root, (defn,))
    assert isinstance(bound, FixedDir)
    assert isinstance(bound[0], FixedFile) and bound[0].defn is defn


def test_fixed_and_template_selector_matrix_with_regex_captures(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.txt", "part-2.txt", "part-1.txt", "regex-a-7.txt", "regex-b.txt")
    defns = (
        File(name="fixed.txt", match=r"fixed[.]txt", alias="fixed_alias"),
        File(fmt="part-{part:d}.txt", match=r"part-[12][.]txt", min=2, alias="parts"),
        File(match=r"regex-([a-z]+)(?:-(?P<num>[0-9]+))?[.]txt", min=2, alias="regexes"),
    )
    bound = _bind(root, defns)
    assert isinstance(bound, FixedDir)
    fixed, parts, regexes = tuple(bound)
    assert isinstance(fixed, FixedFile) and bound.fixed_alias is fixed
    assert isinstance(parts, Template) and [match.kwargs["part"] for match in parts] == [1, 2]
    assert isinstance(regexes, Matches) and not isinstance(regexes, Template)
    assert [(match.args, dict(match.kwargs)) for match in regexes] == [
        (("a",), {"num": "7"}),
        (("b",), {"num": None}),
    ]
    planned = _bind(root, (File(fmt="absent-{part:d}.txt", match=r"absent-[0-9]+[.]txt", min=0),))
    assert isinstance(planned, FixedDir)
    planned_collection = planned[0]
    assert isinstance(planned_collection, Template)
    with pytest.raises(KeyError, match="missing"):
        planned_collection.where(missing=None)


def test_directory_matches_are_ordinary_dir_matches_with_captures(tmp_path: P) -> None:
    class Child(Schema):
        schema = {"leaf": "leaf.txt"}

    class Root(Schema):
        schema = {
            Dir(name="fixed", match=r"fixed"): Child,
            Dir(fmt="fmt-{n:d}", alias="formatted"): Child,
            Dir(match=r"regex-(?P<label>.+)", alias="regexes"): {"leaf": "leaf.txt"},
            Dir(fmt="both-{n:d}", match=r"both-3", alias="both"): Child,
        }

    root = tmp_path / "root"
    for name in ("fixed", "fmt-2", "regex-a", "both-3", "both-x"):
        _touch(root / name, "leaf.txt")

    bound = Root.bind(root)
    assert isinstance(bound, Root)
    assert type(bound.fixed) is Child and not isinstance(bound.fixed, Match)
    assert isinstance(bound.formatted, Template)
    assert isinstance(bound.formatted[0], Child) and isinstance(bound.formatted[0], Match)
    assert bound.formatted[0].kwargs["n"] == 2
    assert isinstance(bound.regexes, Matches) and not isinstance(bound.regexes, Template)
    assert isinstance(bound.regexes[0], Match) and bound.regexes[0].kwargs["label"] == "a"
    assert bound.regexes[0].leaf.path.name == "leaf.txt"
    assert isinstance(bound.both, Template) and bound.both[0].kwargs["n"] == 3
    assert isinstance(bound.both[0], Child) and isinstance(bound.both[0], Match)
    assert Root.fixed is Child
    assert issubclass(Root.formatted, Template)
    assert issubclass(Root.regexes, Matches)
    assert not hasattr(bound.formatted[0], "format")


def test_fixed_absence_kind_and_template_cardinality(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "one.txt", "two.txt", "as-file")
    (root / "as-directory").mkdir()
    for defn in (File(name="missing"), File(name="as-directory"), DirDefn(Dir(name="as-file"))):
        assert isinstance(_bind(root, (defn,)), MismatchErr)
    zero = _bind(root, (File(fmt="missing-{n:d}", min=0, max=0),))
    assert isinstance(zero, FixedDir)
    zero_matches = zero[0]
    assert isinstance(zero_matches, Template) and len(zero_matches) == 0
    assert isinstance(_bind(root, (File(match=r".+[.]txt", min=0, max=1),)), MismatchErr)
    assert isinstance(_bind(root, (File(fmt="absent-{n:d}", min=1),)), MismatchErr)


def test_collection_ignores_wrong_kind_candidates(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "entry-1")
    (root / "entry-2").mkdir(parents=True)
    files = _bind(root, (File(fmt="entry-{n:d}", min=1, max=1),))
    directories = _bind(root, (DirDefn(Dir(fmt="entry-{n:d}", min=1, max=1)),))
    assert isinstance(files, FixedDir)
    file_matches = files[0]
    assert isinstance(file_matches, Template) and file_matches[0].path.name == "entry-1"
    assert isinstance(directories, FixedDir)
    dir_matches = directories[0]
    assert isinstance(dir_matches, Template) and dir_matches[0].path.name == "entry-2"


def _dated_parts() -> tuple[Defn, Defn, Defn]:
    run = DirDefn(Dir(fmt="run-{n:d}", min=2), (File(name="note.txt"),))
    return (File(fmt=dt("%Y%m%d"), min=2), File(fmt="part-{n:d}.txt", min=2, sort=lambda _match: 0), run)


def test_missing_run_1_note_and_one_match_found(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root, "20250102", "20240101", "part-2.txt", "part-1.txt")
    _touch(root / "run-2", "note.txt")
    (root / "run-1").mkdir(parents=True)
    expect(_bind(root, _dated_parts()), MismatchErr)


def test_dates_sort_and_parts_keep_name_order(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "20250102", "20240101", "part-2.txt", "part-1.txt")
    bound = _bind(root, _dated_parts()[:2])
    assert isinstance(bound, FixedDir)
    dates, items = bound
    assert isinstance(dates, Template) and isinstance(items, Template)
    assert [match.kwargs["ts"] for match in dates] == [datetime(2024, 1, 1), datetime(2025, 1, 2)]
    assert [match.path.name for match in items] == ["part-1.txt", "part-2.txt"]


def test_bind_reports_every_sibling_failure_in_declaration_order(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root / "inner", "present")
    _touch(root, "present")
    inner = DirDefn(Dir(name="inner"), (File(name="gone-a"), File(name="present"), File(name="gone-b")))
    defns = (File(name="missing-1"), File(name="present"), inner, File(name="missing-2"))

    mismatch = _bind(root, defns)
    expect(mismatch, MismatchErr)
    assert not str(mismatch).endswith("\n")
    assert str(_bind(root, defns, fast=True)) == str(mismatch).splitlines()[0]


def test_fast_bind_reports_missing_a_txt(tmp_path: P, monkeypatch: MP, expect: E) -> None:
    class Pair(Schema):
        schema = {"a": "a.txt", "b": "b.txt"}

    root = tmp_path / "root"
    root.mkdir()
    seen: list[P] = []
    original = P.is_file

    def track(path: P) -> bool:
        seen.append(path)
        return original(path)

    monkeypatch.setattr(P, "is_file", track)
    mismatch = Pair.bind(root, fast=True)
    expect(mismatch, MismatchErr)
    assert root / "b.txt" not in seen
    assert str(Pair.relative_to(root).bind(fast=True)) == str(mismatch)


def test_fixed_and_match_have_no_length(tmp_path: P) -> None:
    class Roll(Schema):
        schema = {
            "note": "note.txt",
            "shots": File(fmt="{stem}.png", min=0),
            Dir(alias="days", fmt="day-{n:d}", min=0): {"note": "note.txt"},
        }

    root = tmp_path / "root"
    _touch(root, "note.txt", "a.png")
    _touch(root / "day-1", "note.txt")
    bound = Roll.bind(root)
    assert isinstance(bound, Roll)
    assert len(bound.days) == 1
    assert len(bound.shots) == 1
    with pytest.raises(TypeError):
        _ = len(bound)  # pyright: ignore[reportArgumentType]
    for node in (bound.note, bound.days[0], bound.shots[0]):
        with pytest.raises(TypeError):
            _ = len(node)


def test_fast_bind_reports_missing_body_txt(tmp_path: P, monkeypatch: MP, expect: E) -> None:
    class Runs(Schema):
        schema = {Dir(fmt="run-{n}", min=0): {"body": "body.txt"}}

    root = tmp_path / "root"
    _touch(root / "run-1", "other")
    _touch(root / "run-2", "other")
    seen: list[P] = []
    original = P.is_dir

    def track(path: P) -> bool:
        seen.append(path)
        return original(path)

    monkeypatch.setattr(P, "is_dir", track)
    mismatch = Runs.bind(root, fast=True)
    expect(mismatch, MismatchErr)
    assert root / "run-2" not in seen


def test_fast_file_match_stops_at_bad_1_txt(tmp_path: P, expect: E) -> None:
    class Files(Schema):
        schema = {"files": File(fmt="{stem}.txt", match=r"ok-.+", min=0)}

    files = tmp_path / "files"
    _touch(files, "bad-1.txt", "bad-2.txt")
    expect(Files.bind(files, fast=True), MismatchErr)


def test_fast_dir_match_stops_at_bad_1(tmp_path: P, expect: E) -> None:
    class Dirs(Schema):
        schema = {Dir(fmt="{stem}", match=r"ok-.+", min=0): {"body": "body.txt"}}

    dirs = tmp_path / "dirs"
    (dirs / "bad-1").mkdir(parents=True)
    (dirs / "bad-2").mkdir()
    expect(Dirs.bind(dirs, fast=True), MismatchErr)


def test_skipped_match_still_reports_missing_note_txt(tmp_path: P, expect: E) -> None:
    class Bundle(Schema):
        schema = {
            "files": File(fmt="{stem}.txt", match=r"ok-.+", skip_mismatch=True, min=0),
            "note": "note.txt",
        }

    root = tmp_path / "root"
    _touch(root, "bad.txt")
    mismatch = Bundle.bind(root, fast=True)
    expect(mismatch, MismatchErr)


def test_bind_single_failure_is_one_line(tmp_path: P, expect: E) -> None:
    mismatch = _bind(tmp_path, (File(name="missing"),))
    expect(mismatch, MismatchErr)


def test_bind_reports_count_and_member_failures_in_one_directory(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root / "run-1", "other")
    _touch(root / "run-2", "note.txt")
    _touch(root, "bad.txt", "part-2.txt")
    run = DirDefn(Dir(fmt="run-{n:d}", min=2), (File(name="note.txt"),))
    parts = File(fmt="part-{n:d}.txt", match=r"part-1[.]txt", min=1)

    mismatch = _bind(root, (run, parts))
    expect(mismatch, MismatchErr)


def test_nested_aggregates_stringify_as_one_list() -> None:
    leaves = [bind_mod._mismatch(f"line {index}") for index in range(4)]
    nested = bind_mod._aggregate([bind_mod._aggregate(leaves[:2]), bind_mod._aggregate(leaves[2:])])
    flat = bind_mod._aggregate(leaves)
    assert str(nested) == str(flat)
    assert str(nested).splitlines() == [f"line {index}" for index in range(4)]


def test_missing_files_in_not_a_dir_left_and_right(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    root.mkdir()
    _ = (root / "not-a-dir").write_text("x")
    (root / "left").mkdir()
    (root / "right").mkdir()
    bad = DirDefn(Dir(name="not-a-dir"), (File(name="a"),))
    left = DirDefn(Dir(name="left"), (File(name="a"), File(name="b")))
    right = DirDefn(Dir(name="right"), (File(name="a"), File(name="b")))
    mismatch = _bind(root, (bad, left, right))
    expect(mismatch, MismatchErr)


def test_missing_a_and_b_in_run_1_and_run_2(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    (root / "run-1").mkdir(parents=True)
    (root / "run-2").mkdir()
    run = DirDefn(Dir(fmt="run-{n:d}", min=0), (File(name="a"), File(name="b")))

    mismatch = _bind(root, (run,))
    expect(mismatch, MismatchErr)


def test_failed_match_line_contains_the_odd_name(tmp_path: P, expect: E) -> None:
    odd = "a\nb\u2028c"
    _touch(tmp_path, odd)
    mismatch = _bind(tmp_path, (File(fmt="{n}", match=r"1", min=0),))
    assert str(mismatch).count("\n") == 0
    expect(mismatch, MismatchErr)


def test_callable_loading_preserves_generic_runtime_declaration(tmp_path: P) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.num", "match-2.num")

    def decode(path: P) -> int:
        return 2 if "match" in path.name else 7

    fixed_defn: File[int] = File(name="fixed.num", schema=decode)
    match_defn: File[int] = File(fmt="match-{n:d}.num", schema=decode)
    bound = _bind(root, (fixed_defn, match_defn))
    assert isinstance(bound, FixedDir)
    fixed, matches = bound
    assert isinstance(fixed, FixedFile) and fixed.defn is fixed_defn and fixed.load() == 7
    assert isinstance(matches, Template)
    first_match = matches[0]
    assert isinstance(first_match, FileMatch) and first_match.defn is match_defn and first_match.load() == 2

    model = _bind(root, (File(name="fixed.num", schema=int),))
    assert isinstance(model, FixedDir)
    model_file = model[0]
    assert isinstance(model_file, FixedFile)
    assert isinstance(model_file.load(int), TypeError)
    bare = _bind(root, (File(name="fixed.num"),))
    assert isinstance(bare, FixedDir)
    bare_file = bare[0]
    assert isinstance(bare_file, FixedFile)
    missing = bare_file.load()
    assert isinstance(missing, Exception) and "no declared loader" in str(missing)
    used_model = bare_file.load(int)
    assert isinstance(used_model, Exception) and "no declared loader" not in str(used_model)


def test_load_of_a_function_is_not_a_class(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.num")

    def decode(_path: P) -> int:
        return 7

    assert decode(root / "fixed.num") == 7
    bound = _bind(root, (File(name="fixed.num", schema=decode),))
    assert isinstance(bound, FixedDir)
    expect(bound[0].load(int), TypeError)


def test_load_rejects_num_suffix(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.num")
    bound = _bind(root, (File(name="fixed.num", schema=int),))
    assert isinstance(bound, FixedDir)
    expect(bound[0].load(), TypeError)


def test_load_of_int_is_not_a_str(tmp_path: P, expect: E) -> None:
    root = tmp_path / "root"
    _touch(root, "fixed.num")
    bound = _bind(root, (File(name="fixed.num", schema=int),))
    assert isinstance(bound, FixedDir)
    expect(bound[0].load(str), TypeError)


def test_exact_root_and_fixed_explicit_inline_child_types(tmp_path: P) -> None:
    class Explicit(Schema):
        schema = {"leaf": "leaf.txt"}

    class Root(Schema):
        schema = {"explicit": Explicit, "inline": {"deep": {"leaf": "leaf.txt"}}}

    root = tmp_path / "root"
    _touch(root / "explicit", "leaf.txt")
    _touch(root / "inline" / "deep", "leaf.txt")

    bound = Root.bind(root)
    assert type(bound) is Root
    assert type(bound.explicit) is Explicit
    assert type(bound.inline) is Root.inline
    assert type(bound.inline.deep) is Root.inline.deep
    assert issubclass(Root.inline.deep.leaf, FixedFile)
    assert not hasattr(bound, "args") and not isinstance(bound, Match)
    assert not hasattr(bound.explicit, "kwargs")


def test_repeated_schema_rhs_uses_shared_collection_and_dir_match_types(tmp_path: P) -> None:
    class Item(Schema):
        schema = {"leaf": "leaf.txt"}

    class Root(Schema):
        schema = {
            Dir(fmt="explicit-{number:d}", alias="explicit"): Item,
            Dir(match=r"inline-(?P<number>[0-9]+)", alias="inline"): {"leaf": "leaf.txt"},
        }

    root = tmp_path / "root"
    for name in ("explicit-1", "explicit-2", "inline-3"):
        _touch(root / name, "leaf.txt")

    bound = Root.bind(root)
    assert isinstance(bound, Root)
    assert isinstance(bound.explicit, Template)
    assert isinstance(bound.inline, Matches) and not isinstance(bound.inline, Template)
    assert issubclass(Root.explicit, Template) and issubclass(Root.inline, Matches)
    assert all(isinstance(item, Item) and isinstance(item, Match) for item in bound.explicit)
    assert [item.kwargs["number"] for item in bound.explicit] == [1, 2]
    assert isinstance(bound.inline[0], Match) and bound.inline[0].kwargs["number"] == "3"
    first_explicit = bound.explicit[0]
    assert isinstance(first_explicit, Item) and first_explicit.leaf.path.name == "leaf.txt"
    assert isinstance(bound.explicit[0], Item)


def test_bind_result_bool_and_empty_collection(tmp_path: P) -> None:
    class Empty(Schema):
        pass

    class OptionalParts(Schema):
        schema = {"parts": File(fmt="n{n:d}.txt", min=0)}

    assert not MismatchErr("missing")
    empty = Empty.bind(tmp_path)
    assert empty and type(empty) is Empty
    bound = OptionalParts.bind(tmp_path)
    assert bound and type(bound) is OptionalParts
    assert not bound.parts


def test_dangling_symlink_is_named(tmp_path: P) -> None:
    (tmp_path / "gone.png").symlink_to(tmp_path / "missing.png")
    (tmp_path / "note.txt").symlink_to(tmp_path / "missing.txt")

    class Pics(Schema):
        schema = {"images": File(match=r".+\.png", min=1)}

    err = Pics.bind(tmp_path)
    assert isinstance(err, MismatchErr)
    assert "gone.png" in str(err)
    (tmp_path / "here.png").write_bytes(b"png")
    assert not isinstance(Pics.bind(tmp_path), MismatchErr)


def test_bound_file_exists_rejects_raw_basename(tmp_path: P) -> None:
    _ = (tmp_path / "my-note.txt").write_text("n")

    class Named(Schema):
        schema = {"note": "my-note.txt"}

    bound = Named.bind(tmp_path)
    assert isinstance(bound, Named)
    assert bound.note.exists()
    with pytest.raises(AttributeError):
        getattr(bound, "my-note.txt")


def _empty_and_filled(root: P) -> tuple[object, object]:
    class Empty(Schema):
        pass

    class Nonempty(Schema):
        schema = {"value": "value"}

    return Empty.bind(root), Nonempty.bind(root)


def test_missing_directory_is_expected_directory(tmp_path: P, expect: E) -> None:
    empty, filled = _empty_and_filled(tmp_path / "missing")
    expect(empty, MismatchErr)
    assert isinstance(filled, MismatchErr) and str(filled) == str(empty)


def test_file_root_is_expected_directory(tmp_path: P, expect: E) -> None:
    file_root = tmp_path / "file"
    file_root.write_text("x")
    empty, filled = _empty_and_filled(file_root)
    expect(empty, MismatchErr)
    assert isinstance(filled, MismatchErr) and str(filled) == str(empty)


def test_dir_schema_has_no_runtime_merge_or_second_binding(tmp_path: P, monkeypatch: MP) -> None:
    class Required(Schema):
        schema = {"parts": File(match=r"part-.+", min=1)}

    class Exposed(Schema):
        schema = {
            "parts": File(match=r"part-.+", min=1),
            "extra": File(match=r"extra-.+", min=1),
        }

    class Root(Schema):
        schema = {Dir("nested", schema=Required): Exposed}

    nested = tmp_path / "root" / "nested"
    _touch(nested, "part-1", "extra-1")
    original = bind_mod.bind_children
    visited: list[P] = []

    def counted(
        path: P,
        layout: DirLayout,
        cache: bind_mod._FsCache,
        *,
        fast: bool = False,
        scope: CaptureMap | None = None,
    ) -> tuple[BoundChild, ...] | MismatchErr:
        visited.append(path)
        return original(path, layout, cache, fast=fast, scope=scope)

    monkeypatch.setattr(bind_mod, "bind_children", counted)
    bound = Root.bind(tmp_path / "root")
    assert isinstance(bound, Root)
    assert type(bound.nested) is Exposed
    assert hasattr(bound.nested, "parts") and hasattr(bound.nested, "extra")
    assert Root.nested is Exposed
    assert visited.count(nested) == 1


def test_bind_cache_lists_each_lexical_path_once_across_overlapping_traversal(tmp_path: P, monkeypatch: MP) -> None:
    class Root(Schema):
        schema = {
            FILES: [File(match=r"root-.+", alias="roots", min=1)],
            Dir(fmt="run-{n:d}", alias="by_fmt"): {FILES: [File(match=r"part-.+", alias="parts", min=1)]},
            Dir(match=r"run-.+", alias="by_regex"): {FILES: [File(match=r"part-.+", alias="parts", min=1)]},
        }

    root = tmp_path / "root"
    _touch(root, "root-one")
    _touch(root / "run-1", "part-one")
    original = P.iterdir
    calls: list[P] = []

    def counted(path: P):
        calls.append(path)
        return original(path)

    monkeypatch.setattr(P, "iterdir", counted)
    first = Root.bind(root)
    assert isinstance(first, Root)
    assert calls.count(root) == 1 and calls.count(root / "run-1") == 1 and len(calls) == 2

    calls.clear()
    second = Root.bind(root)
    assert isinstance(second, Root)
    assert calls.count(root) == 1 and calls.count(root / "run-1") == 1 and len(calls) == 2


def test_all_fixed_tree_does_not_list(tmp_path: P, monkeypatch: MP) -> None:
    class Fixed(Schema):
        schema = {"fixed": "fixed", "nested": {"inside": "inside"}}

    root = tmp_path / "root"
    _touch(root, "fixed")
    _touch(root / "nested", "inside")

    def fail(_path: P):
        raise AssertionError("fixed binding listed a directory")

    monkeypatch.setattr(P, "iterdir", fail)
    assert isinstance(Fixed.bind(root), Fixed)


def test_bound_graph_is_immutable_history_and_new_bind_observes_changes(tmp_path: P) -> None:
    class Root(Schema):
        schema = {
            "fixed": "fixed",
            "nested": {"inside": "inside"},
            Dir(alias="runs", fmt="run-{n:d}", min=1): {"leaf": "leaf"},
        }

    root = tmp_path / "root"
    _touch(root, "fixed")
    _touch(root / "nested", "inside")
    _touch(root / "run-1", "leaf")
    old = Root.bind(root)
    assert isinstance(old, Root)
    old_children = tuple(old)
    runs = old.runs
    assert isinstance(runs, Template)
    old_runs = tuple(runs)

    _touch(root / "run-2", "leaf")
    (root / "fixed").unlink()
    assert tuple(old) == old_children
    assert tuple(runs) == old_runs
    assert old["nested"] is old.nested
    assert isinstance(Root.bind(root), MismatchErr)

    _touch(root, "fixed")
    fresh = Root.bind(root)
    assert isinstance(fresh, Root)
    fresh_runs = fresh.runs
    assert isinstance(fresh_runs, Template) and len(fresh_runs) == 2


def test_unsafe_directory_entry_is_skipped(tmp_path: P) -> None:
    bad = "a\\b"
    _touch(tmp_path, bad, "ok.txt")
    files = _bind(tmp_path, (File(fmt="{stem}.txt"),))
    assert isinstance(files, FixedDir)
    file_matches = files[0]
    assert isinstance(file_matches, Template) and [match.path.name for match in file_matches] == ["ok.txt"]

    nested = tmp_path / "dirs"
    _touch(nested)
    (nested / bad).mkdir()
    (nested / "ok").mkdir()
    directories = _bind(nested, (DirDefn(Dir(fmt="{stem}")),))
    assert isinstance(directories, FixedDir)
    dir_matches = directories[0]
    assert isinstance(dir_matches, Template) and [match.path.name for match in dir_matches] == ["ok"]

    gone = tmp_path / "gone"
    gone.mkdir()
    (gone / bad).symlink_to(gone / "missing")
    err = _bind(gone, (File(fmt="{stem}", min=1),))
    assert isinstance(err, MismatchErr)
    assert bad not in str(err)


def test_parse_says_part_2_txt_does_not_match(tmp_path: P, expect: E) -> None:
    class Both(Schema):
        schema = {"parts": File(fmt="part-{n:d}.txt", match=r"part-1[.]txt", min=0)}

    with pytest.raises(ValueError) as caught:
        Both.relative_to(tmp_path).parts.parse("part-2.txt")
    expect(caught.value, ValueError)


def test_expect_keeps_text_without_a_temp_path(expect: E) -> None:
    expect("kept")


def test_expect_rejects_a_kind_that_is_not_a_type(expect: E) -> None:
    with pytest.raises(AssertionError):
        expect("kept", "nope")


def _bound_box(tmp_path: P) -> Schema:
    class Box(Schema):
        schema = {"note": "note.txt", "logs": File(fmt="{stem}.log", min=0)}

    _touch(tmp_path, "note.txt", "a.log")
    bound = Box.bind(tmp_path)
    assert isinstance(bound, Box)
    return bound


def test_str_of_a_node_matches_path(tmp_path: P) -> None:
    bound = _bound_box(tmp_path)
    assert str(bound) == str(P(bound))
    assert str(bound.note) == str(P(bound.note))


def test_repr_of_bound_schema_is_box(tmp_path: P, expect: E) -> None:
    expect(repr(_bound_box(tmp_path)))


def test_repr_of_fixed_file_is_note_txt(tmp_path: P, expect: E) -> None:
    expect(repr(_bound_box(tmp_path).note))


def test_repr_of_template_includes_count(tmp_path: P, expect: E) -> None:
    expect(repr(_bound_box(tmp_path).logs))


def test_str_of_template_is_the_directory(tmp_path: P, expect: E) -> None:
    expect(str(_bound_box(tmp_path).logs))
