"""Quick-open behavior in the toolkit-free controller: auto-start on OS open,
auto-close on clean completion, and staying open on any issue or manual use."""

import test_main
import test_password_scopes
from deepunzip.gui.controller import Controller
from deepunzip.gui.view_model import BatchState, EntryState

from gui_support import make_root, states, when

fake_7z = test_main.fake_7z  # shared fixture
locked = test_password_scopes.locked


def _locked_file(locked, parent, name, password="secret"):
    root = parent / name
    root.mkdir()
    archive = root / f"{name}.7z"
    archive.write_bytes(b"encrypted fixture")
    locked["needs"][f"{name}.7z"] = password
    return archive


def test_open_external_paths_queues_without_starting_when_disabled(fake_7z, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: False,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)

    result = controller.open_external_paths([str(root / "a.7z")], launched=True)

    assert len(result.entry_ids) == 1
    assert states(controller) == [("a", "waiting")]
    assert fake_7z["extracted"] == []
    assert not any(c.kind == "exit" for c in changes)


def test_open_external_paths_auto_starts_and_auto_closes_when_launched_cleanly(
    fake_7z, tmp_path
):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)

    controller.open_external_paths([str(root / "a.7z")], launched=True)

    assert states(controller) == [("a", "done")]
    assert fake_7z["extracted"] == ["a.7z"]
    assert any(c.kind == "exit" for c in changes)
    # No taskbar flash / dock bounce when auto-closing cleanly.
    assert not any(c.kind == "attention" for c in changes)


def test_open_external_paths_stays_open_when_auto_close_is_off(fake_7z, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: False,
    )
    changes = []
    controller.subscribe(changes.append)

    controller.open_external_paths([str(root / "a.7z")], launched=True)

    assert states(controller) == [("a", "done")]
    assert not any(c.kind == "exit" for c in changes)
    assert any(c.kind == "attention" for c in changes)


def test_already_open_window_auto_starts_but_never_auto_closes(fake_7z, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)

    controller.open_external_paths([str(root / "a.7z")], launched=False)

    assert states(controller) == [("a", "done")]
    assert not any(c.kind == "exit" for c in changes)
    assert any(c.kind == "attention" for c in changes)


def test_manual_add_paths_never_auto_starts_even_when_option_is_on(fake_7z, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )

    controller.add_paths([str(root / "a.7z")])

    assert states(controller) == [("a", "waiting")]
    assert fake_7z["extracted"] == []


def test_unresolved_archive_keeps_window_open(locked, tmp_path):
    archive = _locked_file(locked, tmp_path, "secret")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)
    when(controller, lambda: controller.prompt is not None, controller.skip_password)

    controller.open_external_paths([str(archive)], launched=True)

    assert states(controller) == [("secret", "done_unresolved")]
    assert not any(c.kind == "exit" for c in changes)
    assert any(c.kind == "attention" for c in changes)


def test_password_answered_correctly_still_auto_closes(locked, tmp_path):
    archive = _locked_file(locked, tmp_path, "secret", password="open")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)
    when(
        controller,
        lambda: controller.prompt is not None,
        lambda: controller.answer_password("open"),
    )

    controller.open_external_paths([str(archive)], launched=True)

    assert states(controller) == [("secret", "done")]
    assert any(c.kind == "exit" for c in changes)


def test_missing_path_alongside_valid_archive_keeps_window_open(fake_7z, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)

    controller.open_external_paths(
        [str(root / "a.7z"), str(tmp_path / "missing.zip")], launched=True
    )

    assert states(controller) == [("a", "done")]
    assert not any(c.kind == "exit" for c in changes)


def test_second_external_file_arriving_mid_run_chains_and_then_auto_closes(
    fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    b = make_root(fake_7z, tmp_path, "b")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    sent_second = False

    def on_change(change):
        nonlocal sent_second
        changes.append(change)
        if (
            not sent_second
            and change.kind == "entry"
            and controller.entries[0].state is EntryState.RUNNING
        ):
            sent_second = True
            controller.open_external_paths([str(b / "b.7z")], launched=False)

    controller.subscribe(on_change)

    controller.open_external_paths([str(a / "a.7z")], launched=True)

    assert states(controller) == [("a", "done"), ("b", "done")]
    assert controller.batch_view().state is BatchState.IDLE
    assert sum(1 for c in changes if c.kind == "exit") == 1


def test_manual_drop_mid_quick_open_run_disarms_auto_close(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    b = make_root(fake_7z, tmp_path, "b")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    dropped = False

    def on_change(change):
        nonlocal dropped
        changes.append(change)
        if (
            not dropped
            and change.kind == "entry"
            and controller.entries[0].state is EntryState.RUNNING
        ):
            dropped = True
            controller.add_paths([str(b)])

    controller.subscribe(on_change)

    controller.open_external_paths([str(a / "a.7z")], launched=True)

    assert states(controller) == [("a", "done"), ("b", "waiting")]
    assert not any(c.kind == "exit" for c in changes)


def test_external_open_does_not_auto_start_previously_manual_waiting_folder(
    fake_7z, tmp_path
):
    manual = make_root(fake_7z, tmp_path, "manual")
    ext = make_root(fake_7z, tmp_path, "ext")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    controller.subscribe(changes.append)

    controller.add_paths([str(manual)])
    controller.open_external_paths([str(ext / "ext.7z")], launched=False)

    assert states(controller) == [("manual", "waiting"), ("ext", "done")]
    assert fake_7z["extracted"] == ["ext.7z"]
    assert not any(c.kind == "exit" for c in changes)


def test_chained_external_open_mid_run_does_not_auto_start_manual_waiting_folder(
    fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    manual = make_root(fake_7z, tmp_path, "manual")
    ext = make_root(fake_7z, tmp_path, "ext")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    injected = False

    def on_change(change):
        nonlocal injected
        changes.append(change)
        if (
            not injected
            and change.kind == "entry"
            and controller.entries[0].state is EntryState.RUNNING
        ):
            injected = True
            controller.add_paths([str(manual)])
            controller.open_external_paths([str(ext / "ext.7z")], launched=False)

    controller.subscribe(on_change)

    controller.open_external_paths([str(a / "a.7z")], launched=True)

    assert states(controller) == [
        ("a", "done"),
        ("manual", "waiting"),
        ("ext", "done"),
    ]
    assert fake_7z["extracted"] == ["a.7z", "ext.7z"]
    assert not any(c.kind == "exit" for c in changes)


def test_external_open_merged_into_manual_folder_does_not_auto_start_it(
    fake_7z, tmp_path
):
    manual = make_root(fake_7z, tmp_path, "manual")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )

    controller.add_paths([str(manual)])
    controller.open_external_paths([str(manual / "manual.7z")], launched=False)

    assert states(controller) == [("manual", "waiting")]
    assert fake_7z["extracted"] == []


def test_disarm_auto_close_mid_run_keeps_window_open(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    disarmed = False

    def on_change(change):
        nonlocal disarmed
        changes.append(change)
        if (
            not disarmed
            and change.kind == "entry"
            and controller.entries[0].state is EntryState.RUNNING
        ):
            disarmed = True
            controller.disarm_auto_close()

    controller.subscribe(on_change)

    controller.open_external_paths([str(a / "a.7z")], launched=True)

    assert states(controller) == [("a", "done")]
    assert not any(c.kind == "exit" for c in changes)
    assert any(c.kind == "attention" for c in changes)


def test_external_parent_merging_external_and_manual_subfolders_does_not_auto_start(
    fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    parent = tmp_path / "parent"
    parent.mkdir()
    ext_sub = make_root(fake_7z, parent, "external")
    manual_sub = make_root(fake_7z, parent, "manual")
    controller = Controller(
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    changes = []
    injected = False

    def on_change(change):
        nonlocal injected
        changes.append(change)
        if (
            not injected
            and change.kind == "entry"
            and controller.entries[0].state is EntryState.RUNNING
        ):
            injected = True
            controller.open_external_paths([str(ext_sub)], launched=False)
            controller.add_paths([str(manual_sub)])
            controller.open_external_paths([str(parent)], launched=False)

    controller.subscribe(on_change)

    controller.open_external_paths([str(a / "a.7z")], launched=True)

    assert states(controller) == [("a", "done"), ("parent", "waiting")]
    assert fake_7z["extracted"] == ["a.7z"]
    assert not any(c.kind == "exit" for c in changes)
