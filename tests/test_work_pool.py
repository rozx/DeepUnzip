"""Work pool tests with a fake engine (no 7-Zip); helpers in fake_archives.py."""

import json
import os
import subprocess
import sys

import pytest

from deepunzip.modules import multipart_assembly as ma
from deepunzip.modules import output_move
from deepunzip.modules import work_pool as wp

from fake_archives import (
    FakeEngine,
    archive,
    deleted,
    output_files,
    run_pool,
    uncloak_suffix,
    volume,
    write,
    Remover,
)

# ------------------------------
# Input roots
# ------------------------------


def test_input_roots_merge_nested_roots(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    single = tmp_path / "c" / "x.7z"
    write(single, archive({}))
    roots = wp.group_input_roots(
        [str(tmp_path / "a"), str(tmp_path / "a" / "b"), str(single)]
    )
    assert roots == [
        (str(tmp_path / "a"), [str(tmp_path / "a"), str(tmp_path / "a" / "b")]),
        (str(tmp_path / "c"), [str(single)]),
    ]


@pytest.mark.parametrize(
    "name, folder",
    [
        ("A.7z", "A"),
        ("X.7z.001", "X"),
        ("X.part1.rar", "X"),
        ("X.tar.gz.001", "X"),
        ("X.zipx", "X"),
        ("X.zx01", "X"),
        ("X.r00", "X"),
        ("photos.2024.zip", "photos.2024"),
        ("notes.txt", "notes.txt"),
    ],
)
def test_derive_folder_name(name, folder):
    assert wp.derive_folder_name(name) == folder


# ------------------------------
# Containers
# ------------------------------


def test_container_contents_reach_the_output_and_source_is_deleted(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "hello", "sub/b.txt": "b"}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["a.txt", "sub/b.txt"]
    assert deleted(result) == ["A.7z"]
    assert result.unresolved == []
    assert not os.path.exists(result.work_dir)


def test_readme_next_to_an_archive_is_left_in_place(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "hello"}))
    write(tmp_path / "readme.txt", "keep me")
    result, remover = run_pool(tmp_path)
    assert (tmp_path / "readme.txt").exists()
    assert output_files(tmp_path) == ["a.txt"]
    assert deleted(result) == ["A.7z"]
    assert [i.state for i in result.items if i.path.endswith("readme.txt")] == [
        wp.State.KEPT
    ]


def test_nested_container_is_opened_in_the_next_round(tmp_path):
    events = []
    write(tmp_path / "A.7z", archive({"B.zip": archive({"c.txt": "c"}), "r.txt": "r"}))
    run_pool(tmp_path, emit=events.append)
    assert output_files(tmp_path) == ["B/c.txt", "r.txt"]
    opened = [e.item.path for e in events if isinstance(e, wp.ItemOpened)]
    rounds = [e.number for e in events if isinstance(e, wp.RoundStarted)]
    assert [os.path.basename(p) for p in opened] == ["A.7z", "B.zip"]
    assert rounds[:2] == [1, 2]


def test_nested_archive_kept_as_output_when_removal_fails(tmp_path):
    write(tmp_path / "A.7z", archive({"B.zip": archive({"c.txt": "c"})}))
    run_pool(tmp_path, remove=Remover(fail_on={"B.zip"}))
    assert output_files(tmp_path) == ["B.zip", "B/c.txt"]


def test_password_failed_nested_archive_is_preserved_and_source_kept(tmp_path):
    write(tmp_path / "A.7z", archive({"inner.rar": archive({"x": "x"}, password="zz")}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["inner.rar"]
    assert deleted(result) == []
    assert [(os.path.basename(i.path), i.reason) for i in result.unresolved] == [
        ("inner.rar", "password")
    ]


def test_container_password_prompt(tmp_path):
    engine = FakeEngine()
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return "secret"

    write(tmp_path / "A.7z", archive({"a.txt": "a"}, password="secret"))
    result, _ = run_pool(tmp_path, engine=engine, prompt=prompt)
    assert asked == ["A.7z"]
    assert engine.remembered == ["secret"]
    assert output_files(tmp_path) == ["a.txt"]
    opened = [i for i in result.items if i.path.endswith("A.7z")][0]
    assert opened.password_ref == "entered"


def test_skip_all_stops_further_prompts(tmp_path):
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return wp.SKIP_ALL

    write(tmp_path / "A.7z", archive({"a": "a"}, password="p1"))
    write(tmp_path / "B.7z", archive({"b": "b"}, password="p2"))
    run_pool(tmp_path, prompt=prompt)
    assert asked == ["A.7z"]


def test_empty_archive_keeps_its_source(tmp_path):
    write(tmp_path / "A.7z", archive({}))
    result, remover = run_pool(tmp_path)
    assert deleted(result) == []
    assert [i.reason for i in result.unresolved] == ["empty"]


def test_broken_source_archive_is_reported(tmp_path):
    write(tmp_path / "bad.7z", {"kind": "broken"})
    result, remover = run_pool(tmp_path)
    assert [i.reason for i in result.unresolved] == ["not a valid archive"]
    assert (tmp_path / "bad.7z").exists() and deleted(result) == []


def test_depth_limit(tmp_path):
    write(
        tmp_path / "A.7z",
        archive({"B.zip": archive({"C.zip": archive({"deep.txt": "d"})})}),
    )
    result, remover = run_pool(tmp_path, max_depth=1)
    assert output_files(tmp_path) == ["B/C.zip"]
    assert [i.reason for i in result.unresolved] == ["max depth"]
    assert deleted(result) == []


def test_failed_move_keeps_work_dir_and_source(tmp_path):
    write(tmp_path / "A.7z", archive({"movie.mp4": "m", "ok.txt": "o"}))

    def mover(src, dst):
        if src.endswith("movie.mp4"):
            raise OSError("path too long")
        os.replace(src, dst)

    result, remover = run_pool(tmp_path, mover=mover)
    assert result.work_dir_kept and os.path.isdir(result.work_dir)
    assert deleted(result) == []
    assert [i.reason for i in result.unresolved] == ["move failed"]


# ------------------------------
# Multipart sets
# ------------------------------


def test_reproduction_cross_container_cloaked_volumes(tmp_path):
    calls = []
    events = []
    engine = FakeEngine(passwords=["pw1"])
    write(tmp_path / "A.7z", archive({"X.7z.002": volume("S1", 2, 2)}, "pw1"))
    write(
        tmp_path / "B.rar",
        archive({"X.7z.001删掉": volume("S1", 1, 2, files={"movie.mp4": "m"})}, "pw1"),
    )
    result, remover = run_pool(
        tmp_path, engine=engine, uncloak=uncloak_suffix(calls), emit=events.append
    )
    assert output_files(tmp_path) == ["X/movie.mp4"]
    assert deleted(result) == ["A.7z", "B.rar"]
    assert result.unresolved == []
    assert ("X.7z.001删掉", False) in calls
    assembled = [e for e in events if isinstance(e, wp.SetAssembled)]
    assert len(assembled) == 1
    volumes = assembled[0].volumes
    assert [v.original_name for v in volumes] == ["X.7z.001删掉", None]
    sources = [os.path.basename(result.item(v.parents[0]).path) for v in volumes]
    assert sources == ["B.rar", "A.7z"]


def test_missing_volume_hidden_in_another_set(tmp_path):
    write(tmp_path / "X.7z.001", volume("S1", 1, 2, files={"a.txt": "a"}))
    write(
        tmp_path / "Y.part1.rar",
        volume("Y", 1, 2, files={"X.7z.002": volume("S1", 2, 2)}),
    )
    write(tmp_path / "Y.part2.rar", volume("Y", 2, 2))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["a.txt"]
    assert deleted(result) == ["X.7z.001", "Y.part1.rar", "Y.part2.rar"]
    assert result.unresolved == []


def test_two_sets_share_a_name(tmp_path):
    write(tmp_path / "A.7z", archive({"X.7z.001": volume("S1", 1, 2, {"a": "a"})}))
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S2", 2, 2)}))
    write(tmp_path / "C.7z", archive({"X.7z.001": volume("S2", 1, 2, {"c": "c"})}))
    write(tmp_path / "D.7z", archive({"X.7z.002": volume("S1", 2, 2)}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X/a", "X/c"]
    assert deleted(result) == ["A.7z", "B.7z", "C.7z", "D.7z"]


def test_search_stops_at_the_input_root(tmp_path):
    root = tmp_path / "in"
    write(root / "X.7z.001", volume("S1", 1, 2, {"a": "a"}))
    write(tmp_path / "X.7z.002", volume("S1", 2, 2))
    result, remover = run_pool(root)
    assert [os.path.basename(i.path) for i in result.unresolved] == ["X.7z.001"]
    assert (root / "X.7z.001").exists() and (tmp_path / "X.7z.002").exists()
    assert deleted(result) == []


def test_unscanned_file_on_disk_is_not_used(tmp_path):
    write(tmp_path / "X.7z.001", volume("S1", 1, 2, {"a": "a"}))
    write(tmp_path / "old" / "X.7z.002", volume("S1", 2, 2))
    result, _ = run_pool(tmp_path, sources=[str(tmp_path / "X.7z.001")])
    assert [os.path.basename(i.path) for i in result.unresolved] == ["X.7z.001"]
    assert (tmp_path / "old" / "X.7z.002").exists()


def test_identical_duplicate_volume_does_not_pin_its_source(tmp_path):
    second = volume("S1", 2, 2)
    write(
        tmp_path / "A.7z",
        archive({"X.7z.001": volume("S1", 1, 2, {"f": "f"}), "X.7z.002": second}),
    )
    write(tmp_path / "B.7z", archive({"X.7z.002": second}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X/f"]
    assert deleted(result) == ["A.7z", "B.7z"]
    assert result.unresolved == []


def test_non_chosen_same_name_volume_next_to_primary(tmp_path):
    """`X.7z.002` beside the primary is not the set's volume 2: the real one
    is inside `C.7z`. The set extracts without it, so it is no failure: it
    is kept where it is, and the run says so."""
    events = []
    write(tmp_path / "X.7z.001", volume("S1", 1, 2, {"f": "f"}))
    write(tmp_path / "X.7z.002", volume("S2", 2, 2))
    write(tmp_path / "C.7z", archive({"X.7z.002": volume("S1", 2, 2)}))
    result, remover = run_pool(tmp_path, emit=events.append)
    assert output_files(tmp_path) == ["f"]
    assert deleted(result) == ["C.7z", "X.7z.001"]
    assert (tmp_path / "X.7z.002").exists()
    assert result.unresolved == []
    unused = next(i for i in result.items if i.path == str(tmp_path / "X.7z.002"))
    assert (unused.state, unused.reason) == (wp.State.KEPT, "unused volume")
    assert str(tmp_path / "X.7z.002") not in result.kept_sources
    notices = [e for e in events if isinstance(e, wp.Notice)]
    assert [(n.level, n.key, n.params) for n in notices] == [
        ("info", "notice.unused_volume", {"name": "X.7z.002"})
    ]


def test_unused_volume_from_a_container_is_preserved_in_the_output(tmp_path):
    """The same, with the volume that is not needed inside a container: its
    container is removed, so the volume goes to the output."""
    write(
        tmp_path / "A.7z",
        archive(
            {
                "X.7z.001": volume("S1", 1, 2, {"f": "f"}),
                "X.7z.002": volume("S2", 2, 2),
            }
        ),
    )
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S1", 2, 2)}))
    result, remover = run_pool(tmp_path)
    assert result.unresolved == []
    assert deleted(result) == ["A.7z", "B.7z"]
    assert sorted(os.path.basename(p) for p in output_files(tmp_path)) == [
        "X.7z.002",
        "f",
    ]
    assert not os.path.exists(result.work_dir)


def test_same_number_volume_in_another_folder_is_still_unmatched(tmp_path):
    """Only a volume beside the volumes of the extracted set is "not needed".
    One in another folder may belong to another archive of the same name
    whose first volume is missing, and that is a failure to report."""
    write(tmp_path / "a" / "X.7z.001", volume("S1", 1, 2, {"f": "f"}))
    write(tmp_path / "a" / "X.7z.002", volume("S1", 2, 2))
    write(tmp_path / "b" / "X.7z.002", volume("S2", 2, 2))
    result, remover = run_pool(tmp_path)
    assert deleted(result) == ["X.7z.001", "X.7z.002"]
    assert [(i.path, i.reason) for i in result.unresolved] == [
        (str(tmp_path / "b" / "X.7z.002"), "unmatched volume")
    ]
    assert (tmp_path / "b" / "X.7z.002").exists()


def test_volume_with_a_number_the_set_does_not_have_is_still_unmatched(tmp_path):
    write(tmp_path / "X.7z.001", volume("S1", 1, 2, {"f": "f"}))
    write(tmp_path / "X.7z.002", volume("S1", 2, 2))
    write(tmp_path / "X.7z.003", volume("OTHER", 3, 3))
    result, remover = run_pool(tmp_path)
    assert [(i.name, i.reason) for i in result.unresolved] == [
        ("X.7z.003", "unmatched volume")
    ]


def test_spanned_zip_that_failed_as_a_container_is_assembled(tmp_path):
    write(tmp_path / "X.zip", volume("Z", 1, 2, {"z.txt": "z"}, alone="unsupported"))
    write(tmp_path / "Z.7z", archive({"X.z01": volume("Z", 2, 2)}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["z.txt"]
    assert deleted(result) == ["X.zip", "Z.7z"]
    assert result.unresolved == []


def test_failed_set_volumes_are_preserved_together(tmp_path):
    write(tmp_path / "A.7z", archive({"X.7z.001": volume("S1", 1, 2, {"f": "f"})}))
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S2", 2, 2)}))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X.7z.001", "X.7z.002"]
    assert deleted(result) == []


def test_source_volumes_return_home_after_a_failed_attempt(tmp_path):
    relocations = wp.MemoryRelocationLog()
    write(tmp_path / "s1" / "X.7z.001", volume("S1", 1, 2, {"f": "f"}))
    write(tmp_path / "s2" / "X.7z.002", volume("S2", 2, 2))
    run_pool(tmp_path, relocations=relocations)
    assert (tmp_path / "s1" / "X.7z.001").exists()
    assert (tmp_path / "s2" / "X.7z.002").exists()
    assert relocations.entries == {}
    assert relocations.recorded  # the moves were logged while they lasted


def test_source_volumes_deleted_from_their_own_folders_after_success(tmp_path):
    write(tmp_path / "s1" / "X.7z.001", volume("S1", 1, 2, {"f": "f"}))
    write(tmp_path / "s2" / "X.7z.002", volume("S1", 2, 2))
    result, _ = run_pool(tmp_path)
    assert sorted(result.deleted_sources) == sorted(
        [str(tmp_path / "s1" / "X.7z.001"), str(tmp_path / "s2" / "X.7z.002")]
    )
    assert not (tmp_path / "s1").exists() and not (tmp_path / "s2").exists()
    assert output_files(tmp_path) == ["f"]


def test_set_password_prompted_once_at_quiescence(tmp_path):
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return "s"

    write(tmp_path / "A.7z", archive({"X.7z.001": volume("S1", 1, 2, {"f": "f"}, "s")}))
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S1", 2, 2, password="s")}))
    result, _ = run_pool(tmp_path, prompt=prompt)
    assert asked == ["X.7z.001"]
    assert output_files(tmp_path) == ["X/f"]
    assert result.unresolved == []


def test_set_password_ref_comes_from_extraction_when_probe_cannot_tell(tmp_path):
    class ReadableHeadersEngine(FakeEngine):
        def probe(self, archive_path, password=None):
            outcome = super().probe(archive_path, password)
            if outcome.ok and password is None:
                return wp.Outcome("ok", None, None, volumes=outcome.volumes)
            return outcome

    write(tmp_path / "X.7z.001", volume("S", 1, 2, {"f": "f"}, password="p2"))
    write(tmp_path / "X.7z.002", volume("S", 2, 2, password="p2"))
    result, _ = run_pool(tmp_path, engine=ReadableHeadersEngine(["p1", "p2"]))
    primary = next(i for i in result.items if i.name == "X.7z.001")
    assert primary.state is wp.State.CONSUMED
    assert primary.password_ref == 2


def test_learned_password_retries_deferred_sets_without_asking_again(tmp_path):
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return "s"

    for name in ("A", "B"):
        write(tmp_path / f"{name}.7z.001", volume(name, 1, 2, {name: name}, "s"))
        write(tmp_path / f"{name}.7z.002", volume(name, 2, 2, password="s"))
    result, _ = run_pool(tmp_path, prompt=prompt)
    assert asked == ["A.7z.001"]
    assert output_files(tmp_path) == ["A", "B"]
    assert result.unresolved == []


def test_extraction_password_failure_qualifies_the_set_for_a_prompt(tmp_path):
    class ReadableHeadersEngine(FakeEngine):
        """Headers list without a password; only the payload is encrypted."""

        def probe(self, archive_path, password=None):
            if password is not None:
                return super().probe(archive_path, password)
            data = self._load(archive_path)
            secret = data.get("password") if isinstance(data, dict) else None
            outcome = super().probe(archive_path, secret or "")
            if outcome.ok:
                return wp.Outcome("ok", None, None, volumes=outcome.volumes)
            return outcome

    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return "p"

    write(tmp_path / "X.7z.001", volume("S", 1, 2, {"f": "f"}, password="p"))
    write(tmp_path / "X.7z.002", volume("S", 2, 2, password="p"))
    result, _ = run_pool(tmp_path, engine=ReadableHeadersEngine(), prompt=prompt)
    assert asked == ["X.7z.001"]
    assert output_files(tmp_path) == ["f"]


def test_attempt_cap(tmp_path):
    write(tmp_path / "A.7z", archive({"X.7z.001": volume("S1", 1, 2, {"f": "f"})}))
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S9", 2, 2)}))
    write(tmp_path / "C.7z", archive({"X.7z.002": volume("S8", 2, 2)}))
    result, _ = run_pool(tmp_path, max_attempts=2)
    reasons = {os.path.basename(i.path): i.reason for i in result.unresolved}
    assert reasons["X.7z.001"] == "too many combinations"


def test_results_do_not_depend_on_source_order(tmp_path):
    for case in ("one", "two"):
        root = tmp_path / case
        write(root / "A.7z", archive({"X.7z.002": volume("S1", 2, 2)}))
        write(root / "B.rar", archive({"X.7z.001": volume("S1", 1, 2, {"m": "m"})}))
    sources_one = [str(tmp_path / "one" / n) for n in ("A.7z", "B.rar")]
    sources_two = [str(tmp_path / "two" / n) for n in ("B.rar", "A.7z")]
    result_one, _ = run_pool(tmp_path / "one", sources=sources_one)
    result_two, _ = run_pool(tmp_path / "two", sources=sources_two)
    assert output_files(tmp_path / "one") == output_files(tmp_path / "two")
    assert deleted(result_one) == deleted(result_two)


# ------------------------------
# Parity with the old flow (openspec/.../parity.md)
# ------------------------------


def test_parity_p3_spanned_zip_inside_one_container(tmp_path):
    write(
        tmp_path / "A.7z",
        archive(
            {
                "X.zip": volume("Z", 1, 2, {"z.txt": "z"}),
                "X.z01": volume("Z", 2, 2),
            }
        ),
    )
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X/z.txt"]
    assert deleted(result) == ["A.7z"]


@pytest.mark.parametrize(
    "primary, continuation",
    [
        ("X.rar", "X.r00"),
        ("X.zip", "X.z01"),
        ("X.zipx", "X.zx01"),
        ("X.arj", "X.a01"),
        ("X.ace", "X.c00"),
        ("X.part1.rar", "X.part2.rar"),
        ("X.tar.gz.001", "X.tar.gz.002"),
        ("X.zip.001", "X.zip.002"),
    ],
)
def test_parity_p8_continuation_in_another_container(tmp_path, primary, continuation):
    write(tmp_path / "A.7z", archive({primary: volume("S", 1, 2, {"f": "f"})}))
    write(tmp_path / "B.7z", archive({continuation: volume("S", 2, 2)}))
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X/f"]
    assert deleted(result) == ["A.7z", "B.7z"]
    assert result.unresolved == []


def test_parity_p13_meaningless_leading_folders_are_flattened(tmp_path):
    write(tmp_path / "A.7z", archive({"1/5555+/222.jpg": "x", "photos/1/a.jpg": "a"}))
    run_pool(tmp_path)
    assert output_files(tmp_path) == ["222.jpg", "photos/1/a.jpg"]


def _scanned(root, *names):
    """Source paths for `names`, leaving out an existing output folder."""
    return [str(root / name) for name in names]


def test_identical_file_already_in_the_output_is_skipped(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "hello")
    write(tmp_path / "A.7z", archive({"a.txt": "hello"}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt"]
    (item,) = [i for i in result.items if i.name == "a.txt"]
    assert item.output_path == str(tmp_path / "unzipped" / "a.txt")
    assert item.duplicate_in_output
    assert result.duplicates_skipped == [item]
    assert result.output_files == [str(tmp_path / "unzipped" / "a.txt")]
    assert deleted(result) == ["A.7z"]
    assert not os.path.exists(result.work_dir)


def test_identical_files_from_two_archives_are_written_once(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "same"}))
    write(tmp_path / "B.7z", archive({"a.txt": "same"}))
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["a.txt"]
    assert len(result.duplicates_skipped) == 1
    assert len(result.output_files) == 1
    assert deleted(result) == ["A.7z", "B.7z"]


def test_an_empty_file_in_the_output_is_never_an_identical_copy(tmp_path):
    """An empty file may be another run's placeholder of the name (where hard
    links are not possible), so it never stands for an empty extracted file,
    whose archive could then go. A run tried again may add a numbered empty
    copy instead: the accepted trade-off."""
    write(tmp_path / "unzipped" / "a.txt", "")
    write(tmp_path / "A.7z", archive({"a.txt": ""}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_1.txt"]
    assert result.duplicates_skipped == []


def test_publishing_without_hard_links_reserves_the_name_with_no_marker(
    monkeypatch, tmp_path
):
    source = tmp_path / "staged.txt"
    source.write_text("content", encoding="utf-8")
    destination = tmp_path / "out" / "a.txt"
    destination.parent.mkdir()
    seen: list[list[str]] = []
    real_replace = os.replace

    def no_links(*args, **kwargs):
        raise OSError(1, "hard links are not supported here")

    def replace(src, dst):
        seen.append(sorted(os.listdir(destination.parent)))
        real_replace(src, dst)

    monkeypatch.setattr(output_move.sys, "platform", "linux")
    monkeypatch.setattr(output_move.os, "link", no_links)
    monkeypatch.setattr(output_move.os, "replace", replace)

    output_move._publish(str(source), str(destination))

    assert seen == [["a.txt"]]  # only the placeholder holds the name
    assert destination.read_text(encoding="utf-8") == "content"
    assert sorted(os.listdir(destination.parent)) == ["a.txt"]


def test_different_file_with_the_same_name_is_still_renamed(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "old")
    write(tmp_path / "A.7z", archive({"a.txt": "new"}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_1.txt"]
    assert (tmp_path / "unzipped" / "a_1.txt").read_text() == "new"
    assert result.duplicates_skipped == []


def test_same_size_but_different_content_is_renamed(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "abc")
    write(tmp_path / "A.7z", archive({"a.txt": "xyz"}))
    run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_1.txt"]


def test_identical_copy_under_a_renamed_name_is_found(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "first")
    write(tmp_path / "unzipped" / "a_1.txt", "second")
    write(tmp_path / "A.7z", archive({"a.txt": "second"}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_1.txt"]
    (item,) = result.duplicates_skipped
    assert item.output_path == str(tmp_path / "unzipped" / "a_1.txt")


def test_identical_copy_after_a_gap_in_the_numbers_is_found(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "first")
    write(tmp_path / "unzipped" / "a_2.txt", "second")  # a_1.txt was deleted
    write(tmp_path / "A.7z", archive({"a.txt": "second"}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_2.txt"]
    (item,) = result.duplicates_skipped
    assert item.output_path == str(tmp_path / "unzipped" / "a_2.txt")


def test_new_file_takes_the_first_free_number_after_comparing_all(tmp_path):
    write(tmp_path / "unzipped" / "a.txt", "first")
    write(tmp_path / "unzipped" / "a_2.txt", "second")
    write(tmp_path / "A.7z", archive({"a.txt": "third"}))
    run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["a.txt", "a_1.txt", "a_2.txt"]
    assert (tmp_path / "unzipped" / "a_1.txt").read_text() == "third"


def test_output_folder_is_listed_once_however_many_files_collide(tmp_path, monkeypatch):
    files = {f"f{i}.txt": f"new {i}" for i in range(20)}
    for name in files:
        write(tmp_path / "unzipped" / name, "old")
    write(tmp_path / "A.7z", archive(files))
    out = os.path.normcase(str(tmp_path / "unzipped"))
    listed = []
    real_listdir = os.listdir

    def listdir(path="."):
        if os.path.normcase(os.fspath(path)) == out:
            listed.append(path)
        return real_listdir(path)

    monkeypatch.setattr(wp.os, "listdir", listdir)
    run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert len(output_files(tmp_path)) == 40  # every new file got f<i>_1.txt
    assert len(listed) <= 1


def test_no_collision_never_lists_the_output_folder(tmp_path, monkeypatch):
    write(tmp_path / "A.7z", archive({f"f{i}.txt": str(i) for i in range(20)}))
    listed = []
    real_listdir = os.listdir
    monkeypatch.setattr(
        wp.os, "listdir", lambda path=".": listed.append(path) or real_listdir(path)
    )
    run_pool(tmp_path)
    out = os.path.normcase(str(tmp_path / "unzipped"))
    assert [p for p in listed if os.path.normcase(os.fspath(p)) == out] == []


def test_folder_with_the_same_name_is_not_a_duplicate(tmp_path):
    (tmp_path / "unzipped" / "a.txt").mkdir(parents=True)
    write(tmp_path / "A.7z", archive({"a.txt": "a"}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert (tmp_path / "unzipped" / "a_1.txt").read_text() == "a"
    assert result.duplicates_skipped == []


def test_identical_preserved_archive_is_skipped_and_stays_unresolved(tmp_path):
    inner = archive({"x": "x"}, password="zz")
    write(tmp_path / "unzipped" / "inner.rar", inner)
    write(tmp_path / "A.7z", archive({"inner.rar": inner}))
    result, _ = run_pool(tmp_path, sources=_scanned(tmp_path, "A.7z"))
    assert output_files(tmp_path) == ["inner.rar"]
    (item,) = result.unresolved
    assert item.reason == "password" and item.duplicate_in_output
    assert item.output_path == str(tmp_path / "unzipped" / "inner.rar")
    assert deleted(result) == []


def test_standalone_zip_with_unrelated_continuation(tmp_path):
    write(tmp_path / "X.zip", archive({"inside.txt": "i"}))
    write(tmp_path / "X.z01", volume("Q", 2, 2))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["inside.txt"]
    assert deleted(result) == ["X.zip"]
    assert (tmp_path / "X.z01").exists()
    assert [os.path.basename(i.path) for i in result.unresolved] == ["X.z01"]


def test_extra_unrelated_volume_is_dropped_from_the_combination(tmp_path):
    write(tmp_path / "X.part1.rar", volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / "X.part2.rar", volume("S", 2, 2))
    write(tmp_path / "X.part3.rar", volume("OTHER", 3, 3))
    result, remover = run_pool(tmp_path)
    assert output_files(tmp_path) == ["f"]
    assert deleted(result) == ["X.part1.rar", "X.part2.rar"]
    assert [os.path.basename(i.path) for i in result.unresolved] == ["X.part3.rar"]


@pytest.mark.parametrize("name", ["X.part1.rar", "X.zip.001"])
def test_complete_source_set_in_one_folder_is_assembled_in_place(tmp_path, name):
    parsed = ma.parse_volume_name(name)
    second = name.replace(".part1.", ".part2.").replace(".001", ".002")
    write(tmp_path / name, volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / second, volume("S", 2, 2))
    relocations = wp.MemoryRelocationLog()
    result, remover = run_pool(tmp_path, relocations=relocations)
    assert parsed is not None
    assert relocations.recorded == []
    assert deleted(result) == sorted([name, second])
    assert result.unresolved == []


def test_leftover_work_dirs_are_listed(tmp_path):
    (tmp_path / "temp.deepunzip-old1").mkdir()
    (tmp_path / "temp.deepunzip-note.txt").write_text("not a dir")
    (tmp_path / "other").mkdir()
    assert wp.leftover_work_dirs(str(tmp_path)) == [
        str(tmp_path / "temp.deepunzip-old1")
    ]


@pytest.fixture
def other_process():
    """A real process that is running, for the owner checks."""
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    yield process
    process.kill()
    process.wait()


def test_work_dir_owned_by_a_running_process_is_in_use(tmp_path, other_process):
    wp.mark_work_dir(str(tmp_path), pid=other_process.pid)
    assert wp.work_dir_in_use(str(tmp_path))
    other_process.kill()
    other_process.wait()
    assert not wp.work_dir_in_use(str(tmp_path))


def test_work_dir_without_a_readable_owner_is_not_in_use(tmp_path):
    assert not wp.work_dir_in_use(str(tmp_path))  # older version or early crash
    (tmp_path / wp.OWNER_FILE).write_text("{not json")
    assert not wp.work_dir_in_use(str(tmp_path))


def test_work_dir_owned_by_another_computer_counts_as_in_use(tmp_path):
    owner = {"pid": 1, "host": "some-other-computer"}
    (tmp_path / wp.OWNER_FILE).write_text(json.dumps(owner))
    assert wp.work_dir_in_use(str(tmp_path))


def test_work_dir_with_this_process_as_owner_is_a_leftover(tmp_path):
    # The running pool never lists its own directory as a leftover, so this
    # PID belonged to an earlier, dead process.
    wp.mark_work_dir(str(tmp_path))
    assert not wp.work_dir_in_use(str(tmp_path))


def test_running_pool_marks_its_work_dir(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "a"}))
    owners = []

    def mover(src, dst):
        # Output moves run while the work directory still exists.
        (work_dir,) = tmp_path.glob("temp.deepunzip-*")
        owners.append(json.loads((work_dir / wp.OWNER_FILE).read_text())["pid"])
        os.replace(src, dst)

    run_pool(tmp_path, mover=mover)
    assert owners == [os.getpid()]


@pytest.mark.parametrize("name", ["X.rar", "X.zip", "X.zipx", "X.arj", "X.ace"])
def test_parity_p14_standalone_ambiguous_primary_is_a_container(tmp_path, name):
    write(tmp_path / name, archive({"inside.txt": "i"}))
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["inside.txt"]
    assert deleted(result) == [name]
    item = next(i for i in result.items if i.name == name)
    assert item.kind is wp.Kind.CONTAINER


def test_pool_announces_each_item_and_counts_rounds(tmp_path):
    events = []
    write(tmp_path / "A.7z", archive({"B.zip": archive({"c.txt": "c"})}))
    run_pool(tmp_path, emit=events.append)
    started = [
        os.path.basename(e.item.path) for e in events if isinstance(e, wp.ItemStarted)
    ]
    assert started == ["A.7z", "B.zip"]
    rounds = [
        (e.number, e.done, e.pending) for e in events if isinstance(e, wp.RoundStarted)
    ]
    assert rounds[:2] == [(1, 0, 1), (2, 1, 1)]


def test_set_attempt_is_announced_before_assembly(tmp_path):
    events = []
    write(tmp_path / "X.7z.001", volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / "X.7z.002", volume("S", 2, 2))
    run_pool(tmp_path, emit=events.append)
    kinds = [type(e).__name__ for e in events if not isinstance(e, wp.RoundStarted)]
    assert kinds.index("ItemStarted") < kinds.index("SetAssembled")


# ------------------------------
# Review regressions
# ------------------------------


class LoneVolumeIsBrokenEngine(FakeEngine):
    """Like 7-Zip: a spanned .zip without its .z01 cannot even be listed."""

    def classify(self, path):
        data = self._load(path)
        if isinstance(data, dict) and data.get("alone") == "unsupported":
            siblings = [
                n
                for n in os.listdir(os.path.dirname(path))
                if n != os.path.basename(path)
                and ma.parse_volume_name(n) is not None
                and ma.parse_volume_name(n).key == ma.parse_volume_name(path).key
            ]
            if not siblings:
                return "broken"
        return super().classify(path)


def test_source_ambiguous_primary_classified_broken_is_promoted(tmp_path):
    write(tmp_path / "X.zip", volume("Z", 1, 2, {"z.txt": "z"}, alone="unsupported"))
    write(tmp_path / "Z.7z", archive({"X.z01": volume("Z", 2, 2)}))
    result, _ = run_pool(tmp_path, engine=LoneVolumeIsBrokenEngine())
    assert output_files(tmp_path) == ["z.txt"]
    assert deleted(result) == ["X.zip", "Z.7z"]
    assert result.unresolved == []


def test_derived_ambiguous_primary_classified_regular_is_promoted(tmp_path):
    write(
        tmp_path / "A.7z",
        archive({"X.zip": volume("Z", 1, 2, {"z.txt": "z"}, alone="unsupported")}),
    )
    write(tmp_path / "B.7z", archive({"X.z01": volume("Z", 2, 2)}))
    result, _ = run_pool(tmp_path, engine=LoneVolumeIsBrokenEngine())
    assert output_files(tmp_path) == ["X/z.txt"]
    assert deleted(result) == ["A.7z", "B.7z"]
    assert result.unresolved == []


def test_identical_duplicate_primary_does_not_pin_its_source(tmp_path):
    first, second = volume("S1", 1, 2, {"f": "f"}), volume("S1", 2, 2)
    write(tmp_path / "A.7z", archive({"X.7z.001": first, "X.7z.002": second}))
    write(tmp_path / "B.7z", archive({"X.7z.001": first, "X.7z.002": second}))
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["X/f"]
    assert deleted(result) == ["A.7z", "B.7z"]
    assert result.unresolved == []


def test_failed_volume_move_is_undone_and_the_run_finishes(tmp_path, monkeypatch):
    write(tmp_path / "s1" / "X.7z.001", volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / "s2" / "X.7z.002", volume("S", 2, 2))
    real_move = wp.shutil.move

    def move(src, dst):
        if ".assemble" in str(dst) and os.path.basename(src) == "X.7z.002":
            raise PermissionError("locked")
        return real_move(src, dst)

    monkeypatch.setattr(wp.shutil, "move", move)
    relocations = wp.MemoryRelocationLog()
    result, _ = run_pool(tmp_path, relocations=relocations)
    assert (tmp_path / "s1" / "X.7z.001").exists()
    assert (tmp_path / "s2" / "X.7z.002").exists()
    assert relocations.entries == {}
    assert deleted(result) == []
    assert "X.7z.001" in [i.name for i in result.unresolved]


def test_set_password_prompt_is_not_repeated_by_the_container_fallback(tmp_path):
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return None

    write(tmp_path / "X.rar", volume("S", 1, 2, {"f": "f"}, password="s"))
    write(tmp_path / "X.r00", volume("S", 2, 2, password="s"))
    result, _ = run_pool(tmp_path, prompt=prompt)
    assert asked == ["X.rar"]
    assert deleted(result) == []


class NoVolumeCountEngine(FakeEngine):
    """Like 7-Zip: listing a plain (non-spanned) archive reports no volume count."""

    def probe(self, archive_path, password=None):
        outcome = super().probe(archive_path, password)
        data = self._load(archive_path)
        if outcome.ok and isinstance(data, dict) and data["kind"] == "archive":
            return wp.Outcome("ok", outcome.password, outcome.password_ref)
        return outcome


def test_unrelated_continuation_is_kept_when_the_probe_reports_no_volumes(tmp_path):
    write(tmp_path / "X.zip", archive({"inside.txt": "i"}))
    write(tmp_path / "other" / "X.z01", volume("Z", 2, 2))
    result, _ = run_pool(tmp_path, engine=NoVolumeCountEngine())
    assert output_files(tmp_path) == ["inside.txt"]
    assert deleted(result) == ["X.zip"]
    assert (tmp_path / "other" / "X.z01").exists()


def test_combination_enumeration_is_bounded_without_probes(tmp_path, monkeypatch):
    write(tmp_path / "X.7z.001", volume("S", 1, 18, {"f": "f"}))
    for index in range(2, 18):
        for copy in ("a", "b"):
            write(tmp_path / copy / f"X.7z.{index:03d}", volume(copy, index, 18))
    examined = []

    def reject(combo):
        examined.append(len(combo))
        return "volume sizes do not add up to the 7z header size"

    monkeypatch.setattr(ma, "prefilter", reject)
    result, _ = run_pool(tmp_path)
    assert len(examined) <= ma.MAX_COMBINATIONS_PER_ATTEMPT
    reasons = {os.path.basename(i.path): i.reason for i in result.unresolved}
    assert reasons["X.7z.001"] == "too many combinations"


def test_source_of_a_duplicate_set_is_kept_when_its_payload_fails(tmp_path):
    first = volume("S", 1, 2, {"secret.7z": archive({"x": "x"}, "unknown")})
    second = volume("S", 2, 2)
    write(tmp_path / "A.7z", archive({"X.7z.001": first, "X.7z.002": second}))
    write(tmp_path / "B.7z", archive({"X.7z.001": first, "X.7z.002": second}))
    result, _ = run_pool(tmp_path)
    assert deleted(result) == []
    assert "secret.7z" in [i.name for i in result.unresolved]


def test_complete_prefix_is_tried_when_an_unrelated_later_volume_is_in_scope(
    tmp_path, monkeypatch
):
    from fake_archives import VOLUME_SIZE

    write(tmp_path / "s1" / "X.7z.001", volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / "s2" / "X.7z.002", volume("S", 2, 2))
    write(tmp_path / "s3" / "X.7z.003", volume("U", 3, 3))
    # The 7z start header records the joined size of the real two-volume set.
    monkeypatch.setattr(ma, "read_7z_total_size", lambda path: 2 * VOLUME_SIZE)
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["f"]
    assert (tmp_path / "s3" / "X.7z.003").exists()
    assert "X.7z.003" in [i.name for i in result.unresolved]


def test_complete_prefix_is_tried_past_a_gap_before_an_unrelated_volume(
    tmp_path, monkeypatch
):
    from fake_archives import VOLUME_SIZE

    write(tmp_path / "s1" / "X.7z.001", volume("S", 1, 2, {"f": "f"}))
    write(tmp_path / "s2" / "X.7z.002", volume("S", 2, 2))
    write(tmp_path / "s3" / "X.7z.007", volume("U", 7, 7))
    monkeypatch.setattr(ma, "read_7z_total_size", lambda path: 2 * VOLUME_SIZE)
    result, _ = run_pool(tmp_path)
    assert output_files(tmp_path) == ["f"]
    assert (tmp_path / "s3" / "X.7z.007").exists()


def test_volume_stranded_in_an_assembly_folder_is_preserved_inside_the_output(
    tmp_path, monkeypatch
):
    write(tmp_path / "A.7z", archive({"X.7z.001": volume("S", 1, 2, password="?")}))
    write(tmp_path / "B.7z", archive({"X.7z.002": volume("S", 2, 2, password="?")}))
    real_move = wp.shutil.move

    def move(src, dst, **kwargs):
        if ".assemble" in str(src) and os.path.basename(src) == "X.7z.001":
            raise PermissionError("locked")
        return real_move(src, dst, **kwargs)

    monkeypatch.setattr(wp.shutil, "move", move)
    result, _ = run_pool(tmp_path)
    output = os.path.join(str(tmp_path), "unzipped") + os.sep
    preserved = [os.path.normpath(i.output_path) for i in result.items if i.output_path]
    assert preserved and all(p.startswith(output) for p in preserved), preserved


# ------------------------------
# The password list grows during a run
# ------------------------------


class GrowingBook:
    """A fake engine's password list that a caller can add to mid-run."""

    def __init__(self, engine):
        self.engine = engine
        self.count = 0

    def add(self, password):
        self.engine.passwords.append(password)
        self.count += 1

    def growth(self):
        return self.count


def test_password_added_during_the_run_is_used_by_later_containers(tmp_path):
    engine = FakeEngine()
    book = GrowingBook(engine)
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    write(tmp_path / "b.7z", archive({"b.txt": "b"}, password="late"))

    def emit(event):
        # The caller adds the password after the first archive has opened.
        if isinstance(event, wp.ItemOpened) and event.item.name == "a.7z":
            book.add("late")

    result, _ = run_pool(
        tmp_path, engine=engine, emit=emit, password_growth=book.growth
    )

    assert result.unresolved == []
    assert output_files(tmp_path) == ["a.txt", "b.txt"]


def test_set_is_retried_before_its_prompt_when_the_list_grew(tmp_path):
    engine = FakeEngine()
    book = GrowingBook(engine)
    asked = []
    write(tmp_path / "X.7z.001", volume("S", 1, 2, {"f": "f"}, password="s"))
    write(tmp_path / "X.7z.002", volume("S", 2, 2, password="s"))

    def emit(event):
        # Round 1 tried the set and deferred it for its password; the caller
        # adds the password before the pool would ask for it.
        if isinstance(event, wp.RoundStarted) and event.number == 2:
            book.add("s")

    def prompt(path):
        asked.append(os.path.basename(path))
        return None

    result, _ = run_pool(
        tmp_path,
        engine=engine,
        emit=emit,
        prompt=prompt,
        password_growth=book.growth,
    )

    assert asked == []
    assert result.unresolved == []
    assert output_files(tmp_path) == ["f"]


def test_set_gets_one_more_attempt_when_a_password_arrives_during_its_prompt(
    tmp_path,
):
    engine = FakeEngine()
    book = GrowingBook(engine)
    asked = []
    write(tmp_path / "X.7z.001", volume("S", 1, 2, {"f": "f"}, password="s"))
    write(tmp_path / "X.7z.002", volume("S", 2, 2, password="s"))

    def prompt(path):
        asked.append(os.path.basename(path))
        book.add("s")  # added in an editor while the prompt is open
        return None  # ... and the prompt is then skipped

    result, _ = run_pool(
        tmp_path, engine=engine, prompt=prompt, password_growth=book.growth
    )

    assert asked == ["X.7z.001"]
    assert result.unresolved == []
    assert output_files(tmp_path) == ["f"]


def test_container_skipped_at_its_prompt_is_retried_when_the_list_grew(tmp_path):
    engine = FakeEngine()
    book = GrowingBook(engine)
    write(tmp_path / "locked.7z", archive({"in.txt": "x"}, password="late"))

    def prompt(path):
        book.add("late")
        return None

    result, _ = run_pool(
        tmp_path, engine=engine, prompt=prompt, password_growth=book.growth
    )

    assert result.unresolved == []
    assert output_files(tmp_path) == ["in.txt"]


def test_skipped_prompt_without_growth_stays_unresolved(tmp_path):
    engine = FakeEngine()
    book = GrowingBook(engine)
    write(tmp_path / "locked.7z", archive({"in.txt": "x"}, password="never"))

    result, _ = run_pool(
        tmp_path, engine=engine, prompt=lambda path: None, password_growth=book.growth
    )

    assert [item.reason for item in result.unresolved] == ["password"]


def test_typed_password_is_not_mistaken_for_an_outside_addition(tmp_path):
    """A typed password grows the list too. The pool must not see that growth
    as news and try the next locked archive a second time for nothing."""

    class CountingEngine(FakeEngine):
        def __init__(self):
            super().__init__()
            self.count = 0
            self.extractions = []

        def remember(self, password):
            super().remember(password)
            self.count += 1

        def extract(self, archive_path, dest, password=None):
            self.extractions.append((os.path.basename(archive_path), password))
            return super().extract(archive_path, dest, password)

    engine = CountingEngine()
    write(tmp_path / "a.7z", archive({"a.txt": "a"}, password="typed"))
    write(tmp_path / "b.7z", archive({"b.txt": "b"}, password="other"))
    answers = {"a.7z": "typed", "b.7z": None}

    result, _ = run_pool(
        tmp_path,
        engine=engine,
        prompt=lambda path: answers[os.path.basename(path)],
        password_growth=lambda: engine.count,
    )

    assert [item.name for item in result.unresolved] == ["b.7z"]
    # b.7z: one attempt with the book, then the prompt is skipped.
    assert [call for call in engine.extractions if call[0] == "b.7z"] == [
        ("b.7z", None)
    ]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_marking_a_work_dir_never_writes_through_a_link(tmp_path):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me\n", encoding="utf-8")
    try:
        os.symlink(outside, work_dir / (wp.OWNER_FILE + ".tmp"))
        os.symlink(outside, work_dir / wp.OWNER_FILE)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    wp.mark_work_dir(str(work_dir))

    assert outside.read_text(encoding="utf-8") == "keep me\n"
    assert not os.path.islink(work_dir / wp.OWNER_FILE)
    assert wp.work_dir_in_use(str(work_dir)) is False  # this process owns it


def test_an_owner_marker_that_cannot_be_read_counts_as_in_use(monkeypatch, tmp_path):
    """Another account may not read a private marker; the run may be live."""
    wp.mark_work_dir(str(tmp_path), pid=os.getpid() + 1)
    real_open = open

    def refuse(file, *args, **kwargs):
        if str(file).endswith(wp.OWNER_FILE):
            raise PermissionError("Permission denied")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("builtins.open", refuse)

    assert wp.work_dir_in_use(str(tmp_path)) is True


def test_a_work_dir_without_an_owner_marker_is_a_leftover(tmp_path):
    assert wp.work_dir_in_use(str(tmp_path)) is False
