"""What the window shows while it is not looked at (no Qt, no threads):
the controller asks for attention when a question opens and when a batch
ends, and gives the window a title that says how the batch is going."""

import pytest

import test_main
import test_password_scopes
from deepunzip.gui.controller import Controller
from deepunzip.modules import events as ev

from gui_support import make_root, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _locked_root(locked, parent, name):
    root = parent / name
    root.mkdir()
    (root / f"{name}.7z").write_bytes(b"encrypted fixture")
    locked["needs"][f"{name}.7z"] = "secret"
    return root


def _record(controller):
    """Every change, with the batch's view right after it."""
    seen = []
    controller.subscribe(
        lambda change: seen.append((change.kind, controller.batch_view()))
    )
    return seen


def test_a_question_asks_for_attention(locked, tmp_path):
    controller = Controller()
    controller.add_paths([str(_locked_root(locked, tmp_path, "a"))])
    kinds = []

    def listener(change):
        kinds.append(change.kind)
        if change.kind == "attention" and controller.prompt is not None:
            controller.skip_password()

    controller.subscribe(listener)
    controller.start()

    # Once for the question, once for the end of the batch.
    assert kinds.count("attention") == 2
    first = kinds.index("attention")
    assert "prompt" in kinds[:first]


def test_the_end_of_a_batch_asks_for_attention(fake_7z, tmp_path):
    controller = Controller()
    controller.add_paths([str(make_root(fake_7z, tmp_path, "a"))])
    seen = _record(controller)

    controller.start()

    attention = [view for kind, view in seen if kind == "attention"]
    assert len(attention) == 1
    assert attention[0].safe_to_exit  # the batch is over when it is asked


def test_closing_during_a_batch_asks_for_no_attention(fake_7z, tmp_path):
    controller = Controller()
    controller.add_paths([str(make_root(fake_7z, tmp_path, "a"))])
    kinds = []

    def listener(change):
        kinds.append(change.kind)
        if change.kind == "entry" and controller.batch_view().can_cancel:
            controller.request_exit()

    controller.subscribe(listener)
    controller.start()

    assert "exit" in kinds
    assert "attention" not in kinds


def test_the_title_is_the_product_while_nothing_runs(fake_7z, tmp_path):
    controller = Controller()

    assert controller.batch_view().title == "DeepUnzip"
    controller.add_paths([str(make_root(fake_7z, tmp_path, "a"))])
    assert controller.batch_view().title == "DeepUnzip"


def test_the_title_counts_the_archives_of_the_running_folder(fake_7z, tmp_path):
    root = make_root(
        fake_7z, tmp_path, "a", {"one.7z": {"1.txt": "1"}, "two.7z": {"2.txt": "2"}}
    )
    controller = Controller()
    controller.add_paths([str(root)])
    seen = _record(controller)

    controller.start()

    titles = [view.title for _kind, view in seen]
    assert "1/2 – DeepUnzip" in titles
    assert "2/2 – DeepUnzip" in titles
    assert titles[-1] == "DeepUnzip"


def test_the_title_says_when_a_question_waits(locked, tmp_path):
    controller = Controller()
    controller.add_paths([str(_locked_root(locked, tmp_path, "a"))])
    titles = []

    def listener(change):
        if change.kind == "prompt" and controller.prompt is not None:
            titles.append(controller.batch_view().title)
            controller.skip_password()

    controller.subscribe(listener)
    controller.start()

    assert titles == ["Answer needed – DeepUnzip"]


def test_the_title_says_when_the_batch_is_paused(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    b = make_root(fake_7z, tmp_path, "b")
    controller = Controller()
    controller.add_paths([str(a), str(b)])

    def extracting_a():
        return any(
            entry.live is not None
            and entry.live.current is not None
            and entry.live.current.name == "a.7z"
            for entry in controller.entries
        )

    # During the only archive of the first entry: paused between the two.
    when(controller, extracting_a, controller.pause)
    controller.start()

    assert controller.batch_view().title == "Paused – DeepUnzip"
    controller.resume()
    assert controller.batch_view().title == "DeepUnzip"
