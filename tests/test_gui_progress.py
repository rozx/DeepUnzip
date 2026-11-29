"""The running view of the graphical program: engine events become the view
model through copied snapshots; notices become messages (no Qt, no threads)."""

import copy
import dataclasses
import os

import pytest

import deepunzip.main as main
import test_main
from deepunzip.classes.ArchiveTypes import ArchivePasswordError
from deepunzip.gui import updates as up
from deepunzip.gui.controller import Controller
from deepunzip.gui.view_model import (
    CurrentItem,
    EntryState,
    LiveLine,
    LiveView,
    Message,
)
from deepunzip.modules import events as ev
from deepunzip.modules import work_pool as wp
from deepunzip.modules.rename_history import RenameHistory

from gui_support import entry_of, make_root, pool_result, source_item, states

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _scripted(monkeypatch, script):
    """Replace the engine call by `script(root)`, which emits events and
    returns the pool result."""

    def extract_files(paths, **kwargs):
        return [script(paths[0])]

    monkeypatch.setattr(main, "extract_files", extract_files)


def _folder(tmp_path, name="a"):
    folder = tmp_path / name
    folder.mkdir()
    return folder


def _lines(live):
    return [(line.name, line.unresolved, line.reason) for line in live.lines]


# ------------------------------
# Events → view model
# ------------------------------


def test_each_engine_event_updates_the_running_view(fake_7z, monkeypatch, tmp_path):
    a = _folder(tmp_path)
    outer = source_item(1, a / "outer.7z")
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries
    seen = []

    def emit(event):
        ev.emit(event)
        seen.append((entry.state, copy.deepcopy(entry.live)))

    def script(root):
        emit(ev.RootStarted(1, root))
        emit(ev.RoundStarted(1, 0, 2))
        emit(ev.ItemStarted(outer))
        emit(ev.Progress(outer.path, 41, 410, 1000))
        outer.password_ref = 2
        emit(ev.ItemOpened(outer, 3))
        emit(ev.RoundStarted(2, 1, 1))
        return pool_result(root, [outer])

    _scripted(monkeypatch, script)
    controller.start()

    assert {state for state, _live in seen} == {EntryState.RUNNING}
    lives = [live for _state, live in seen]
    assert (lives[1].round, lives[1].done, lives[1].pending) == (1, 0, 2)
    assert (lives[1].round_text, lives[1].archives_text) == ("round 1", "0/2 archives")
    assert lives[2].current == CurrentItem(1, "outer.7z")
    assert lives[3].current == CurrentItem(1, "outer.7z", 41, 410, 1000, "0.4/1.0 KB")
    assert lives[4].current is None
    assert lives[4].lines == [
        LiveLine(
            item_id=1,
            name="outer.7z",
            text="outer.7z  opened → 3 files · password #2",
            files=3,
            password="password #2",
        )
    ]
    assert (lives[4].done, lives[4].pending) == (1, 1)
    assert lives[4].archives_text == "1/2 archives"
    assert (lives[5].round, lives[5].round_text) == (2, "round 2")


@pytest.mark.parametrize(
    "done, pending, current, expected",
    [
        (0, 0, None, 0),  # nothing is known yet
        (0, 1, None, 0),
        (0, 1, 41, 41),  # one archive: its own percentage
        (1, 1, None, 50),
        (1, 1, 50, 75),  # the pending count includes the one in work
        (3, 0, None, 100),
        (2, 1, 100, 100),
    ],
)
def test_overall_percent_counts_finished_archives_and_the_one_in_work(
    done, pending, current, expected
):
    item = None if current is None else CurrentItem(1, "a.7z", current)
    live = LiveView(done=done, pending=pending, current=item)

    assert live.overall_percent == expected


def test_a_set_in_progress_shows_its_percentage(fake_7z, monkeypatch, tmp_path):
    a = _folder(tmp_path)
    primary = source_item(1, a / "TexturePack.part1.rar")
    controller = Controller()
    controller.add_paths([str(a)])
    seen = []

    def script(root):
        ev.emit(ev.ItemStarted(primary))
        ev.emit(ev.Progress(primary.path, 41))
        seen.append(copy.deepcopy(controller.entries[0].live.current))
        return pool_result(root, [primary])

    _scripted(monkeypatch, script)
    controller.start()

    assert seen == [CurrentItem(1, "TexturePack.part1.rar", 41)]


def test_unresolved_mark_goes_when_the_item_is_worked_on_again(
    fake_7z, monkeypatch, tmp_path
):
    a = _folder(tmp_path)
    primary = source_item(1, a / "Set.zip")
    part = source_item(2, a / "Set.z01")
    lone = source_item(3, a / "lone.7z")
    controller = Controller()
    controller.add_paths([str(a)])
    seen = []

    def emit(event):
        ev.emit(event)
        live = controller.entries[0].live
        seen.append((_lines(live), live.current and live.current.name))

    def script(root):
        primary.state, primary.reason = wp.State.UNRESOLVED, "missing volume"
        emit(ev.ItemUnresolved(primary))
        part.state, part.reason = wp.State.UNRESOLVED, "unmatched volume"
        emit(ev.ItemUnresolved(part))
        lone.state, lone.reason = wp.State.UNRESOLVED, "password"
        emit(ev.ItemUnresolved(lone))
        # The missing volume turned up: the set is tried again and extracts.
        emit(ev.ItemStarted(primary))
        emit(ev.SetAssembled(primary, (primary, part), 5))
        return pool_result(root, [primary, part, lone])

    _scripted(monkeypatch, script)
    controller.start()

    assert seen[0] == ([("Set.zip", True, "missing volume")], None)
    assert seen[2][0] == [
        ("Set.zip", True, "missing volume"),
        ("Set.z01", True, "unmatched volume"),
        ("lone.7z", True, "password"),
    ]
    # In progress: its own mark is gone, the others stay.
    assert seen[3] == (
        [("Set.z01", True, "unmatched volume"), ("lone.7z", True, "password")],
        "Set.zip",
    )
    # Finished: the set's volumes are settled too.
    assert seen[4] == ([("lone.7z", True, "password"), ("Set.zip", False, "")], None)


def test_unresolved_line_carries_the_reason_as_text(fake_7z, monkeypatch, tmp_path):
    a = _folder(tmp_path)
    locked = source_item(1, a / "locked.7z", state=wp.State.UNRESOLVED)
    locked.reason = "password"
    controller = Controller()
    controller.add_paths([str(a)])
    seen = []

    def script(root):
        ev.emit(ev.ItemStarted(locked))
        ev.emit(ev.ItemUnresolved(locked))
        seen.append(copy.deepcopy(controller.entries[0].live))
        return pool_result(root, [locked])

    _scripted(monkeypatch, script)
    controller.start()

    (live,) = seen
    assert live.current is None  # no longer in progress
    assert live.lines == [
        LiveLine(
            item_id=1,
            name="locked.7z",
            text="locked.7z  unresolved: wrong or missing password",
            unresolved=True,
            reason="password",
        )
    ]


def test_view_is_built_from_copies_not_from_the_engines_items(
    fake_7z, monkeypatch, tmp_path
):
    a = _folder(tmp_path)
    item = source_item(1, a / "locked.7z", state=wp.State.UNRESOLVED)
    item.reason = "password"
    controller = Controller()
    controller.add_paths([str(a)])
    seen = []

    def script(root):
        ev.emit(ev.ItemUnresolved(item))
        # The pool keeps changing its item; the view must not follow.
        item.reason, item.path = "error", str(a / "renamed.7z")
        ev.emit(ev.RoundStarted(2, 0, 0))
        seen.append(_lines(controller.entries[0].live))
        return pool_result(root, [item])

    _scripted(monkeypatch, script)
    controller.start()

    assert seen == [[("locked.7z", True, "password")]]


def _plain(value):
    if value is None or isinstance(value, (str, int, bool)):
        return True
    if isinstance(value, tuple):
        return all(_plain(part) for part in value)
    return False


def test_every_update_of_an_engine_event_is_plain_data(tmp_path):
    item = source_item(1, tmp_path / "a.7z")
    part = source_item(2, tmp_path / "a.7z.002")
    engine_events = [
        ev.RoundStarted(1, 0, 1),
        ev.ItemStarted(item),
        ev.Progress(item.path, 10, 1, 10),
        ev.ItemOpened(item, 2),
        ev.SetAssembled(item, (item, part), 2),
        ev.ItemUnresolved(item),
        ev.Notice("warning", "notice.remove_failed", {"detail": OSError("locked")}),
        ev.RunPaused(str(tmp_path)),
        ev.RunResumed(str(tmp_path)),
        ev.RunCancelled(str(tmp_path)),
    ]

    for event in engine_events:
        update = up.snapshot(7, event)
        assert update.entry_id == 7
        for field in dataclasses.fields(update):
            assert _plain(getattr(update, field.name)), (update, field.name)

    assert up.snapshot(7, ev.RootStarted(1, str(tmp_path))) is None
    assert up.snapshot(7, ev.PromptNeeded(item.path)) is None
    assert up.snapshot(7, ev.RootFinished(pool_result(tmp_path))) is None


def test_final_result_replaces_the_live_list(fake_7z, tmp_path):
    a = make_root(
        fake_7z,
        tmp_path,
        "a",
        {"outer.7z": {"inner.7z": "nested"}, "locked.7z": {"x.txt": "x"}},
    )
    fake_7z["contents"]["inner.7z"] = {"file.txt": "x"}
    fake_7z["failures"]["locked.7z"] = ArchivePasswordError("Wrong password")
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries
    seen = []
    controller.subscribe(
        lambda change: entry.live and seen.append((entry.state, _lines(entry.live)))
    )
    controller.subscribe(
        lambda change: controller.prompt and controller.skip_password()
    )

    controller.start()

    # While it still ran, the wrong password was marked and archives finished.
    assert (EntryState.RUNNING, [("locked.7z", True, "password")]) in seen
    assert seen[-1][1] == [
        ("locked.7z", True, "password"),
        ("outer.7z", False, ""),
        ("inner.7z", False, ""),
    ]
    assert entry.state is EntryState.DONE_UNRESOLVED
    assert entry.live is None
    assert entry.result.status == "unresolved"


def test_events_of_an_entry_that_is_not_running_are_ignored(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries

    controller.apply(up.RoundStarted(entry.id, 3, 1, 1))
    controller.apply(up.MessageAdded(999, "info", "nobody"))

    assert entry.live is None and entry.state is EntryState.WAITING


# ------------------------------
# Notices → messages
# ------------------------------


def test_notices_are_messages_of_the_entry_that_runs_or_starts(
    fake_7z, monkeypatch, tmp_path
):
    a, b = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    controller = Controller()
    controller.add_paths([str(a), str(b)])

    def script(root):
        name = os.path.basename(root)
        # Before the root starts, like the notice about the rules file.
        ev.notice("info", "notice.rules_builtin_changed", path=f"rules-{name}")
        ev.emit(ev.RootStarted(1, root))
        ev.notice("warning", "notice.remove_failed", detail=f"{name}.7z is locked")
        return pool_result(root)

    _scripted(monkeypatch, script)
    controller.start()

    first, second = controller.entries
    assert [m.level for m in first.messages] == ["info", "warning"]
    assert "rules-a" in first.messages[0].text
    assert first.messages[1] == Message("warning", "a.7z is locked")
    assert second.messages[1] == Message("warning", "b.7z is locked")
    assert states(controller) == [("a", "done"), ("b", "done")]


def test_restored_volumes_are_a_message_and_no_question(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    home = mods / "src" / "X.7z.002"
    stranded = mods / "temp.deepunzip-old" / ".assemble" / "1" / "X.7z.002"
    stranded.parent.mkdir(parents=True)
    stranded.write_bytes(b"volume")
    home.parent.mkdir()
    RenameHistory(str(mods)).record(str(home), str(stranded), kind="relocation")
    controller = Controller()
    controller.add_paths([str(mods)])
    kinds = []
    controller.subscribe(lambda change: kinds.append(change.kind))

    controller.start()

    entry = entry_of(controller, mods)
    assert (
        Message("info", "Restored 1 source volume(s) moved by an interrupted run")
        in entry.messages
    )
    assert "prompt" not in kinds
    assert home.exists()


def test_messages_stay_with_a_finished_entry(fake_7z, monkeypatch, tmp_path):
    a = _folder(tmp_path)
    controller = Controller()
    controller.add_paths([str(a)])

    def script(root):
        ev.notice("warning", "notice.remove_failed", detail="a.7z is locked")
        return pool_result(root)

    _scripted(monkeypatch, script)
    controller.start()

    (entry,) = controller.entries
    assert entry.state is EntryState.DONE
    assert entry.messages == [Message("warning", "a.7z is locked")]
