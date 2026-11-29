"""Run control in `extract_files` (several input roots, rename history,
leftover work directories, the prompt callable) and in the renderers.

`extract_files` runs the real work pool on the mocked 7-Zip of test_main.py.
"""

import io
import json
import os

import pytest
from rich.console import Console

import deepunzip.main as main
import test_main
from deepunzip.classes.ArchiveTypes import ArchivePasswordError
from deepunzip.modules import const
from deepunzip.modules import events as ev
from deepunzip.modules import i18n, render
from deepunzip.modules import work_pool as wp
from deepunzip.modules.rename_history import HISTORY_FILENAME
from deepunzip.modules.run_control import ExtractionCancelled, RunControl

from fake_archives import archive, run_pool, write
from test_run_control_pool import ControlledEngine

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
FakeDetector = test_main.FakeDetector
_outputs = test_main._outputs

CONTROL_EVENTS = (ev.RunPaused, ev.RunResumed, ev.RunCancelled)


@pytest.fixture
def emitted():
    """Collect the run's events; `react` callbacks see each event as it comes."""
    state = {"events": [], "react": []}

    def sink(event):
        state["events"].append(event)
        for callback in state["react"]:
            callback(event)

    ev.set_sink(sink)
    yield state
    ev.set_sink(None)


def _roots(fake_7z, tmp_path, names):
    roots = []
    for name in names:
        root = tmp_path / name
        root.mkdir()
        (root / f"{name}.7z").write_bytes(b"dummy")
        fake_7z["contents"][f"{name}.7z"] = {f"{name}.txt": name}
        roots.append(root)
    return roots


def _cancel_at(fake_7z, emitted, control, name):
    """Cancel when `name` starts extracting; 7-Zip is stopped in that call."""
    fake_7z["failures"][name] = ExtractionCancelled()

    def react(event):
        if isinstance(event, ev.ItemStarted) and event.item.name == name:
            control.request_cancel()

    emitted["react"].append(react)


def _scans(monkeypatch):
    """Record which paths `read_dir` is asked to scan."""
    scanned = []
    real_read_dir = main.file_utils.read_dir

    def read_dir(paths, *args, **kwargs):
        scanned.append(list(paths))
        return real_read_dir(paths, *args, **kwargs)

    monkeypatch.setattr(main.file_utils, "read_dir", read_dir)
    return scanned


# ------------------------------
# Input roots
# ------------------------------


def test_roots_after_a_cancelled_root_are_not_started(
    fake_7z, emitted, monkeypatch, tmp_path
):
    a, b, c = _roots(fake_7z, tmp_path, "abc")
    scanned = _scans(monkeypatch)
    control = RunControl()
    _cancel_at(fake_7z, emitted, control, "b.7z")

    results = main.extract_files([str(a), str(b), str(c)], control=control)

    assert [result.cancelled for result in results] == [False, True]
    started = [e.root for e in emitted["events"] if isinstance(e, ev.RootStarted)]
    assert started == [str(a), str(b)]
    assert scanned == [[str(a)], [str(b)]]
    assert os.listdir(c) == ["c.7z"]  # not renamed, no work directory
    assert _outputs(a) == ["a.txt"]
    assert os.listdir(b) == ["b.7z"]
    assert [(i.name, i.reason) for i in results[1].unresolved] == [
        ("b.7z", "cancelled")
    ]


def test_cancel_requested_before_the_run_starts_no_root(
    fake_7z, emitted, monkeypatch, tmp_path
):
    (a,) = _roots(fake_7z, tmp_path, "a")
    scanned = _scans(monkeypatch)
    control = RunControl()
    control.request_cancel()

    assert main.extract_files([str(a)], control=control) == []

    assert emitted["events"] == []
    assert scanned == []
    assert os.listdir(a) == ["a.7z"]


def test_run_without_a_control_starts_every_root(fake_7z, emitted, tmp_path):
    a, b = _roots(fake_7z, tmp_path, "ab")

    results = main.extract_files([str(a), str(b)])

    assert [result.cancelled for result in results] == [False, False]
    assert not [e for e in emitted["events"] if isinstance(e, CONTROL_EVENTS)]


def test_pause_during_the_last_archive_of_a_root_waits_before_the_next_root(
    fake_7z, emitted, monkeypatch, tmp_path
):
    a, b = _roots(fake_7z, tmp_path, "ab")
    scanned = _scans(monkeypatch)
    control = RunControl()
    at_pause = []

    def react(event):
        if isinstance(event, ev.ItemStarted) and event.item.name == "a.7z":
            control.request_pause()
        if isinstance(event, ev.RunPaused):
            # The first root is finalized; the second is untouched.
            at_pause.append(
                (
                    _outputs(a),
                    sorted(os.listdir(a)),
                    os.listdir(b),
                    list(scanned),
                    [type(e).__name__ for e in emitted["events"][-2:]],
                )
            )
            control.resume()

    emitted["react"].append(react)

    results = main.extract_files([str(a), str(b)], control=control)

    assert at_pause == [
        (
            ["a.txt"],
            [const.OUTPUT_FOLDER],
            ["b.7z"],
            [[str(a)]],
            ["RootFinished", "RunPaused"],
        )
    ]
    control_events = [e for e in emitted["events"] if isinstance(e, CONTROL_EVENTS)]
    assert control_events == [ev.RunPaused(str(b)), ev.RunResumed(str(b))]
    assert [result.cancelled for result in results] == [False, False]
    assert _outputs(b) == ["b.txt"]
    assert scanned == [[str(a)], [str(b)]]


def test_cancel_while_paused_between_two_roots_starts_no_further_root(
    fake_7z, emitted, tmp_path
):
    a, b = _roots(fake_7z, tmp_path, "ab")
    control = RunControl()

    def react(event):
        if isinstance(event, ev.ItemStarted):
            control.request_pause()
        if isinstance(event, ev.RunPaused):
            control.request_cancel()

    emitted["react"].append(react)

    results = main.extract_files([str(a), str(b)], control=control)

    assert [result.cancelled for result in results] == [False]  # a had finished
    assert _outputs(a) == ["a.txt"]
    assert os.listdir(b) == ["b.7z"]
    assert not [e for e in emitted["events"] if isinstance(e, ev.RunResumed)]


# ------------------------------
# What a cancelled root leaves behind
# ------------------------------


def test_leftover_work_directories_are_kept_after_a_cancelled_root(
    fake_7z, emitted, tmp_path
):
    leftover = tmp_path / "temp.deepunzip-old" / "A"
    leftover.mkdir(parents=True)
    (leftover / "a.txt").write_text("partial", encoding="utf-8")
    (tmp_path / "A.7z").write_bytes(b"dummy")
    fake_7z["contents"]["A.7z"] = {"a.txt": "a"}
    control = RunControl()
    _cancel_at(fake_7z, emitted, control, "A.7z")

    (result,) = main.extract_files([str(tmp_path)], control=control)

    assert result.cancelled and not result.work_dir_kept
    assert (leftover / "a.txt").exists()
    assert "temp.deepunzip-old" not in fake_7z["removed"]
    assert sorted(os.listdir(tmp_path)) == ["A.7z", "temp.deepunzip-old"]


def test_uncloaked_source_kept_after_a_cancel_gets_its_name_back(
    fake_7z, emitted, monkeypatch, tmp_path
):
    (tmp_path / "a.7z").write_bytes(b"dummy")
    fake_7z["contents"]["a.7z"] = {"a.txt": "a"}
    cloaked = tmp_path / "movie.7z.001删除"
    cloaked.write_bytes(b"volume")
    detector = FakeDetector({"movie.7z.001删除": "movie.7z.001"})
    monkeypatch.setattr(
        main.file_utils, "create_cloaked_detector", lambda active=None: detector
    )
    control = RunControl()
    _cancel_at(fake_7z, emitted, control, "a.7z")  # before the set is tried

    (result,) = main.extract_files([str(tmp_path)], control=control)

    assert sorted(i.name for i in result.unresolved) == ["a.7z", "movie.7z.001"]
    assert {i.reason for i in result.unresolved} == {"cancelled"}
    assert sorted(os.listdir(tmp_path)) == ["a.7z", "movie.7z.001删除"]
    assert not (tmp_path / HISTORY_FILENAME).exists()


def test_cancel_during_the_first_classification_reverts_the_renames(
    fake_7z, monkeypatch, tmp_path
):
    for name in ("1.7z隐藏", "2.7z", "3.7z隐藏"):
        (tmp_path / name).write_bytes(b"dummy")
    detector = FakeDetector({"1.7z隐藏": "1.7z", "3.7z隐藏": "3.7z"})
    monkeypatch.setattr(
        main.file_utils, "create_cloaked_detector", lambda active=None: detector
    )
    for name in ("1.7z", "2.7z", "3.7z"):
        fake_7z["contents"][name] = {"x.txt": "x"}
    control = RunControl()
    is_valid = main.archive_utils.is_valid_archive

    def stopped_at_the_second(path, *args, **kwargs):
        assert kwargs["control"] is control
        if os.path.basename(path) == "2.7z":
            control.request_cancel()
            raise ExtractionCancelled()
        return is_valid(path, *args, **kwargs)

    monkeypatch.setattr(main.archive_utils, "is_valid_archive", stopped_at_the_second)

    (result,) = main.extract_files([str(tmp_path)], control=control)

    assert result.cancelled
    # Every source is reported, none as "not a valid archive".
    assert [(i.name, i.reason) for i in result.unresolved] == [
        ("1.7z", "cancelled"),
        ("2.7z", "cancelled"),
        ("3.7z隐藏", "cancelled"),
    ]
    assert fake_7z["extracted"] == []
    assert sorted(os.listdir(tmp_path)) == ["1.7z隐藏", "2.7z", "3.7z隐藏"]


# ------------------------------
# The prompt callable
# ------------------------------


def _locked(fake_7z, tmp_path):
    (tmp_path / "locked.7z").write_bytes(b"dummy")
    fake_7z["contents"]["locked.7z"] = {"a.txt": "a"}
    fake_7z["failures"]["locked.7z"] = ArchivePasswordError("Wrong password")


def test_caller_can_pass_its_own_password_prompt(fake_7z, monkeypatch, tmp_path):
    _locked(fake_7z, tmp_path)
    monkeypatch.setattr(
        "builtins.input", lambda *a, **k: pytest.fail("stdin prompt used")
    )
    asked = []

    def prompt(path):
        asked.append(os.path.basename(path))
        return None  # skip

    # Its own prompt needs no terminal: `interactive` is about stdin only.
    main.extract_files([str(tmp_path)], interactive=False, prompt=prompt)

    assert asked == ["locked.7z"]


def test_answer_of_the_callers_prompt_is_not_tried_after_a_cancel(fake_7z, tmp_path):
    _locked(fake_7z, tmp_path)
    control = RunControl()

    def prompt(path):
        control.request_cancel()  # the caller ends its prompt when it cancels
        return "typed"

    (result,) = main.extract_files([str(tmp_path)], control=control, prompt=prompt)

    assert result.cancelled
    assert fake_7z["extracted"] == []
    assert [(i.name, i.reason) for i in result.unresolved] == [
        ("locked.7z", "cancelled")
    ]


# ------------------------------
# Renderers
# ------------------------------


def _renderers():
    plain_stream, json_stream, tree_stream = (io.StringIO() for _ in range(3))
    console = Console(file=tree_stream, force_terminal=True, width=100)
    return {
        "plain": (render.create_renderer(False, stream=plain_stream), plain_stream),
        "json": (render.create_renderer(True, stream=json_stream), json_stream),
        "tree": (render.TreeRenderer(console), tree_stream),
    }


@pytest.mark.parametrize("kind", ["plain", "json", "tree"])
def test_renderers_ignore_the_control_events(kind):
    renderer, stream = _renderers()[kind]
    for event in (ev.RunPaused("r"), ev.RunResumed("r"), ev.RunCancelled("r")):
        renderer(event)
    renderer.close()
    assert stream.getvalue() == ""


def _cancelled_run(root, handle):
    inner = archive({"f.txt": "f"})
    write(root / "outer.7z", archive({"inner.7z": inner, "r.txt": "r"}))
    control = RunControl()
    engine = ControlledEngine(control, at=("extract", "outer.7z"), killed=False)
    handle(ev.RunStarted("9.9.9", (str(root),)))
    handle(ev.RootStarted(1, str(root)))
    result, _ = run_pool(root, engine=engine, control=control, emit=handle)
    handle(ev.RunFinished((result,), 1, 2.5))
    return result


def test_json_output_of_a_cancelled_root_keeps_schema_version_1(tmp_path):
    renderer, stream = _renderers()["json"]

    _cancelled_run(tmp_path, renderer)

    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert render.SCHEMA_VERSION == 1
    assert {line["schema_version"] for line in lines} == {1}
    assert {line["event"] for line in lines} <= {
        "start",
        "root",
        "round",
        "item",
        "unresolved",
        "summary",
    }
    (unresolved,) = [line for line in lines if line["event"] == "unresolved"]
    assert unresolved["reason"] == "cancelled"
    assert unresolved["preserved_to"] is None
    assert lines[-1]["unresolved"][0]["reason"] == "cancelled"


def test_tree_names_the_source_of_a_discarded_item(tmp_path):
    renderer, stream = _renderers()["plain"]

    _cancelled_run(tmp_path, renderer)

    out = stream.getvalue()
    assert "inner.7z  unresolved: cancelled" in out
    assert "inner.7z: cancelled → not kept; outer.7z produces it again" in out
    assert "kept in place" not in out


def test_tree_says_a_cancelled_source_is_kept_in_place(tmp_path):
    write(tmp_path / "a.7z", archive({"a.txt": "a"}))
    control = RunControl()
    control.request_cancel()
    renderer, stream = _renderers()["plain"]
    renderer(ev.RootStarted(1, str(tmp_path)))

    run_pool(tmp_path, control=control, emit=renderer)

    assert "a.7z: cancelled → kept in place" in stream.getvalue()


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_reason_cancelled_has_text_in_every_language(language):
    assert i18n.CATALOG["reason.cancelled"][language].strip()
    i18n.set_language(language)
    assert render.reason_text("cancelled") == i18n.CATALOG["reason.cancelled"][language]


def test_cancelled_is_the_reason_the_pool_gives():
    assert wp.CANCELLED == "cancelled"
