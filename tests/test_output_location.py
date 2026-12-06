"""A chosen output folder per input root: the validator, the engine, `--output`."""

import errno
import io
import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

import deepunzip.main as main
from deepunzip.modules import const, file_utils, render
from deepunzip.modules import events as ev
from deepunzip.modules import output_location as ol
from deepunzip.modules import output_move
from deepunzip.modules import work_pool as wp

from fake_archives import archive, run_pool, write

_real_exit = main._ask_for_user_input_and_exit


def _folder(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _tree(folder: Path) -> list[str]:
    """Every file and folder below `folder`, to show that nothing changed."""
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _resolve(inputs, chosen):
    roots = wp.group_input_roots([str(path) for path in inputs])
    return ol.resolve_output_dirs(
        roots, {str(path): str(folder) for path, folder in chosen.items()}
    )


def _refusal(inputs, chosen) -> ol.OutputRefused:
    with pytest.raises(ol.OutputRefused) as caught:
        _resolve(inputs, chosen)
    return caught.value


# ------------------------------
# The validator
# ------------------------------


def test_folder_outside_the_root_is_accepted_and_not_created(tmp_path):
    root = _folder(tmp_path / "in")
    chosen = tmp_path / "library" / "new"
    before = _tree(tmp_path)

    assert _resolve([root], {root: chosen}) == {str(root): str(chosen)}
    assert _tree(tmp_path) == before


def test_folder_inside_the_root_is_accepted(tmp_path):
    root = _folder(tmp_path / "in")

    assert _resolve([root], {root: root / "done"}) == {str(root): str(root / "done")}


def test_root_without_a_chosen_folder_is_not_listed(tmp_path):
    a, b = _folder(tmp_path / "a"), _folder(tmp_path / "b")

    assert _resolve([a, b], {b: tmp_path / "out"}) == {str(b): str(tmp_path / "out")}
    assert _resolve([a, b], {}) == {}


def test_a_passed_file_names_the_folder_of_its_root(tmp_path):
    root = _folder(tmp_path / "in")
    (root / "a.7z").write_bytes(b"x")

    resolved = _resolve([root / "a.7z"], {root / "a.7z": tmp_path / "out"})

    assert resolved == {str(root): str(tmp_path / "out")}


def test_refused_when_it_is_the_root(tmp_path):
    root = _folder(tmp_path / "in")

    refusal = _refusal([root], {root: root})

    assert refusal.code == "output_is_root"
    assert refusal.folder == str(root) and refusal.root == str(root)


def test_refused_when_it_contains_the_root(tmp_path):
    root = _folder(tmp_path / "a" / "b")

    assert _refusal([root], {root: tmp_path / "a"}).code == "output_contains_root"


def test_refused_when_it_is_or_contains_an_input_path(tmp_path):
    root = _folder(tmp_path / "in")
    picked = _folder(root / "sub") / "x.7z"
    picked.write_bytes(b"x")
    chosen = {root: root / "sub", picked: root / "sub"}

    refusal = _refusal([root, picked], chosen)

    assert refusal.code == "output_contains_input"
    assert refusal.other == str(picked)
    # A folder passed as input next to the root is refused the same way.
    both = {root: root / "sub", root / "sub": root / "sub"}
    assert _refusal([root, root / "sub"], both).code == "output_contains_input"


def test_refused_inside_a_work_directory_of_the_root(tmp_path):
    root = _folder(tmp_path / "in")

    for chosen in (root / "temp.deepunzip-old" / "out", root / "temp.deepunzip-mine"):
        assert _refusal([root], {root: chosen}).code == "output_in_work_dir"


def test_refused_when_it_belongs_to_another_root(tmp_path):
    a, b = _folder(tmp_path / "a"), _folder(tmp_path / "b")

    for chosen in (b, b / "out", b / const.OUTPUT_FOLDER):
        refusal = _refusal([a, b], {a: chosen})
        assert refusal.code == "output_in_other_root"
        assert refusal.root == str(a) and refusal.other == str(b)


def test_refused_when_two_roots_share_one_output_folder(tmp_path):
    a, b = _folder(tmp_path / "a"), _folder(tmp_path / "b")
    out = tmp_path / "out"

    refusal = _refusal([a, b], {a: out, b: out})

    assert refusal.code == "output_shared"
    assert {refusal.root, refusal.other} == {str(a), str(b)}


def test_refused_when_one_merged_root_gets_two_folders(tmp_path):
    outer = _folder(tmp_path / "in")
    inner = _folder(outer / "sub")
    chosen = {outer: tmp_path / "one", inner: tmp_path / "two"}

    refusal = _refusal([outer, inner], chosen)

    assert refusal.code == "output_conflict"
    assert refusal.root == str(outer)
    # The same folder twice is one folder.
    same = {outer: tmp_path / "one", inner: tmp_path / "one"}
    assert _resolve([outer, inner], same) == {str(outer): str(tmp_path / "one")}


def test_refused_when_the_nearest_existing_ancestor_is_a_file(tmp_path):
    root = _folder(tmp_path / "in")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")

    for chosen in (tmp_path / "notes.txt", tmp_path / "notes.txt" / "out"):
        assert _refusal([root], {root: chosen}).code == "output_not_writable"


def test_refused_when_the_nearest_existing_ancestor_is_read_only(tmp_path, monkeypatch):
    root = _folder(tmp_path / "in")
    locked = _folder(tmp_path / "locked")
    asked = []

    def access(path, mode):
        asked.append(str(path))
        return str(path) != str(locked)

    monkeypatch.setattr(ol.os, "access", access)

    assert _refusal([root], {root: locked / "a" / "b"}).code == "output_not_writable"
    assert asked == [str(locked)]
    assert not (locked / "a").exists()


def test_empty_folder_name_is_refused(tmp_path):
    root = _folder(tmp_path / "in")

    assert _refusal([root], {root: " "}).code == "output_not_writable"


def test_folder_for_an_unknown_input_path_is_an_error(tmp_path):
    root = _folder(tmp_path / "in")

    with pytest.raises(ValueError):
        _resolve([root], {tmp_path / "other": tmp_path / "out"})


def _symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links here")


def test_symbolic_link_to_the_root_is_the_root(tmp_path):
    root = _folder(tmp_path / "in")
    _symlink(tmp_path / "link", root)

    assert _refusal([root], {root: tmp_path / "link"}).code == "output_is_root"
    assert _refusal([tmp_path / "link"], {tmp_path / "link": root}).code == (
        "output_is_root"
    )


def test_folder_reached_through_a_link_is_spelled_below_the_root(tmp_path):
    root = _folder(tmp_path / "in")
    _symlink(tmp_path / "link", root)

    resolved = _resolve([root], {root: tmp_path / "link" / "done"})

    assert resolved == {str(root): str(root / "done")}
    work = tmp_path / "link" / "temp.deepunzip-old" / "out"
    assert _refusal([root], {root: work}).code == "output_in_work_dir"


def test_another_letter_case_is_the_same_folder_where_case_is_ignored(tmp_path):
    root = _folder(tmp_path / "Input")
    other_case = tmp_path / "INPUT"
    if not other_case.exists():
        pytest.skip("this file system tells letter case apart")

    assert _refusal([root], {root: other_case}).code == "output_is_root"
    assert _resolve([root], {root: other_case / "Done"}) == {
        str(root): str(root / "Done")
    }


def test_another_letter_case_is_another_folder_where_case_matters(tmp_path):
    root = _folder(tmp_path / "Input")
    other_case = tmp_path / "INPUT"
    if other_case.exists():
        pytest.skip("this file system ignores letter case")

    # Only one of the two exists, so they cannot be the same place.
    assert _resolve([root], {root: other_case}) == {str(root): str(other_case)}


def _case_matters(folder: Path) -> bool:
    probe = folder / "CaseProbe"
    probe.mkdir()
    try:
        return not (folder / "caseprobe").exists()
    finally:
        probe.rmdir()


def test_new_folders_differing_in_case_are_two_folders_where_case_matters(tmp_path):
    first, second = _folder(tmp_path / "a"), _folder(tmp_path / "b")
    if not _case_matters(tmp_path):
        pytest.skip("this file system ignores letter case")
    out, other = tmp_path / "lib" / "out", tmp_path / "lib" / "OUT"

    # Neither exists yet: on this file system they are still two folders.
    assert _resolve([first, second], {first: out, second: other}) == {
        str(first): str(out),
        str(second): str(other),
    }
    file_a, file_b = first / "x.7z", first / "y.7z"
    write(file_a, "x")
    write(file_b, "y")
    refused = _refusal([file_a, file_b], {file_a: out, file_b: other})
    assert refused.code == "output_conflict"


def test_new_folders_differing_in_case_are_one_folder_where_case_is_ignored(
    tmp_path, monkeypatch
):
    first, second = _folder(tmp_path / "a"), _folder(tmp_path / "b")
    monkeypatch.setattr(ol, "_ignores_case", lambda folder: True)
    out, other = tmp_path / "lib" / "out", tmp_path / "lib" / "OUT"

    assert _refusal([first, second], {first: out, second: other}).code == (
        "output_shared"
    )


def test_folder_in_another_folders_work_directory_is_refused(tmp_path):
    root = _folder(tmp_path / "in")
    other = _folder(tmp_path / "other" / "temp.deepunzip-1234")
    before = _tree(tmp_path)

    refused = _refusal([root], {root: other / "out"})

    assert refused.code == "output_in_work_dir"
    assert _tree(tmp_path) == before


# ------------------------------
# The input scan
# ------------------------------


def _names(paths) -> list[str]:
    return sorted(Path(path).name for path in paths)


def _root_with_earlier_output(tmp_path) -> Path:
    root = _folder(tmp_path / "in")
    (root / "a.7z").write_bytes(b"a")
    (_folder(root / "done" / "deep") / "older.7z").write_bytes(b"x")
    (root / "done" / "old.7z").write_bytes(b"x")
    (_folder(root / const.OUTPUT_FOLDER) / "default.7z").write_bytes(b"x")
    return root


def test_scan_skips_the_chosen_output_folder_and_still_skips_unzipped(tmp_path):
    root = _root_with_earlier_output(tmp_path)

    scanned = file_utils.read_dir([str(root)], output_dir=str(root / "done"))

    assert _names(scanned) == ["a.7z"]


def test_scan_without_a_chosen_folder_reads_it_like_any_folder(tmp_path):
    root = _root_with_earlier_output(tmp_path)

    assert _names(file_utils.read_dir([str(root)])) == ["a.7z", "old.7z", "older.7z"]


def test_scan_skips_the_output_folder_when_it_is_the_walked_folder(tmp_path):
    root = _root_with_earlier_output(tmp_path)
    done = str(root / "done")

    assert file_utils.read_dir([done], output_dir=done) == []
    assert _names(file_utils.read_dir([done, str(root)], output_dir=done)) == ["a.7z"]


def test_scan_knows_the_output_folder_under_another_spelling(tmp_path):
    root = _root_with_earlier_output(tmp_path)
    _symlink(tmp_path / "link", root)

    scanned = file_utils.read_dir([str(root)], output_dir=str(tmp_path / "link/done"))

    assert _names(scanned) == ["a.7z"]


# ------------------------------
# The work pool
# ------------------------------


def test_pool_writes_to_a_folder_outside_the_root_and_makes_no_unzipped(tmp_path):
    root = _folder(tmp_path / "in")
    out = tmp_path / "library" / "new"
    write(root / "A.7z", archive({"a.txt": "a"}))

    result, _ = run_pool(root, output_dir=str(out))

    assert result.output_dir == str(out)
    assert (out / "a.txt").read_text(encoding="utf-8") == "a"
    assert _tree(root) == []  # no unzipped/, no work directory, source deleted


@pytest.fixture
def other_volume(monkeypatch):
    """The `library` folder is on another volume: no rename reaches it."""
    real_rename = os.rename

    def rename(source, target, **kwargs):
        if "library" in Path(target).parts and "library" not in Path(source).parts:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_rename(source, target, **kwargs)

    monkeypatch.setattr(wp.os, "rename", rename)
    real_link = os.link

    def link(source, target, **kwargs):
        if "library" in Path(target).parts and "library" not in Path(source).parts:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_link(source, target, **kwargs)

    monkeypatch.setattr(wp.os, "link", link)


def test_move_to_another_volume_goes_through_a_temporary_name(
    tmp_path, monkeypatch, other_volume
):
    root = _folder(tmp_path / "in")
    out = tmp_path / "library"
    write(root / "A.7z", archive({"a.txt": "a"}))
    renamed = []
    real_publish = output_move._publish

    def publish(source, target):
        if os.path.basename(target) == "a.txt" and source.startswith(str(out)):
            renamed.append((os.path.dirname(source), os.path.exists(target)))
        return real_publish(source, target)

    monkeypatch.setattr(output_move, "_publish", publish)

    result, _ = run_pool(root, output_dir=str(out))

    # Copied next to its final name, which did not exist until the rename.
    assert renamed == [(str(out), False)]
    assert os.listdir(out) == ["a.txt"]
    assert (out / "a.txt").read_text(encoding="utf-8") == "a"
    assert result.unresolved == [] and _tree(root) == []


def test_failed_copy_to_another_volume_leaves_no_partial_file(
    tmp_path, monkeypatch, other_volume
):
    root = _folder(tmp_path / "in")
    out = tmp_path / "library"
    write(root / "A.7z", archive({"movie.mkv": "m" * 1000, "ok.txt": "o"}))
    real_copy = wp.shutil.copy2

    def copy(source, target, **kwargs):
        if os.path.basename(source) == "movie.mkv":
            with open(target, "w", encoding="utf-8") as handle:
                handle.write("half")
            raise OSError(errno.ENOSPC, "No space left on device")
        return real_copy(source, target, **kwargs)

    monkeypatch.setattr(wp.shutil, "copy2", copy)

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert os.listdir(out) == ["ok.txt"]
    assert [(i.name, i.reason) for i in result.unresolved] == [
        ("movie.mkv", "move failed")
    ]
    assert result.work_dir_kept and (root / "A.7z").exists()

    # The next run finds no partial file to mistake for another movie.mkv.
    monkeypatch.setattr(wp.shutil, "copy2", real_copy)
    result, _ = run_pool(
        root, sources=[str(root / "A.7z")], output_dir=str(out), run_id="again"
    )

    assert sorted(os.listdir(out)) == ["movie.mkv", "ok.txt"]
    assert result.unresolved == []


def test_move_never_replaces_a_file_that_is_already_there(tmp_path):
    source = _folder(tmp_path / "work") / "a.txt"
    source.write_text("new", encoding="utf-8")
    taken = _folder(tmp_path / "out") / "a.txt"
    taken.write_text("theirs", encoding="utf-8")

    with pytest.raises(FileExistsError):
        wp.move_file(str(source), str(taken))

    assert taken.read_text(encoding="utf-8") == "theirs"
    assert source.read_text(encoding="utf-8") == "new"


def test_copy_to_another_volume_never_replaces_a_file_that_is_already_there(
    tmp_path, other_volume
):
    source = _folder(tmp_path / "work") / "a.txt"
    source.write_text("new", encoding="utf-8")
    taken = _folder(tmp_path / "library") / "a.txt"
    taken.write_text("theirs", encoding="utf-8")

    with pytest.raises(FileExistsError):
        wp.move_file(str(source), str(taken))

    assert taken.read_text(encoding="utf-8") == "theirs"
    assert source.read_text(encoding="utf-8") == "new"
    assert os.listdir(taken.parent) == ["a.txt"]  # no partial file is left


def test_name_taken_by_another_writer_during_the_move_gets_a_number(tmp_path):
    root = _folder(tmp_path / "in")
    out = tmp_path / "library"
    write(root / "A.7z", archive({"a.txt": "ours"}))

    def mover(source, target):
        if not os.path.exists(out / "a.txt"):
            write(out / "a.txt", "theirs")  # another run published it first
        return wp.move_file(source, target)

    result, _ = run_pool(root, output_dir=str(out), mover=mover)

    assert (out / "a.txt").read_text(encoding="utf-8") == "theirs"
    assert (out / "a_1.txt").read_text(encoding="utf-8") == "ours"
    assert result.unresolved == []


def test_linked_output_folder_that_leads_into_a_work_directory_is_not_used(
    tmp_path,
):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    work = _folder(tmp_path / "other" / "temp.deepunzip-1234" / "x")
    _symlink(out / "sub", work)
    write(root / "A.7z", archive({"sub/a.txt": "a", "b.txt": "b"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    # The next run in "other" would remove it as a leftover, after this one
    # deleted A.7z: the file is kept back and so is the archive.
    assert os.listdir(work) == []
    assert [(i.name, i.reason) for i in result.unresolved] == [("a.txt", "move failed")]
    assert (out / "b.txt").exists() and (root / "A.7z").exists()


def test_link_below_the_output_folder_that_leads_elsewhere_is_not_followed(tmp_path):
    """Only the output folder was chosen: a link inside it that leads out
    of it would put files where nobody asked for them."""
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    elsewhere = _folder(tmp_path / "disk" / "films")
    _symlink(out / "sub", elsewhere)
    write(root / "A.7z", archive({"sub/a.txt": "a", "b.txt": "b"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert os.listdir(elsewhere) == []
    assert [(i.name, i.reason) for i in result.unresolved] == [("a.txt", "move failed")]
    assert (out / "b.txt").exists() and (root / "A.7z").exists()


def test_link_below_the_output_folder_that_stays_inside_it_is_followed(tmp_path):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    inside = _folder(out / "films")
    _symlink(out / "sub", inside)
    write(root / "A.7z", archive({"sub/a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert os.listdir(inside) == ["a.txt"] and result.unresolved == []


def test_containment_compares_folders_by_identity_not_by_spelling(
    monkeypatch, tmp_path
):
    """A case-insensitive volume may spell the output folder differently
    after links are followed; the place on disk is what counts."""
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    alias = tmp_path / "alias"
    _symlink(alias, out)
    write(root / "A.7z", archive({"sub/a.txt": "a"}))
    real_realpath = os.path.realpath

    def other_spelling(path, *args, **kwargs):
        # The destination resolves to the same folder under another name,
        # as macOS may report it in another letter case.
        found = real_realpath(path, *args, **kwargs)
        inside = os.path.join(str(out), "sub")
        if found == inside or found.startswith(inside + os.sep):
            return os.path.join(str(alias), os.path.relpath(found, str(out)))
        return found

    monkeypatch.setattr(wp.os.path, "realpath", other_spelling)

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert result.unresolved == []
    assert (out / "sub" / "a.txt").read_text(encoding="utf-8") == "a"


def test_folders_that_differ_only_in_case_are_different_places(tmp_path):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    if not _case_matters(out):
        pytest.skip("this file system ignores letter case")
    other = _folder(tmp_path / "LIBRARY")
    _symlink(out / "sub", other)
    write(root / "A.7z", archive({"sub/a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert os.listdir(other) == []
    assert [(i.name, i.reason) for i in result.unresolved] == [("a.txt", "move failed")]


def test_output_folder_that_is_itself_a_link_elsewhere_is_used(tmp_path):
    """The chosen folder may be a link: it is where the user pointed."""
    root = _folder(tmp_path / "in")
    target = _folder(tmp_path / "disk" / "library")
    out = tmp_path / "library"
    _symlink(out, target)
    write(root / "A.7z", archive({"sub/a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert os.listdir(target / "sub") == ["a.txt"] and result.unresolved == []


def test_identical_file_linked_from_outside_the_output_is_not_the_output(tmp_path):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    elsewhere = _folder(tmp_path / "disk")
    write(elsewhere / "a.txt", "a")
    try:
        (out / "a.txt").symlink_to(elsewhere / "a.txt")
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links here")
    write(root / "A.7z", archive({"a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert (out / "a_1.txt").read_text(encoding="utf-8") == "a"
    assert result.unresolved == []


def test_symbolic_link_moves_to_another_volume_as_a_link(tmp_path, other_volume):
    source = tmp_path / "work" / "link.txt"
    _folder(source.parent)
    try:
        source.symlink_to("target.txt")
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links here")
    out = _folder(tmp_path / "library")

    wp.move_file(str(source), str(out / "link.txt"))

    assert os.readlink(out / "link.txt") == "target.txt"
    assert not os.path.lexists(source) and os.listdir(out) == ["link.txt"]


posix_only = pytest.mark.skipif(
    os.name == "nt", reason="a rename on Windows already refuses"
)


@posix_only
def test_move_without_hard_links_never_replaces_a_file_published_meanwhile(
    tmp_path, monkeypatch
):
    source = _folder(tmp_path / "work") / "a.txt"
    source.write_text("new", encoding="utf-8")
    taken = _folder(tmp_path / "out") / "a.txt"
    taken.write_text("theirs", encoding="utf-8")

    def no_link(*args, **kwargs):
        raise OSError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(wp.os, "link", no_link)
    # Another writer publishes right after this one found the name free.
    monkeypatch.setattr(wp.os.path, "lexists", lambda path: False)

    with pytest.raises(FileExistsError):
        wp.move_file(str(source), str(taken))

    assert taken.read_text(encoding="utf-8") == "theirs"
    assert source.read_text(encoding="utf-8") == "new"


@posix_only
def test_move_without_hard_links_publishes_under_a_free_name(tmp_path, monkeypatch):
    source = _folder(tmp_path / "work") / "a.txt"
    source.write_text("new", encoding="utf-8")
    target = _folder(tmp_path / "out") / "a.txt"

    def no_link(*args, **kwargs):
        raise OSError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(wp.os, "link", no_link)

    wp.move_file(str(source), str(target))

    assert target.read_text(encoding="utf-8") == "new"
    assert not source.exists() and os.listdir(target.parent) == ["a.txt"]


def test_default_output_folder_that_links_into_a_work_directory_is_not_used(
    tmp_path,
):
    root = _folder(tmp_path / "in")
    work = _folder(tmp_path / "other" / "temp.deepunzip-1234" / "x")
    _symlink(root / "unzipped", work)
    write(root / "A.7z", archive({"a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")])

    assert os.listdir(work) == []
    assert [(i.name, i.reason) for i in result.unresolved] == [("a.txt", "move failed")]
    assert (root / "A.7z").exists()


def test_output_of_a_root_inside_a_work_directory_is_refused(tmp_path):
    root = _folder(tmp_path / "other" / "temp.deepunzip-1234" / "in")

    assert _refusal([root], {root: root / "out"}).code == "output_in_work_dir"


def test_identical_file_in_a_linked_work_directory_is_not_taken_as_the_output(
    tmp_path,
):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    work = _folder(tmp_path / "other" / "temp.deepunzip-1234" / "x")
    write(work / "a.txt", "a")
    _symlink(out / "sub", work)
    write(root / "A.7z", archive({"sub/a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    # The copy there is removed by the next run in "other": A.7z stays.
    assert [(i.name, i.reason) for i in result.unresolved] == [("a.txt", "move failed")]
    assert (root / "A.7z").exists()


def test_identical_file_linked_from_a_work_directory_is_not_taken_as_the_output(
    tmp_path,
):
    root = _folder(tmp_path / "in")
    out = _folder(tmp_path / "library")
    work = _folder(tmp_path / "other" / "temp.deepunzip-1234")
    write(work / "a.txt", "a")
    try:
        (out / "a.txt").symlink_to(work / "a.txt")
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links here")
    write(root / "A.7z", archive({"a.txt": "a"}))

    result, _ = run_pool(root, sources=[str(root / "A.7z")], output_dir=str(out))

    assert (out / "a_1.txt").read_text(encoding="utf-8") == "a"
    assert result.unresolved == []


# ------------------------------
# The engine: extract_files
# ------------------------------


@pytest.fixture
def engine(monkeypatch):
    """Fake 7-Zip: `<name>.7z` holds `<name>.txt`. Lists the engine check
    ("check") and every archive that was extracted."""
    calls = []

    def resolve(*args):
        calls.append("check")
        return "7z"

    def extract(archive_path, output_path, password="", **kwargs):
        calls.append(Path(archive_path).name)
        name = Path(archive_path).stem
        (Path(output_path) / f"{name}.txt").write_text(name, encoding="utf-8")
        return True

    monkeypatch.setattr(main.archive_utils, "resolve_seven_zip_path", resolve)
    monkeypatch.setattr(
        main.archive_utils,
        "is_valid_archive",
        lambda path, *args, **kwargs: Path(path).suffix == ".7z",
    )
    monkeypatch.setattr(main.archive_utils, "extractArchiveWith7z", extract)
    monkeypatch.setattr(main.file_utils, "send2trash", lambda path: Path(path).unlink())
    return calls


def _extract(inputs, chosen):
    return main.extract_files(
        [str(path) for path in inputs],
        interactive=False,
        output_dirs={str(path): str(folder) for path, folder in chosen.items()},
    )


def test_engine_writes_to_the_chosen_folder(engine, tmp_path):
    root = _folder(tmp_path / "in")
    (root / "a.7z").write_bytes(b"x")
    out = tmp_path / "library"

    (result,) = _extract([root], {root: out})

    assert result.output_dir == str(out)
    assert (out / "a.txt").read_text(encoding="utf-8") == "a"
    assert _tree(root) == []


def test_each_root_has_its_own_folder_chosen_or_default(engine, tmp_path):
    a, b = _folder(tmp_path / "a"), _folder(tmp_path / "b")
    (a / "a.7z").write_bytes(b"x")
    (b / "b.7z").write_bytes(b"x")

    first, second = _extract([a, b], {a: tmp_path / "out"})

    assert first.output_dir == str(tmp_path / "out")
    assert second.output_dir == str(b / const.OUTPUT_FOLDER)
    assert _tree(tmp_path / "out") == ["a.txt"]
    assert _tree(b) == [const.OUTPUT_FOLDER, f"{const.OUTPUT_FOLDER}/b.txt"]


def test_chosen_folder_inside_the_root_is_not_scanned(engine, tmp_path):
    root = _folder(tmp_path / "in")
    (root / "a.7z").write_bytes(b"x")
    (_folder(root / "done") / "old.7z").write_bytes(b"x")

    _extract([root], {root: root / "done"})

    assert engine == ["a.7z"]
    assert _tree(root) == ["done", "done/a.txt", "done/old.7z"]

    # A later run that does not choose it again reads it like any folder.
    main.extract_files([str(root)], interactive=False)

    assert engine == ["a.7z", "old.7z"]


def test_nothing_to_extract_leaves_no_output_folder(engine, tmp_path):
    root = _folder(tmp_path / "in")
    (root / "readme.txt").write_text("hello", encoding="utf-8")

    (result,) = _extract([root], {root: tmp_path / "library" / "new"})

    assert result.output_files == []
    assert not (tmp_path / "library").exists()
    assert _tree(root) == ["readme.txt"]


def test_engine_refuses_before_any_root_is_touched(engine, tmp_path):
    a, b = _folder(tmp_path / "a"), _folder(tmp_path / "b")
    (a / "a.7z").write_bytes(b"x")
    (b / "b.7z").write_bytes(b"x")
    before = _tree(tmp_path)

    with pytest.raises(ol.OutputRefused) as caught:
        _extract([a, b], {b: b})

    assert caught.value.code == "output_is_root"
    assert engine == [] and _tree(tmp_path) == before


# ------------------------------
# The command line
# ------------------------------


def _capture_run(monkeypatch) -> list:
    calls: list = []

    def run(paths, use_recycle_bin=True, json_mode=False, **options):
        calls.append((paths, options))
        return 0

    monkeypatch.setattr(main, "run", run)
    monkeypatch.setattr(main, "_ask_for_user_input_and_exit", lambda *a, **k: None)
    return calls


@pytest.mark.parametrize(
    "args",
    [
        ["IN", "--output", "OUT"],
        ["--output", "OUT", "IN"],
        ["IN", "--output=OUT"],
        ["--permanent-delete", "--output", "OUT", "IN"],
    ],
)
def test_output_option_is_accepted_before_and_after_the_paths(
    monkeypatch, tmp_path, args
):
    calls = _capture_run(monkeypatch)
    out = str(tmp_path / "out")
    argv = [a.replace("IN", str(tmp_path)).replace("OUT", out) for a in args]

    result = CliRunner().invoke(main.app, argv)

    assert result.exit_code == 0, result.output
    assert calls == [([str(tmp_path)], {"output": out})]


def test_without_the_option_no_folder_is_chosen(monkeypatch, tmp_path):
    calls = _capture_run(monkeypatch)

    CliRunner().invoke(main.app, [str(tmp_path)])

    assert calls == [([str(tmp_path)], {"output": None})]


@pytest.mark.parametrize("args", [["-o", "OUT"], ["-old.zip"]])
def test_there_is_no_short_form(monkeypatch, tmp_path, args):
    """`-old.zip` is a mistyped path, as before, never `--output ld.zip`."""
    calls = _capture_run(monkeypatch)

    result = CliRunner().invoke(main.app, [str(tmp_path), *args])

    assert result.exit_code == 2
    assert calls == []


def _inputs(tmp_path) -> None:
    for name in ("a", "b"):
        (_folder(tmp_path / name) / f"{name}.7z").write_bytes(b"x")
    (_folder(tmp_path / "a" / "sub") / "x.7z").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")


# Refusal code → input paths and output folder, relative to the test folder.
REFUSED = {
    "output_multiple_roots": (["a", "b"], "out"),
    "output_is_root": (["a"], "a"),
    "output_contains_root": (["a/sub"], "a"),
    "output_contains_input": (["a", "a/sub/x.7z"], "a/sub"),
    "output_in_work_dir": (["a"], "a/temp.deepunzip-old/out"),
    "output_not_writable": (["a"], "notes.txt/out"),
}


def _refused_args(tmp_path, code) -> list[str]:
    paths, output = REFUSED[code]
    return [*(str(tmp_path / p) for p in paths), "--output", str(tmp_path / output)]


def _cli(monkeypatch, args):
    monkeypatch.setattr(main, "_ask_for_user_input_and_exit", _real_exit)
    return CliRunner().invoke(main.app, args)


@pytest.mark.parametrize("code", REFUSED)
def test_refused_output_exits_2_before_anything_is_touched(
    engine, monkeypatch, tmp_path, code
):
    _inputs(tmp_path)
    before = _tree(tmp_path)

    result = _cli(monkeypatch, _refused_args(tmp_path, code))

    assert result.exit_code == 2
    assert "exit code 2" in result.output
    # No engine check, no rename, no work directory, no output folder.
    assert engine == [] and _tree(tmp_path) == before


@pytest.mark.parametrize("code", REFUSED)
def test_refused_output_under_json_has_start_error_and_summary(
    engine, monkeypatch, tmp_path, code
):
    _inputs(tmp_path)
    before = _tree(tmp_path)

    result = _cli(monkeypatch, ["--json", *_refused_args(tmp_path, code)])
    lines = [json.loads(line) for line in result.stdout.splitlines()]

    assert result.exit_code == 2
    assert [line["event"] for line in lines] == ["start", "error", "summary"]
    assert lines[1]["code"] == code and lines[1]["detail"]
    assert lines[-1]["status"] == "error" and lines[-1]["exit"] == 2
    assert engine == [] and _tree(tmp_path) == before


@pytest.mark.parametrize("language", ["en", "zh", "zh-TW", "ja", "ko"])
def test_refusal_is_explained_in_each_language(engine, monkeypatch, tmp_path, language):
    from deepunzip.modules import i18n

    i18n.set_language(language)
    _inputs(tmp_path)
    folder = str(tmp_path / "a")

    result = _cli(monkeypatch, [folder, "--output", folder])

    assert i18n.t("error.output_is_root", folder=folder, root=folder) in result.output
    assert folder in result.output


def test_output_option_extracts_to_the_folder(engine, monkeypatch, tmp_path):
    _inputs(tmp_path)
    out = tmp_path / "library"

    result = _cli(
        monkeypatch, ["--json", str(tmp_path / "b"), "--output", str(out), "-pd"]
    )
    lines = [json.loads(line) for line in result.stdout.splitlines()]

    assert result.exit_code == 0, result.output
    assert engine == ["check", "b.7z"]
    assert lines[-1]["output_dirs"] == [str(out)]
    assert _tree(out) == ["b.txt"] and _tree(tmp_path / "b") == []


# ------------------------------
# Output for people and for programs
# ------------------------------


def _rendered(root, json_mode, **pool_kwargs) -> str:
    """One root with an inner archive nobody can open, as the CLI shows it."""
    write(root / "A.7z", archive({"inner.rar": archive({"x": "x"}, "zz")}))
    stream = io.StringIO()
    renderer = render.create_renderer(json_mode=json_mode, stream=stream)
    renderer(ev.RunStarted("9.9.9", (str(root),)))
    renderer(ev.RootStarted(1, str(root)))
    result, _ = run_pool(root, emit=renderer, **pool_kwargs)
    renderer(ev.RunFinished((result,), 1, 2.5))
    return stream.getvalue()


def _json_events(text) -> dict:
    lines = [json.loads(line) for line in text.splitlines()]
    return {line["event"]: line for line in lines}


def test_tree_names_a_chosen_folder_inside_the_root(tmp_path):
    root = _folder(tmp_path / "in")

    out = _rendered(root, json_mode=False, output_dir=str(root / "done"))

    assert "inner.rar: wrong or missing password → done/inner.rar" in out
    assert f"output: 1 file → {root / 'done'}" in out
    assert const.OUTPUT_FOLDER not in out


def test_tree_gives_the_full_path_in_a_folder_outside_the_root(tmp_path):
    root = _folder(tmp_path / "in")
    library = tmp_path / "library"

    out = _rendered(root, json_mode=False, output_dir=str(library))

    assert f"inner.rar: wrong or missing password → {library / 'inner.rar'}" in out
    assert f"output: 1 file → {library}" in out
    assert const.OUTPUT_FOLDER not in out


def test_json_location_stays_relative_inside_the_root(tmp_path):
    root = _folder(tmp_path / "in")

    events = _json_events(_rendered(root, True, output_dir=str(root / "done")))

    assert events["unresolved"]["preserved_to"] == "done/inner.rar"
    assert events["summary"]["output_dirs"] == [str(root / "done")]


def test_json_location_is_absolute_outside_the_root(tmp_path):
    root = _folder(tmp_path / "in")
    library = tmp_path / "library"

    events = _json_events(_rendered(root, True, output_dir=str(library)))

    assert events["unresolved"]["preserved_to"] == str(library / "inner.rar")
    assert events["summary"]["output_dirs"] == [str(library)]
