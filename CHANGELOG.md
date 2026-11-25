# Changelog

API by git tag. Signatures: [reference](https://heyentropyyield.github.io/fs-schema/reference/).

## Unreleased

- `Path` and `Pathish` are exported. A node is a `Pathish`, so `Path(days)` is the collection directory. A fixed value has `is_file()`, `is_dir()`, and `node / other` joins a path. Child lookup stays an attribute or `[]`.
- `relative_path` on a node is another path under that node, with `/` separators. A bound schema and `relative_to` both have it.

## v0.8.0

`<name>` is an ancestor capture in the same declaration. A nested dict sees it. A named class does not, unless it sets `capture_refs = True`. An inline dict under that class keeps the flag. A class without the flag still fails at its class statement. On that same fmt, `<name>` next to `{name}` is the field again. The values must be equal, and a different spec is allowed when the type matches. `/<` is a literal `<`.
[Ancestor captures](https://heyentropyyield.github.io/fs-schema/reference/#ancestor-captures)
[example](https://github.com/heyentropyyield/fs-schema/blob/master/examples/parent_capture.py)
[named class](https://github.com/heyentropyyield/fs-schema/blob/master/examples/capture_refs.py)

A named format field starts with a letter. A number is positional.

Python 3.15. `%d` without a year needs parse 1.22.4.

`parse` on a formatted directory feeds that name's captures to the child, same as `format`.

`xor(...)` is an exclusive union. One branch binds, first success.
Unnamed branches promote their children onto the xor. A keyword keeps them behind that branch.
Create through a child or a branch. Bind returns the winning schema.
After bind, a formatted directory's branch name is that branch's matches.
[xor](https://heyentropyyield.github.io/fs-schema/reference/#xor)
[example](https://github.com/heyentropyyield/fs-schema/blob/master/examples/xor_directory.py)

`warn = False` on a schema class silences warnings from that class.
[Warnings](https://heyentropyyield.github.io/fs-schema/reference/#warnings)

## v0.7.3

`len` on a fixed directory or a directory match raises `TypeError`. A collection still has a length.
`if not Schema.bind(path)` is the mismatch.
[Using schemas](https://heyentropyyield.github.io/fs-schema/reference/#using-schemas)

## v0.7.2

`with_` copies a file or directory. `optional=True` makes an exact name optional. A subclass `FILES` list can hold that copy. The original child stays.
[Declaration API](https://heyentropyyield.github.io/fs-schema/reference/#declaration-api)

`bind` reports every mismatch it finds in one `MismatchErr`, one line each. `fast=True` stops at the first.
[Applying schemas](https://heyentropyyield.github.io/fs-schema/reference/#applying-schemas)

`copy_to(follow_symlinks=True)` copies a link to a directory as a directory. `False` copies the link text.
[Symlinks](https://heyentropyyield.github.io/fs-schema/reference/#symlinks)

## v0.7.1

`load(Model)` is the static call. `Loadable` is a file a helper can take. A directory iterates its children.

- **Read**
  [Using schemas](https://heyentropyyield.github.io/fs-schema/reference/#using-schemas)
  - A directory, schema, root, or bound directory iterates its children. A collection iterates its matches.
  - `file.load(Model)` is `Model | Exception` for a static checker. `load()` with no argument is the runtime call. A declared class must be that model or a subclass, or `load` raises `TypeError` before the read. No declared loader uses the argument. A callable loader rejects it.
  - `Loadable` is a bound file or a file match passed into a helper. The helper calls `load(Model)`. A directory is not `Loadable`.
    [Typechecking](https://heyentropyyield.github.io/fs-schema/typechecking/)

## v0.7.0

One directory can carry several schemas. Links and tree copies are their own operations.

- **Declare**
  `Dir(".")`
  [One directory, several schemas](https://heyentropyyield.github.io/fs-schema/reference/#one-directory-several-schemas)
  - `Dir(".", alias=...)` checks another schema against this same directory. The attribute is that schema.
  - An alias is required. `fmt` and `match` do not belong on this form.
  - `optional=True` skips that schema when it does not match. The directory is still there.

- **Write**
  `parse`, `create`, `put`, `link_to`, `copy_to`
  [Creating with schemas](https://heyentropyyield.github.io/fs-schema/reference/#creating-with-schemas)
  - Path inputs are `Pathish`, including a schema node. A string body is text. A path-like body is copied.
  - `format(**captures)` then `create` writes one member. A list of `(captures, payload)` pairs writes many members in one `create`.
    The left side is `captures(*args, **kwargs)`, or a dict of names. A dict is used as `captures`.
    [quickstart](https://github.com/heyentropyyield/fs-schema/blob/master/examples/quickstart.py#L70-L79)
    [several days](https://github.com/heyentropyyield/fs-schema/blob/master/examples/data_delivery_after.py#L147-L154)
  - One bare `(captures, payload)` pair raises `TypeError`. Pass a list of pairs.
  - `link_to` replaces a path with a symlink. `hard=True` hardlinks that file's inode. A string target is a path. The symlink is not followed.
  - `copy_to` copies a file or directory onto a path, a path string, or a schema node.
    `clean=False` keeps names that exist only at the destination. `clean=True` removes the destination first.
    The same path, or one path inside the other, raises `ValueError`.
    A symlink at the destination is replaced. The copy does not write through it.
    [camera roll](https://github.com/heyentropyyield/fs-schema/blob/master/examples/symlink_copy.py)

## v0.6.0

`create` writes a plan. Nested directory overrides merge. `exists_opt(None)` is `None`.

- **Write**
  `relative_to`, `create`, `root`, `format`, `parse`, `put`
  [Creating with schemas](https://heyentropyyield.github.io/fs-schema/reference/#creating-with-schemas)
  - `relative_to` fills paths. `create` writes that plan and does not check the tree.
    [quickstart](https://github.com/heyentropyyield/fs-schema/blob/master/examples/quickstart.py#L70-L79)
  - `create` on a bound schema raises `TypeError`: `use root()`.
  - `dir.create()` makes that directory and required child directories. No files, no optional directories, no collection members.
  - `None` leaves an optional child absent. An unknown alias raises `KeyError`.
  - A collection takes a filename-to-body map, or a list of `(captures, payload)` pairs. Keys that are capture names are rejected.
    [delivery](https://github.com/heyentropyyield/fs-schema/blob/master/examples/data_delivery_after.py#L147-L154)
  - A file collection whose captures were set by `format` takes the body alone. A directory collection does not.
    [one member](https://github.com/heyentropyyield/fs-schema/blob/master/examples/smoke.py#L30-L31)
  - A missing capture raises `TypeError` and names it. Two values for one capture raise `ValueError`.
  - `put` replaces the path in one step. No body writes an empty file. Body: bytes, text, a file to copy, `save`, or a dataclass as JSON.
    [Reading and writing](https://heyentropyyield.github.io/fs-schema/reference/#reading-and-writing)

- **Declare**
  `Schema`, `File`, `Dir`
  [Inheritance and replacement](https://heyentropyyield.github.io/fs-schema/reference/#inheritance-and-replacement)
  - A nested directory override merges children with the base. A file override replaces that file.
  - On the class, a file or a collection exposes `alias`, `fmt`, `match`, `min`, `max`. `Coincident.parts.match`.
  - An exact directory with a schema class is that class. `Parent.child.file.match`.
  - A directory collection exposes `fmt` and `match` on the collection, not the child schema's fields.

- **Bind**
  `Schema.bind`, `exists_opt`, `MismatchErr`
  [Applying schemas](https://heyentropyyield.github.io/fs-schema/reference/#applying-schemas)
  - `bind` takes a string, a `Path`, or any `__fspath__` value, including a schema node. A planned root binds itself.
  - `exists_opt(None)` returns `None`.
    [Fixed directories and files](https://heyentropyyield.github.io/fs-schema/reference/#fixed-directories-and-files)
  - A wrong collection count names dangling symlinks that matched: `(dangling: gone.png)`.
  - Read follows a live symlink. `put` replaces a symlink at that path and does not write through it.

- **Read**
  [Integrations](https://heyentropyyield.github.io/fs-schema/integrations/)
  - `glom` is no longer installed with the package. Navigation examples are in the docs.

## v0.5.0

Exact names and collections use different constructors. `MismatchErr` is falsy.

- **Declare**
  `File`, `Dir`, `dt`, `optional`, `skip_mismatch`
  [Defining schemas](https://heyentropyyield.github.io/fs-schema/reference/#defining-schemas)
  - Exact `File` and `Dir` take a positional name. A collection is keyword-only: `fmt`, `match`, or both.
  - `optional=True` on an exact name is `min=0`.
    [optional file](https://github.com/heyentropyyield/fs-schema/blob/master/examples/glom_navigation.py#L20)
  - `sort`, `sort_rev`, and `skip_mismatch` on an exact name raise `ValueError`.
  - `dt("%Y-%m-%d")` captures `ts`. `dt("%Y-%m-%d", "day")` names it. `dt("%Y-%m-%d", "")` stays positional.
  - `skip_mismatch` drops a formatted name that fails `match`, and a directory member whose children do not match.

- **Bind**
  `Schema.bind`, `MismatchErr`, `is_mismatch`
  [Applying schemas](https://heyentropyyield.github.io/fs-schema/reference/#applying-schemas)
  - `MismatchErr` is falsy. A bound schema is truthy. `if not result` works for `Schema | MismatchErr`.
  - A result that might be another schema still needs `is_mismatch`.
  - A nested schema binds as that class. An optional exact child is `None` when absent.

## v0.4.6

First public. Alpha. `import fs_schema as fss`. Python 3.10-3.14.

- **Declare** - mapping; `name` | `fmt` | `match`; counts, alias, sort; one-base inherit/replace.
  `Schema`, `Layout`, `File`, `Dir`, `FILES`, `dt`
  [Defining schemas](https://heyentropyyield.github.io/fs-schema/reference/#defining-schemas)
- **Bind** - first failure; extras ignored.
  `Schema.bind`, `SchemaRoot.bind`, `MismatchErr`, `is_mismatch`, `raise_mismatch`
  [Applying schemas](https://heyentropyyield.github.io/fs-schema/reference/#applying-schemas)
- **Read** - attr/item access; `PathLike`.
  `Located`, `Match`, `exists_opt`, `.path`, `__fspath__`, `.exists`, `.read_bytes`, `.read_text`, `.args`, `.kwargs`, `.filter`, `.find`, `.where`, `.get`
  [Using schemas](https://heyentropyyield.github.io/fs-schema/reference/#using-schemas)
- **Write** - plan then bind; JSON dataclasses via extras `mashumaro`, `orjson`.
  `Schema.relative_to`, `SchemaRoot`, `.format`, `.root`, `.put`, `.load`, `put`, `raise_exn`
  [Creating with schemas](https://heyentropyyield.github.io/fs-schema/reference/#creating-with-schemas)
- **Types** - generated child attrs; dynamic names stay a union.
  `SchemaRoot[S]`, `__version__`
  [Static typing](https://heyentropyyield.github.io/fs-schema/reference/#static-typing-of-dynamic-children)
