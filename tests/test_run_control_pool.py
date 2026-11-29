"""Run control in the work pool: where a cancel or pause takes effect, and
the state a cancelled input root is left in.

Design: openspec/changes/archive/2026-11-29-add-run-control/design.md
(D2, D4, D5, D8). The fake
engine from fake_archives.py stands in for 7-Zip.
"""

import os
import shutil
import threading

import pytest

from deepunzip.modules import events as ev
from deepunzip.modules import work_pool as wp
from deepunzip.modules.run_control import ExtractionCancelled, RunControl

from fake_archives import (
    FakeEngine,
    Remover,
    archive,
    deleted,
    output_files,
    run_pool,
    volume,
    write,
)

WAIT = 30  # seconds; generous, only reached when a test fails


class ControlledEngine(FakeEngine):
    """A fake engine that requests a cancel or a pause during a chosen call.

    `at` is (phase, file name), with phase classify, probe or extract; the
    first `skip` such calls pass untouched. With `killed`, the call ends with
    ExtractionCancelled, as when 7-Zip is stopped, and every later call is
    refused like the real runner does. Otherwise the call finishes and the
    pool sees the request at its next check point.
    """

    def __init__(self, control, at=None, action="cancel", killed=True, skip=0):
        super().__init__()
        self.control = control
        self.at = at
        self.action = action
        self.killed = killed
        self.skip = skip
        self.calls = []
        self.typed = []

    def _enter(self, phase, path):
        name = os.path.basename(path)
        self.calls.append((phase, name))
        if (phase, name) == self.at and self.calls.count(self.at) > self.skip:
            self.at = None
            getattr(self.control, f"request_{self.action}")()
        if self.killed and self.control.cancelled:
            raise ExtractionCancelled()

    def classify(self, path):
        self._enter("classify", path)
        return super().classify(path)

    def probe(self, archive_path, password=None):
        self._enter("probe", archive_path)
        if password is not None:
            self.typed.append(password)
        return super().probe(archive_path, password)

    def extract(self, archive_path, dest, password=None):
        try:
            self._enter("extract", archive_path)
        except ExtractionCancelled:
            write(os.path.join(dest, "partial.bin"), "half")  # 7-Zip was stopped
            raise
        if password is not None:
            self.typed.append(password)
        return super().extract(archive_path, dest, password)


def reasons(result):
    return {item.name: item.reason for item in result.unresolved}


def cancelled(result):
    return sorted(i.name for i in result.unresolved if i.reason == "cancelled")


def assert_orderly(root, result):
    """What every cancelled root must look like, whenever the cancel came."""
    assert result.cancelled
    assert not os.path.exists(result.work_dir)
    assert not result.work_dir_kept
    for item in result.items:
        if item.state is wp.State.FINAL:
            assert item.output_path and os.path.isfile(item.output_path), item.name
    for item in result.unresolved:
        if item.is_source:
            assert os.path.isfile(item.path), item.name
            assert item.path in result.kept_sources
        elif item.reason == "cancelled":
            # Discarded with the work directory; its sources produce it again.
            assert item.output_path is None, item.name
            assert not os.path.exists(item.path), item.name
            sources = result.sources_of(item)
            assert sources, item.name
            for source in sources:
                assert os.path.isfile(source.path), source.name
                assert source.path in result.kept_sources
        else:
            assert item.output_path and os.path.isfile(item.output_path), item.name
    in_output = {
        os.path.join(folder, name)
        for folder, _dirs, names in os.walk(result.output_dir)
        for name in names
    }
    assert in_output == {i.output_path for i in result.items if i.output_path}


# ------------------------------
# Cancel: one archive done, one not
# ------------------------------


def _two_archives(root):
    write(root / "a.7z", archive({"a.txt": "a"}))
    write(root / "b.7z", archive({"b.txt": "b"}))


def test_cancel_before_the_second_container(tmp_path):
    _two_archives(tmp_path)
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "a.7z"), killed=False)

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    assert output_files(tmp_path) == ["a.txt"]
    assert deleted(result) == ["a.7z"]
    assert reasons(result) == {"b.7z": "cancelled"}
    assert (tmp_path / "b.7z").exists()
    assert ("extract", "b.7z") not in engine.calls
    assert_orderly(tmp_path, result)


def test_cancel_during_an_extraction(tmp_path):
    _two_archives(tmp_path)
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "b.7z"))

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    assert output_files(tmp_path) == ["a.txt"]  # nothing half-extracted
    assert deleted(result) == ["a.7z"]
    assert reasons(result) == {"b.7z": "cancelled"}
    assert (tmp_path / "b.7z").exists()
    assert_orderly(tmp_path, result)


def test_pool_without_a_control_is_never_cancelled(tmp_path):
    _two_archives(tmp_path)
    result, _ = run_pool(tmp_path)
    assert result.cancelled is False
    assert output_files(tmp_path) == ["a.txt", "b.txt"]


def test_cancel_ends_the_rounds_without_a_quiescence_prompt(tmp_path):
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    write(tmp_path / "X.7z.001", volume("S", 1, 2, password="pw"))
    write(tmp_path / "X.7z.002", volume("S", 2, 2, password="pw"))
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "a.7z"), killed=False)
    asked = []

    result, _ = run_pool(tmp_path, engine=engine, control=control, prompt=asked.append)

    assert asked == []
    assert ("probe", "X.7z.001") not in engine.calls
    assert cancelled(result) == ["X.7z.001", "X.7z.002"]
    assert_orderly(tmp_path, result)


# ------------------------------
# Cancel during intake: no file without an item
# ------------------------------


def test_cancel_during_the_initial_intake_of_sources(tmp_path):
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    write(tmp_path / "b.7z", {"kind": "broken"})
    write(tmp_path / "c.txt", "plain")
    write(tmp_path / "d.7z", archive({"d.txt": "d"}))
    control = RunControl()
    engine = ControlledEngine(control, at=("classify", "b.7z"))

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    assert sorted(i.name for i in result.items) == ["a.7z", "b.7z", "c.txt", "d.7z"]
    # Nothing is "not a valid archive" or quietly kept: it was never looked at.
    assert set(reasons(result).values()) == {"cancelled"}
    assert cancelled(result) == ["a.7z", "b.7z", "c.txt", "d.7z"]
    assert deleted(result) == []
    assert output_files(tmp_path) == []
    assert [call for call in engine.calls if call[0] == "extract"] == []
    assert_orderly(tmp_path, result)


def test_cancel_while_extracted_files_are_taken_in(tmp_path):
    files = {f"f{number:02}.txt": str(number) for number in range(20)}
    write(tmp_path / "pack.7z", archive(files))
    control = RunControl()
    engine = ControlledEngine(control, at=("classify", "f05.txt"))

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    derived = [item for item in result.items if not item.is_source]
    assert sorted(item.name for item in derived) == sorted(files)  # all tracked
    assert output_files(tmp_path) == [f"f{number:02}.txt" for number in range(5)]
    assert cancelled(result) == [f"f{number:02}.txt" for number in range(5, 20)]
    assert deleted(result) == []
    assert (tmp_path / "pack.7z").exists()
    assert_orderly(tmp_path, result)


def test_cancel_while_the_files_of_a_set_are_taken_in(tmp_path):
    files = {"a.txt": "a", "b.txt": "b", "c.txt": "c"}
    write(tmp_path / "m" / "X.7z.001", volume("S", 1, 2, files=files))
    write(tmp_path / "n" / "X.7z.002", volume("S", 2, 2))
    control = RunControl()
    engine = ControlledEngine(control, at=("classify", "b.txt"))
    relocations = wp.MemoryRelocationLog()

    result, _ = run_pool(
        tmp_path, engine=engine, control=control, relocations=relocations
    )

    derived = [item for item in result.items if not item.is_source]
    assert sorted(item.name for item in derived) == sorted(files)  # all tracked
    assert output_files(tmp_path) == ["a.txt"]
    assert cancelled(result) == ["b.txt", "c.txt"]
    # The set was extracted, so its volumes were used, but they are kept.
    assert deleted(result) == []
    assert (tmp_path / "m" / "X.7z.001").exists()
    assert (tmp_path / "n" / "X.7z.002").exists()
    assert len(result.kept_sources) == 2
    assert relocations.entries == {}
    assert_orderly(tmp_path, result)


def test_cancel_while_a_nested_archive_is_classified(tmp_path):
    inner = archive({"deep.txt": "d"})
    write(tmp_path / "outer.7z", archive({"inner.7z": inner, "r.txt": "r"}))
    control = RunControl()
    engine = ControlledEngine(control, at=("classify", "inner.7z"))

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    item = next(i for i in result.items if i.name == "inner.7z")
    assert (item.state, item.reason) == (wp.State.UNRESOLVED, "cancelled")
    assert output_files(tmp_path) == []  # never treated as a regular file
    assert [source.name for source in result.sources_of(item)] == ["outer.7z"]
    assert (tmp_path / "outer.7z").exists()
    assert_orderly(tmp_path, result)


# ------------------------------
# Cancel during multipart assembly
# ------------------------------


@pytest.mark.parametrize("phase, skip", [("probe", 1), ("extract", 0)])
def test_cancel_during_set_assembly_moves_the_volumes_home(tmp_path, phase, skip):
    write(tmp_path / "m" / "X.7z.001", volume("S", 1, 2, files={"movie.mp4": "m"}))
    write(tmp_path / "n" / "X.7z.002", volume("S", 2, 2))
    control = RunControl()
    # The first probe is of the primary alone, in place; the next one, and
    # the extraction, run on both volumes in an assembly folder.
    engine = ControlledEngine(control, at=(phase, "X.7z.001"), skip=skip)
    relocations = wp.MemoryRelocationLog()

    result, _ = run_pool(
        tmp_path, engine=engine, control=control, relocations=relocations
    )

    assert len(relocations.recorded) == 2  # both were moved for the attempt
    assert relocations.entries == {}
    assert (tmp_path / "m" / "X.7z.001").exists()
    assert (tmp_path / "n" / "X.7z.002").exists()
    assert reasons(result) == {"X.7z.001": "cancelled", "X.7z.002": "cancelled"}
    assert deleted(result) == []
    assert output_files(tmp_path) == []
    assert_orderly(tmp_path, result)


def test_no_volume_is_moved_for_another_combination_after_a_cancel(tmp_path):
    write(tmp_path / "m" / "X.7z.001", volume("S", 1, 2, files={"movie.mp4": "m"}))
    write(tmp_path / "n" / "X.7z.002", volume("S", 2, 2))
    control = RunControl()
    # The probe of the primary alone finishes; the next combination, which
    # would move both volumes, is not started.
    engine = ControlledEngine(control, at=("probe", "X.7z.001"), killed=False)
    relocations = wp.MemoryRelocationLog()

    result, _ = run_pool(
        tmp_path, engine=engine, control=control, relocations=relocations
    )

    assert engine.calls.count(("probe", "X.7z.001")) == 1
    assert relocations.recorded == []
    assert reasons(result) == {"X.7z.001": "cancelled", "X.7z.002": "cancelled"}
    assert_orderly(tmp_path, result)


def test_volumes_of_a_set_that_failed_before_the_cancel_stay_together(tmp_path):
    """The primary already has an outcome; its volumes are preserved with it."""
    write(
        tmp_path / "outer.7z",
        archive(
            {
                "X.7z.001": volume("S", 1, 2),
                "X.7z.002": volume("S", 2, 2),
                "Y.7z.001": volume("T", 1, 2),
                "Y.7z.002": volume("T", 2, 2),
            }
        ),
    )
    control = RunControl()

    def cancel_after_x_failed(event):
        if isinstance(event, ev.ItemUnresolved) and event.item.name == "X.7z.001":
            control.request_cancel()

    result, _ = run_pool(
        tmp_path,
        control=control,
        emit=cancel_after_x_failed,
        max_attempts=0,
    )

    assert reasons(result) == {
        "X.7z.001": "too many combinations",
        "X.7z.002": "unmatched volume",
        "Y.7z.001": "cancelled",
        "Y.7z.002": "cancelled",
    }
    assert output_files(tmp_path) == ["X.7z.001", "X.7z.002"]
    assert (tmp_path / "outer.7z").exists()
    assert_orderly(tmp_path, result)


# ------------------------------
# The end state, whatever the phase the cancel arrives in
# ------------------------------


def _tree(root):
    """Nested archives, a password failure and a set whose volumes must move."""
    inner = archive({"deep.7z": archive({"d.txt": "d"}), "i.txt": "i"})
    locked = archive({"x.txt": "x"}, password="zz")
    write(
        root / "a-outer.7z",
        archive({"inner.7z": inner, "locked.7z": locked, "r.txt": "r"}),
    )
    write(root / "m" / "X.7z.001", volume("S", 1, 2, files={"movie.mp4": "m"}))
    write(root / "n" / "X.7z.002", volume("S", 2, 2))
    write(root / "z-late.7z", archive({"z.txt": "z"}))


# phase → (engine hook, 7-Zip killed, reason of locked.7z or None if it never
# came out, files in the output)
PHASES = {
    "initial intake": (("classify", "z-late.7z"), True, None, []),
    "nested classification": (("classify", "inner.7z"), True, "cancelled", []),
    "child intake": (
        ("classify", "i.txt"),
        True,
        "cancelled",
        ["r.txt", "z.txt"],
    ),
    "container extraction": (
        ("extract", "deep.7z"),
        True,
        "password",
        ["inner/i.txt", "locked.7z", "r.txt", "z.txt"],
    ),
    "after a container": (
        ("extract", "deep.7z"),
        False,
        "password",
        ["inner/deep/d.txt", "inner/i.txt", "locked.7z", "r.txt", "z.txt"],
    ),
    "assembly probe": (
        ("probe", "X.7z.001"),
        True,
        "password",
        ["inner/deep/d.txt", "inner/i.txt", "locked.7z", "r.txt", "z.txt"],
    ),
    "assembly extraction": (
        ("extract", "X.7z.001"),
        True,
        "password",
        ["inner/deep/d.txt", "inner/i.txt", "locked.7z", "r.txt", "z.txt"],
    ),
}


@pytest.mark.parametrize("phase", PHASES)
def test_cancelled_root_keeps_what_is_finished_and_loses_nothing(tmp_path, phase):
    at, killed, locked_reason, expected_output = PHASES[phase]
    _tree(tmp_path)
    control = RunControl()
    engine = ControlledEngine(control, at=at, killed=killed)

    result, _ = run_pool(tmp_path, engine=engine, control=control)

    assert_orderly(tmp_path, result)
    assert output_files(tmp_path) == expected_output
    assert reasons(result).get("locked.7z") == locked_reason
    # A source with an unfinished descendant is kept; moved volumes are home.
    assert (tmp_path / "a-outer.7z").exists()
    assert (tmp_path / "m" / "X.7z.001").exists()
    assert (tmp_path / "n" / "X.7z.002").exists()
    assert "partial.bin" not in "".join(output_files(tmp_path))


def test_cancel_during_a_prompt_in_the_same_tree(tmp_path):
    _tree(tmp_path)
    control = RunControl()
    # Not `killed`: the engine would accept the answer, the pool must not try.
    engine = ControlledEngine(control, killed=False)
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        control.request_cancel()
        return "zz"  # the right password, typed while the cancel was on its way

    result, _ = run_pool(tmp_path, engine=engine, control=control, prompt=prompt)

    assert asked == ["locked.7z"]
    assert engine.typed == []
    assert engine.remembered == []
    assert reasons(result)["locked.7z"] == "cancelled"
    assert output_files(tmp_path) == ["inner/i.txt", "r.txt", "z.txt"]
    assert_orderly(tmp_path, result)


def test_second_run_after_a_cancel_leaves_no_copy_of_the_inner_archive(tmp_path):
    inner = archive({"f.txt": "f"})
    write(tmp_path / "outer.7z", archive({"inner.7z": inner, "r.txt": "r"}))
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "outer.7z"), killed=False)

    first, _ = run_pool(tmp_path, engine=engine, control=control)

    assert reasons(first) == {"inner.7z": "cancelled"}
    item = first.unresolved[0]
    assert [source.name for source in first.sources_of(item)] == ["outer.7z"]
    assert output_files(tmp_path) == ["r.txt"]
    assert (tmp_path / "outer.7z").exists()
    assert_orderly(tmp_path, first)

    second, _ = run_pool(tmp_path, sources=[str(tmp_path / "outer.7z")])

    assert second.cancelled is False
    assert second.unresolved == []
    assert output_files(tmp_path) == ["inner/f.txt", "r.txt"]
    assert len(second.duplicates_skipped) == 1
    assert deleted(second) == ["outer.7z"]


# ------------------------------
# Prompts
# ------------------------------


def test_answer_of_a_container_prompt_open_during_a_cancel_is_not_tried(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "a"}, password="p1"))
    write(tmp_path / "B.7z", archive({"b.txt": "b"}, password="p2"))
    control = RunControl()
    engine = ControlledEngine(control, killed=False)
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        control.request_cancel()
        return "p1"

    result, _ = run_pool(tmp_path, engine=engine, control=control, prompt=prompt)

    assert asked == ["A.7z"]  # and no further prompt
    assert engine.typed == []
    assert engine.remembered == []
    assert reasons(result) == {"A.7z": "cancelled", "B.7z": "cancelled"}
    assert output_files(tmp_path) == []
    assert_orderly(tmp_path, result)


def test_answer_of_a_set_prompt_open_during_a_cancel_is_not_tried(tmp_path):
    for name, set_id in (("X", "S"), ("Y", "T")):
        files = {f"{name}.txt": name}
        write(tmp_path / f"{name}.7z.001", volume(set_id, 1, 2, files, password="pw"))
        write(tmp_path / f"{name}.7z.002", volume(set_id, 2, 2, password="pw"))
    control = RunControl()
    engine = ControlledEngine(control, killed=False)
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        control.request_cancel()
        return "pw"

    result, _ = run_pool(tmp_path, engine=engine, control=control, prompt=prompt)

    assert asked == ["X.7z.001"]
    assert engine.typed == []
    assert cancelled(result) == ["X.7z.001", "X.7z.002", "Y.7z.001", "Y.7z.002"]
    assert deleted(result) == []
    assert_orderly(tmp_path, result)


def test_cancel_requested_before_a_prompt_shows_no_prompt(tmp_path):
    write(tmp_path / "A.7z", archive({"a.txt": "a"}, password="p1"))
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "A.7z"), killed=False)
    asked = []

    result, _ = run_pool(tmp_path, engine=engine, control=control, prompt=asked.append)

    assert asked == []
    assert reasons(result) == {"A.7z": "cancelled"}
    assert_orderly(tmp_path, result)


# ------------------------------
# Pause and resume
# ------------------------------


def _pool(root, engine, **kwargs):
    sources = [str(root / name) for name in sorted(os.listdir(root))]
    kwargs.setdefault("remove", Remover())
    return wp.WorkPool(str(root), sources, engine, run_id="test", **kwargs)


def test_pause_takes_effect_when_the_archive_and_its_intake_are_done(tmp_path):
    _two_archives(tmp_path)
    reference = tmp_path.parent / (tmp_path.name + "-reference")
    _two_archives(reference)
    expected, _ = run_pool(reference)

    control = RunControl()
    engine = ControlledEngine(
        control, at=("extract", "a.7z"), action="pause", killed=False
    )
    seen = []

    def emit(event):
        if isinstance(event, ev.RunPaused):
            # a.7z finished, its file is tracked, and b.7z has not started.
            seen.append(
                (
                    sorted((item.name, item.state) for item in pool.items),
                    [call for call in engine.calls if call[0] == "extract"],
                )
            )
            control.resume()
        if isinstance(event, (ev.RunPaused, ev.RunResumed, ev.RunCancelled)):
            seen.append(event)

    pool = _pool(tmp_path, engine, control=control, emit=emit)
    result = pool.run()

    assert seen == [
        (
            [
                ("a.7z", wp.State.CONSUMED),
                ("a.txt", wp.State.FINAL),
                ("b.7z", wp.State.PENDING),
            ],
            [("extract", "a.7z")],
        ),
        ev.RunPaused(str(tmp_path)),
        ev.RunResumed(str(tmp_path)),
    ]
    assert result.cancelled is False
    assert output_files(tmp_path) == output_files(reference) == ["a.txt", "b.txt"]
    assert deleted(result) == deleted(expected)
    assert reasons(result) == reasons(expected) == {}


def test_pause_during_the_last_archive_does_not_hold_up_finalization(tmp_path):
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    control = RunControl()
    engine = ControlledEngine(
        control, at=("extract", "a.7z"), action="pause", killed=False
    )
    paused = []

    result, _ = run_pool(
        tmp_path,
        engine=engine,
        control=control,
        emit=lambda event: isinstance(event, ev.RunPaused) and paused.append(event),
    )

    assert paused == []  # the end of the root is the caller's pause point
    assert control.pause_requested
    assert output_files(tmp_path) == ["a.txt"]
    assert deleted(result) == ["a.7z"]


def _pause_then_resume(control, engine, seen):
    """An emit callback: note what the engine had done when the pause took
    effect, then resume."""

    def emit(event):
        if isinstance(event, ev.RunPaused):
            seen.append(list(engine.calls))
            control.resume()

    return emit


def test_pause_holds_a_set_attempt_until_resumed(tmp_path):
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    write(tmp_path / "X.7z.001", volume("S", 1, 2, files={"movie.mp4": "m"}))
    write(tmp_path / "X.7z.002", volume("S", 2, 2))
    control = RunControl()
    engine = ControlledEngine(
        control, at=("extract", "a.7z"), action="pause", killed=False
    )
    seen = []

    result, _ = run_pool(
        tmp_path,
        engine=engine,
        control=control,
        emit=_pause_then_resume(control, engine, seen),
    )

    assert seen == [[("classify", "a.7z"), ("extract", "a.7z"), ("classify", "a.txt")]]
    assert ("probe", "X.7z.001") in engine.calls
    assert output_files(tmp_path) == ["a.txt", "movie.mp4"]
    assert result.unresolved == []


@pytest.mark.parametrize("locked", ["container", "set"])
def test_pause_holds_a_prompt_until_resumed(tmp_path, locked):
    """The pause is requested while the attempt that fails for a password is
    running; the prompt that would follow waits for the resume."""
    if locked == "container":
        write(tmp_path / "b.7z", archive({"b.txt": "b"}, password="pw"))
        at = ("extract", "b.7z")
    else:
        files = {"b.txt": "b"}
        write(tmp_path / "b.7z.001", volume("S", 1, 2, files, password="pw"))
        write(tmp_path / "b.7z.002", volume("S", 2, 2, password="pw"))
        at = ("probe", "b.7z.001")
    control = RunControl()
    engine = ControlledEngine(control, at=at, action="pause", killed=False)
    order = []

    def emit(event):
        if isinstance(event, ev.RunPaused):
            order.append("paused")
            control.resume()

    def prompt(path):
        order.append("prompt")
        return "pw"

    result, _ = run_pool(
        tmp_path, engine=engine, control=control, emit=emit, prompt=prompt
    )

    assert order == ["paused", "prompt"]
    assert output_files(tmp_path) == ["b.txt"]
    assert result.unresolved == []


def test_cancel_while_paused_finishes_the_root_as_cancelled(tmp_path):
    _two_archives(tmp_path)
    control = RunControl()
    engine = ControlledEngine(
        control, at=("extract", "a.7z"), action="pause", killed=False
    )
    seen = []

    def emit(event):
        if isinstance(event, (ev.RunPaused, ev.RunResumed, ev.RunCancelled)):
            seen.append(event)
        if isinstance(event, ev.RunPaused):
            control.request_cancel()

    result, _ = run_pool(tmp_path, engine=engine, control=control, emit=emit)

    assert seen == [ev.RunPaused(str(tmp_path)), ev.RunCancelled(str(tmp_path))]
    assert output_files(tmp_path) == ["a.txt"]
    assert reasons(result) == {"b.7z": "cancelled"}
    assert_orderly(tmp_path, result)


def test_cancel_after_the_loop_ended_is_not_a_cancelled_root(tmp_path):
    _two_archives(tmp_path)
    control = RunControl()

    def mover(source, destination):  # results move out after the loop
        control.request_cancel()
        return shutil.move(source, destination)

    result, remover = run_pool(tmp_path, control=control, mover=mover)

    assert control.cancelled
    assert result.cancelled is False
    assert result.unresolved == []
    assert output_files(tmp_path) == ["a.txt", "b.txt"]
    assert remover.names() == ["a.7z", "b.7z"]


# ------------------------------
# Events
# ------------------------------


class GatedEngine(FakeEngine):
    """Stops inside the extraction of each archive until the test lets it go,
    so requests from the test's thread arrive at a known moment."""

    def __init__(self, control):
        super().__init__()
        self.control = control
        self.entered = {name: threading.Event() for name in ("a.7z", "b.7z")}
        self.release = {name: threading.Event() for name in ("a.7z", "b.7z")}

    def extract(self, archive_path, dest, password=None):
        name = os.path.basename(archive_path)
        self.entered[name].set()
        assert self.release[name].wait(WAIT)
        if self.control.cancelled:
            raise ExtractionCancelled()
        return super().extract(archive_path, dest, password)


def test_control_events_come_from_the_pool_thread_in_order(tmp_path):
    _two_archives(tmp_path)
    control = RunControl()
    engine = GatedEngine(control)
    seen = []
    paused = threading.Event()
    results = []

    def emit(event):
        if isinstance(event, (ev.RunPaused, ev.RunResumed, ev.RunCancelled)):
            seen.append((type(event).__name__, event.root, threading.get_ident()))
        if isinstance(event, ev.RunPaused):
            paused.set()

    pool = _pool(tmp_path, engine, control=control, emit=emit)
    worker = threading.Thread(target=lambda: results.append(pool.run()), daemon=True)
    worker.start()

    assert engine.entered["a.7z"].wait(WAIT)
    control.request_pause()  # while a.7z is extracting
    engine.release["a.7z"].set()
    assert paused.wait(WAIT)  # emitted once a.7z has finished
    assert not engine.entered["b.7z"].is_set()
    control.resume()
    assert engine.entered["b.7z"].wait(WAIT)
    control.request_cancel()  # while b.7z is extracting
    engine.release["b.7z"].set()
    worker.join(WAIT)

    assert not worker.is_alive()
    root = str(tmp_path)
    assert seen == [
        ("RunPaused", root, worker.ident),
        ("RunResumed", root, worker.ident),
        ("RunCancelled", root, worker.ident),
    ]
    (result,) = results
    assert reasons(result) == {"b.7z": "cancelled"}
    assert_orderly(tmp_path, result)


@pytest.mark.parametrize(
    "files", [[], ["notes.txt"], ["film.7z.002"]], ids=["empty", "regular", "cont"]
)
def test_cancel_before_the_pool_is_seen_without_any_archive(tmp_path, files):
    # A cancel requested while the root was scanned reaches no 7-Zip call
    # and no archive check point here; the root still counts as cancelled,
    # so the caller keeps the work directories of earlier runs.
    for name in files:
        write(tmp_path / name, "x")
    control = RunControl()
    control.request_cancel()

    result, _ = run_pool(tmp_path, FakeEngine(), control=control)

    assert result.cancelled
    assert not os.path.exists(os.path.join(str(tmp_path), "temp.deepunzip-test"))
