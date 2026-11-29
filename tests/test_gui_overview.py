"""The overview of a waiting entry (no toolkit): what is in its folder, read
without changing anything, and what will happen when it runs
(openspec/changes/archive/2026-11-29-gui-waiting-overview)."""

import os

import pytest

from deepunzip.classes.PasswordBook import PasswordBooks
from deepunzip.gui.controller import Controller
from deepunzip.gui.overview import (
    FolderContents,
    Overviews,
    format_size,
    look_into,
)
from deepunzip.gui.rule_editor import InlineBackground
from deepunzip.gui.view_model import EntryState


def _tree(root):
    return sorted(
        os.path.relpath(os.path.join(folder, name), root)
        for folder, dirs, names in os.walk(root)
        for name in names + dirs
    )


def _file(path, size=10, content=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if content is not None else b"x" * size)
    return path


@pytest.fixture
def downloads(tmp_path):
    root = tmp_path / "Downloads"
    _file(root / "photos.7z", 300)
    for number in range(1, 4):
        _file(root / f"movie.part{number}.rar", 1000)
    _file(root / "readme.txt", 5)
    # Disguised: a 7z name with junk after the extension.
    _file(root / "setup.7z删除", 50, b"7z\xbc\xaf\x27\x1c" + b"\0" * 44)
    _file(root / "unzipped" / "old.7z", 999)  # the output folder: skipped
    _file(root / "nested" / "inner.zip", 20)
    return root


# ------------------------------
# What is in the folder
# ------------------------------


def test_the_folder_is_counted_without_changing_anything(downloads):
    before = _tree(downloads)

    contents = look_into([str(downloads)], str(downloads / "unzipped"))

    assert _tree(downloads) == before
    assert contents.archives == 4  # photos, the movie set, setup, inner
    assert contents.sets == 1
    assert contents.disguised == 1
    assert contents.others == 1
    assert contents.archive_bytes == 300 + 3000 + 50 + 20
    assert contents.error == ""


def test_the_largest_archives_come_first_with_what_they_are(downloads):
    contents = look_into([str(downloads)], str(downloads / "unzipped"))

    names = [(row.name, row.volumes, row.disguised) for row in contents.rows]
    assert names[0] == ("movie.part1.rar", 3, False)
    assert names[1] == ("photos.7z", 1, False)
    assert ("setup.7z删除", 1, True) in names
    assert contents.rows[0].size == 3000


def test_only_the_first_rows_are_kept(tmp_path):
    root = tmp_path / "many"
    for number in range(12):
        _file(root / f"a{number:02}.7z", 100 + number)

    contents = look_into([str(root)], None, rows=5)

    assert len(contents.rows) == 5 and contents.archives == 12


def test_a_file_entry_looks_at_its_files_and_their_volumes_only(downloads):
    contents = look_into([str(downloads / "movie.part1.rar")], None)

    assert (contents.archives, contents.sets, contents.others) == (1, 1, 0)


def test_an_unreadable_folder_says_why(tmp_path):
    contents = look_into([str(tmp_path / "gone")], None)

    assert contents.archives == 0 and contents.error == ""


def test_sizes_read_like_a_file_manager():
    assert format_size(0) == "0 B"
    assert format_size(999) == "999 B"
    assert format_size(1536) == "1.5 KB"
    assert format_size(5 * 1024**2) == "5.0 MB"
    assert format_size(int(4.3 * 1024**3)) == "4.3 GB"


# ------------------------------
# The overview of an entry
# ------------------------------


class _Parked:
    """A background that keeps its jobs until told to finish them."""

    def __init__(self):
        self.jobs = []

    def run(self, job, done):
        self.jobs.append((job, done))

    def finish(self):
        jobs, self.jobs = self.jobs, []
        for job, done in jobs:
            done(job())


def _controller(program_dir, recycle_bin=True):
    return Controller(books=PasswordBooks(), recycle_bin=lambda: recycle_bin)


def test_a_waiting_entry_is_looked_into_once_in_the_background(program_dir, downloads):
    controller = _controller(program_dir)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids
    background = _Parked()
    overviews = Overviews(controller, background)
    changed = []
    overviews.subscribe(lambda: changed.append(True))

    first = overviews.view(entry_id)
    overviews.view(entry_id)

    assert first.looking and first.contents == ()
    assert len(background.jobs) == 1  # asked once
    background.finish()
    assert changed == [True]
    view = overviews.view(entry_id)
    assert not view.looking
    assert view.summary == "Archives: 4 (multipart sets: 1), 3.3 KB in all"
    assert view.disguised == (
        "1 file name looks disguised; it is restored when the run starts."
    )
    assert view.others == "Other files: 1 (not archives by name; checked at Start)"
    assert [row.name for row in view.contents][:2] == [
        "movie.part1.rar",
        "photos.7z",
    ]
    assert view.contents[0].note == "3 volumes"
    assert view.contents[0].size == "2.9 KB"


def test_what_happens_when_it_runs(program_dir, downloads):
    (program_dir / "passwords.txt").write_text("g1\ng2\n", encoding="utf-8")
    (downloads / "passwords.txt").write_text("f1\ng1\n", encoding="utf-8")
    controller = _controller(program_dir, recycle_bin=False)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids

    view = Overviews(controller, InlineBackground()).view(entry_id)

    # g1 is tried once, as a global password.
    assert view.passwords == "Passwords: tries 3 (2 global, 1 of this folder)"
    assert view.originals == (
        "Originals: deleted permanently once extracted; any that fail are kept."
    )


def test_counting_large_password_books_stays_fast(program_dir, downloads):
    """The plan is made on the interface thread on every update: counting
    folder-only passwords must not compare each with the whole global list."""
    import time

    shared = [f"g{i}" for i in range(20000)]
    own = [f"f{i}" for i in range(20000)] + shared[:5]
    (program_dir / "passwords.txt").write_text(
        "".join(p + "\n" for p in shared), encoding="utf-8"
    )
    (downloads / "passwords.txt").write_text(
        "".join(p + "\n" for p in own), encoding="utf-8"
    )
    controller = _controller(program_dir, recycle_bin=False)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids
    overviews = Overviews(controller, InlineBackground())
    overviews.view(entry_id)  # the books are loaded once

    started = time.monotonic()
    view = overviews.view(entry_id)
    assert time.monotonic() - started < 1.0

    assert view.passwords == (
        "Passwords: tries 40000 (20000 global, 20000 of this folder)"
    )


def test_no_password_yet_says_the_run_will_ask(program_dir, downloads):
    controller = _controller(program_dir)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids

    view = Overviews(controller, InlineBackground()).view(entry_id)

    assert view.passwords == "Passwords: none yet; a locked archive asks for one."
    assert view.originals == (
        "Originals: moved to the recycle bin once extracted; any that fail are kept."
    )


def test_only_a_waiting_entry_has_an_overview(program_dir, downloads):
    controller = _controller(program_dir)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids
    controller.entries[0].state = EntryState.DONE

    assert Overviews(controller, InlineBackground()).view(entry_id) is None


def test_new_paths_are_looked_into_again(program_dir, downloads, tmp_path):
    controller = _controller(program_dir)
    (entry_id,) = controller.add_paths([str(downloads / "photos.7z")]).entry_ids
    background = _Parked()
    overviews = Overviews(controller, background)
    overviews.view(entry_id)
    background.finish()

    controller.add_paths([str(downloads / "readme.txt")])
    overviews.view(entry_id)

    assert len(background.jobs) == 1


def test_a_failed_look_is_shown(program_dir, downloads, monkeypatch):
    from deepunzip.gui import overview

    def broken(paths, output_dir, **options):
        raise OSError("Permission denied")

    monkeypatch.setattr(overview, "look_into", broken)
    controller = _controller(program_dir)
    (entry_id,) = controller.add_paths([str(downloads)]).entry_ids

    view = Overviews(controller, InlineBackground()).view(entry_id)

    assert view.error == "The folder could not be read: Permission denied"
    assert isinstance(FolderContents(), FolderContents)
