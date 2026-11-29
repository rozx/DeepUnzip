"""The password and interrupted-run prompts of the graphical program's
controller: blocking callables of the engine, answered by the interface
(no Qt, no threads)."""

import os

import pytest

import test_main
import test_password_scopes
from deepunzip.gui import updates as up
from deepunzip.gui.controller import Controller
from deepunzip.gui.threads import AnswerSlot
from deepunzip.gui.view_model import (
    FOLDER_DATA,
    FOLDER_LINKED_OUT,
    SAVE_GLOBAL,
    SAVE_RUN,
    BatchState,
    EntryState,
    PasswordPrompt,
    RecoveryPrompt,
)
from deepunzip.modules import events as ev
from deepunzip.modules.rename_history import HISTORY_FILENAME, RenameHistory

from gui_support import entry_of, make_root, states, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _locked_root(locked, parent, name, archives):
    """A folder whose archives need the given passwords."""
    root = parent / name
    root.mkdir(parents=True)
    for archive, password in archives.items():
        (root / archive).write_bytes(b"encrypted fixture")
        locked["needs"][archive] = password
    return root


def _on_prompt(controller, *actions):
    """Answer the prompts in turn: one action per prompt that opens."""
    asked = []
    pending = list(actions)

    def listener(change):
        if change.kind == "prompt" and controller.prompt is not None:
            entry = controller.entry(controller.prompt.entry_id)
            asked.append((controller.prompt, entry.state))
            pending.pop(0)()

    controller.subscribe(listener)
    return asked


def _book(folder):
    path = folder / "passwords.txt"
    return path.read_text(encoding="utf-8") if path.exists() else None


# ------------------------------
# The password prompt
# ------------------------------


def test_typed_password_opens_the_archive_and_goes_to_the_global_book(
    locked, program_dir, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "typed"})
    controller = Controller()
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    lines = []
    controller.subscribe(
        lambda change: entry.live and lines.extend(x.text for x in entry.live.lines)
    )
    asked = _on_prompt(controller, lambda: controller.answer_password("typed"))

    controller.start()

    assert asked == [
        (
            PasswordPrompt(
                entry_id=entry.id,
                root=str(mods),
                archive="pack.7z",
                text="No known password opens pack.7z.",
                default_destination="global",
            ),
            EntryState.NEEDS_ANSWER,
        )
    ]
    assert controller.prompt is None
    assert entry.state is EntryState.DONE
    assert locked["tried"]["pack.7z"] == ["", "typed"]
    assert _book(program_dir) == "typed\n" and _book(mods) is None
    # Referred to as typed, like the console; never the password itself.
    assert lines[-1] == "pack.7z  opened → 1 file · entered password"


def test_prompt_says_when_the_root_has_no_folder_book_of_its_own(
    locked, program_dir, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", {"a.7z": "pa"})
    (program_dir / "b.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["b.7z"] = "pb"
    controller = Controller()
    controller.add_paths([str(mods), str(program_dir)])
    asked = _on_prompt(
        controller,
        lambda: controller.answer_password("pa"),
        lambda: controller.answer_password("pb"),
    )

    controller.start()

    # The data folder's book is the global book: no folder-only choice.
    assert [(prompt.root, prompt.folder_book) for prompt, _state in asked] == [
        (str(mods), True),
        (str(program_dir), False),
    ]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_prompt_follows_the_books_the_engine_took_at_root_start(
    locked, program_dir, tmp_path, monkeypatch
):
    """The engine's view is fixed when the root starts. If the folder's link
    to the global book goes away later, the prompt must not offer a
    folder-only choice that the engine would save globally."""
    import deepunzip.main as main

    global_book = program_dir / "passwords.txt"
    global_book.write_text("", encoding="utf-8")
    mods = _locked_root(locked, tmp_path, "mods", {"a.7z": "pa"})
    link = mods / "passwords.txt"
    try:
        link.symlink_to(global_book)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    real_engine = main.SevenZipEngine

    def engine_then_unlink(*args, **kwargs):
        # Made right after the root's books: the link goes away afterwards.
        if link.is_symlink():
            link.unlink()
        return real_engine(*args, **kwargs)

    monkeypatch.setattr(main, "SevenZipEngine", engine_then_unlink)
    controller = Controller()
    controller.add_paths([str(mods)])
    asked = _on_prompt(controller, lambda: controller.answer_password("pa"))

    controller.start()

    assert [prompt.folder_book for prompt, _state in asked] == [False]


def test_prompt_names_a_folder_book_that_links_out_of_its_folder(
    locked, program_dir, tmp_path
):
    from deepunzip.modules.i18n import t

    mods = _locked_root(locked, tmp_path, "mods", {"a.7z": "pa"})
    outside = tmp_path / "elsewhere" / "list.txt"
    outside.parent.mkdir()
    outside.write_text("", encoding="utf-8")
    try:
        os.symlink(outside, mods / "passwords.txt")
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    controller = Controller()
    controller.add_paths([str(mods)])
    asked = _on_prompt(controller, lambda: controller.answer_password("pa"))

    controller.start()

    [(prompt, _state)] = asked
    assert prompt.folder_book is False
    assert prompt.folder_reason == FOLDER_LINKED_OUT
    assert prompt.folder_note == t("gui.password.folder_linked_out")
    assert prompt.default_destination == SAVE_RUN


def test_the_data_folders_prompt_gives_its_own_reason(locked, program_dir):
    from deepunzip.modules.i18n import t

    (program_dir / "b.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["b.7z"] = "pb"
    controller = Controller()
    controller.add_paths([str(program_dir)])
    asked = _on_prompt(controller, lambda: controller.answer_password("pb"))

    controller.start()

    [(prompt, _state)] = asked
    assert prompt.folder_reason == FOLDER_DATA
    assert prompt.folder_note == t("gui.password.folder_is_global")
    assert prompt.default_destination == SAVE_GLOBAL


def test_a_password_for_this_run_only_unlocks_without_a_global_save(
    locked, program_dir, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", {"a.7z": "pa"})
    outside = tmp_path / "elsewhere" / "list.txt"
    outside.parent.mkdir()
    outside.write_text("", encoding="utf-8")
    try:
        os.symlink(outside, mods / "passwords.txt")
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    controller = Controller()
    controller.add_paths([str(mods)])
    _on_prompt(controller, lambda: controller.answer_password("pa", SAVE_RUN))

    controller.start()

    assert states(controller) == [("mods", "done")]
    assert _book(program_dir) is None  # the global book is untouched
    assert outside.read_text(encoding="utf-8") == ""


def test_this_run_only_in_the_data_folder_saves_no_global_password(locked, program_dir):
    (program_dir / "b.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["b.7z"] = "pb"
    controller = Controller()
    controller.add_paths([str(program_dir)])
    _on_prompt(controller, lambda: controller.answer_password("pb", SAVE_RUN))

    controller.start()

    assert [state for _name, state in states(controller)] == ["done"]
    assert _book(program_dir) is None  # the global book is untouched


def test_entry_runs_again_once_the_prompt_is_answered(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "typed"})
    controller = Controller()
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    seen = []

    def answer():
        controller.answer_password("typed")
        seen.append((entry.state, controller.prompt))

    _on_prompt(controller, answer)
    controller.start()

    assert seen == [(EntryState.RUNNING, None)]


def test_typed_password_is_saved_where_the_answer_says(locked, program_dir, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"x.7z": "px", "y.7z": "py"})
    controller = Controller()
    controller.add_paths([str(mods)])
    _on_prompt(
        controller,
        lambda: controller.answer_password("px", "folder"),
        lambda: controller.answer_password("py"),  # the default again
    )

    controller.start()

    assert states(controller) == [("mods", "done")]
    assert _book(mods) == "px\n"
    assert _book(program_dir) == "py\n"


def test_wrong_typed_password_asks_again(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "right"})
    controller = Controller()
    controller.add_paths([str(mods)])
    asked = _on_prompt(
        controller,
        lambda: controller.answer_password("wrong"),
        lambda: controller.answer_password("right"),
    )

    controller.start()

    assert len(asked) == 2
    assert locked["tried"]["pack.7z"] == ["", "wrong", "right"]
    assert states(controller) == [("mods", "done")]


@pytest.mark.parametrize("answer", ["skip_password", "close_prompt"])
def test_skipping_or_closing_leaves_the_archive_unresolved(locked, tmp_path, answer):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "secret"})
    controller = Controller()
    controller.add_paths([str(mods)])
    asked = _on_prompt(controller, getattr(controller, answer))

    controller.start()

    assert len(asked) == 1
    assert locked["tried"]["pack.7z"] == [""]
    assert states(controller) == [("mods", "done_unresolved")]
    assert (mods / "pack.7z").exists()


def test_skip_all_holds_for_the_rest_of_the_batch_only(locked, tmp_path):
    a = _locked_root(locked, tmp_path, "a", {"a1.7z": "p", "a2.7z": "p"})
    b = _locked_root(locked, tmp_path, "b", {"b.7z": "p"})
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    asked = _on_prompt(
        controller,
        controller.skip_all_passwords,
        lambda: controller.answer_password("p"),
    )

    controller.start()

    # One question for the whole batch, although the engine forgets the
    # choice at the end of each root.
    assert [prompt.archive for prompt, _state in asked] == ["a1.7z"]
    assert states(controller) == [("a", "done_unresolved"), ("b", "done_unresolved")]
    assert locked["tried"] == {"a1.7z": [""], "a2.7z": [""], "b.7z": [""]}

    c = _locked_root(locked, tmp_path, "c", {"c.7z": "p"})
    controller.add_paths([str(c)])
    controller.start()

    assert [prompt.archive for prompt, _state in asked] == ["a1.7z", "c.7z"]
    assert states(controller)[-1] == ("c", "done")


def test_typed_password_is_not_kept_by_the_controller(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "s3cret-typed"})
    controller = Controller()
    controller.add_paths([str(mods)])
    slots = []
    real_apply = controller.apply

    def apply(update):
        if isinstance(update, up.PromptAsked):
            slots.append(update.slot)
        real_apply(update)

    controller._threads.deliver = apply
    _on_prompt(controller, lambda: controller.answer_password("s3cret-typed"))

    controller.start()

    assert states(controller) == [("mods", "done")]
    (entry,) = controller.entries
    assert "s3cret-typed" not in repr(entry)
    assert "s3cret-typed" not in repr(vars(controller))
    assert slots[0].take() is None  # dropped when the worker took it


def test_answer_of_the_wrong_kind_is_refused(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "typed"})
    controller = Controller()
    controller.add_paths([str(mods)])
    seen = []

    def answer():
        seen.append(controller.answer_recovery(True))
        seen.append(controller.prompt is not None)
        seen.append(controller.skip_password())

    _on_prompt(controller, answer)
    controller.start()

    assert seen == [False, True, True]
    assert controller.skip_password() is False  # nothing is open


# ------------------------------
# The interrupted-run prompt
# ------------------------------


def _pending_renames(root, count):
    history = RenameHistory(str(root))
    pairs = []
    for index in range(count):
        renamed = root / f"left{index:02}.7z.001"
        original = root / f"left{index:02}.bin"
        renamed.write_bytes(b"data")
        history.record(str(original), str(renamed))
        pairs.append((renamed, original))
    return pairs


def test_pending_renames_are_listed_and_keeping_is_an_answer(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    pairs = _pending_renames(mods, 3)
    controller = Controller()
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    asked = _on_prompt(controller, lambda: controller.answer_recovery(False))

    controller.start()

    assert asked == [
        (
            RecoveryPrompt(
                entry_id=entry.id,
                root=str(mods),
                restored=0,
                restored_text="",
                total=3,
                pending_text="A previous run left 3 rename(s):",
                renames=(
                    ("left00.7z.001", "left00.bin"),
                    ("left01.7z.001", "left01.bin"),
                    ("left02.7z.001", "left02.bin"),
                ),
                rename_lines=(
                    "left00.7z.001 → left00.bin",
                    "left01.7z.001 → left01.bin",
                    "left02.7z.001 → left02.bin",
                ),
                more=0,
                more_text="",
                other_root="",
                other_root_text="",
                question="Revert these renames before starting?",
            ),
            EntryState.NEEDS_ANSWER,
        )
    ]
    assert all(renamed.exists() for renamed, _original in pairs)
    # Extraction continued after the answer.
    assert "mods.7z" in fake_7z["extracted"]
    assert entry.state is not EntryState.NEEDS_ANSWER and controller.prompt is None


def test_reverting_is_the_other_answer(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    ((renamed, original),) = _pending_renames(mods, 1)
    controller = Controller()
    controller.add_paths([str(mods)])
    _on_prompt(controller, lambda: controller.answer_recovery(True))

    controller.start()

    assert original.exists() and not renamed.exists()
    assert "mods.7z" in fake_7z["extracted"]
    assert not (mods / HISTORY_FILENAME).exists()


def test_closing_the_interrupted_run_prompt_keeps_the_names(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    ((renamed, original),) = _pending_renames(mods, 1)
    controller = Controller()
    controller.add_paths([str(mods)])
    _on_prompt(controller, controller.close_prompt)

    controller.start()

    assert renamed.exists() and not original.exists()
    assert "mods.7z" in fake_7z["extracted"]


def test_long_list_shows_ten_renames_and_counts_the_rest(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    _pending_renames(mods, 12)
    stranded = mods / "temp.deepunzip-old" / ".assemble" / "1" / "X.7z.002"
    stranded.parent.mkdir(parents=True)
    stranded.write_bytes(b"volume")
    (mods / "src").mkdir()
    history = RenameHistory.load_pending(str(mods))
    history.record(str(mods / "src" / "X.7z.002"), str(stranded), kind="relocation")
    controller = Controller()
    controller.add_paths([str(mods)])
    asked = _on_prompt(controller, controller.close_prompt)

    controller.start()

    ((prompt, _state),) = asked
    assert prompt.total == 12 and len(prompt.renames) == 10
    assert (prompt.more, prompt.more_text) == (2, "… and 2 more")
    assert prompt.restored == 1
    assert prompt.restored_text == (
        "Restored 1 source volume(s) moved by an interrupted run"
    )
    assert (prompt.other_root, prompt.other_root_text) == ("", "")


def test_prompt_says_when_the_renames_were_recorded_for_another_folder(
    fake_7z, tmp_path
):
    old = make_root(fake_7z, tmp_path, "old")
    _pending_renames(old, 1)
    new = tmp_path / "new"
    os.rename(old, new)  # the folder was renamed since the interrupted run
    controller = Controller()
    controller.add_paths([str(new)])
    asked = _on_prompt(controller, controller.close_prompt)

    controller.start()

    ((prompt, _state),) = asked
    assert prompt.root == str(new)
    assert prompt.other_root == str(old)
    assert prompt.other_root_text == (
        f"These were recorded for another input folder: {old}"
    )


# ------------------------------
# Cancel and closing the window while a prompt is open
# ------------------------------


def test_cancel_answers_an_open_password_prompt_with_skip(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "secret"})
    other = _locked_root(locked, tmp_path, "other", {"o.7z": "secret"})
    controller = Controller()
    controller.add_paths([str(mods), str(other)])
    asked = _on_prompt(controller, controller.cancel)

    controller.start()

    assert len(asked) == 1 and controller.prompt is None
    assert locked["tried"] == {"pack.7z": [""]}  # the default was not tried
    assert states(controller) == [("mods", "cancelled"), ("other", "waiting")]
    assert controller.batch_view().state is BatchState.IDLE
    assert os.listdir(mods) == ["pack.7z"]  # finished in order


def test_cancel_answers_an_open_interrupted_run_prompt_with_keep(fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    ((renamed, original),) = _pending_renames(mods, 1)
    controller = Controller()
    controller.add_paths([str(mods)])
    _on_prompt(controller, controller.cancel)

    controller.start()

    assert renamed.exists() and not original.exists()
    assert fake_7z["extracted"] == []
    assert states(controller) == [("mods", "cancelled")]


def test_question_that_arrives_after_a_cancel_is_not_shown(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "secret"})
    controller = Controller()
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    slot = AnswerSlot()
    seen = []

    def late_question():
        # The worker posted its question just before Cancel was pressed.
        controller.cancel()
        prompt = PasswordPrompt(entry.id, str(mods), "pack.7z", "?")
        controller.apply(up.PromptAsked(entry.id, prompt, slot))
        seen.append((controller.prompt, slot.answered, entry.state))

    when(controller, lambda: entry.state is EntryState.RUNNING, late_question)
    controller.start()

    assert seen == [(None, True, EntryState.RUNNING)]
    assert slot.take() is None  # the default: skip


def test_closing_the_window_cancels_and_says_when_it_is_safe_to_exit(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "secret"})
    controller = Controller()
    controller.add_paths([str(mods)])
    kinds = []
    controller.subscribe(lambda change: kinds.append(change.kind))
    seen = {}

    def close_window():
        seen["needs_confirmation"] = not controller.batch_view().safe_to_exit
        seen["exit_now"] = controller.request_exit()
        seen["prompt"] = controller.prompt
        seen["safe"] = controller.batch_view().safe_to_exit

    _on_prompt(controller, close_window)
    controller.start()

    # Not yet: the running entry is finished in order first.
    assert seen == {
        "needs_confirmation": True,
        "exit_now": False,
        "prompt": None,
        "safe": False,
    }
    assert kinds[-2:] == ["batch", "exit"]
    assert controller.batch_view().safe_to_exit is True
    assert states(controller) == [("mods", "cancelled")]
    assert os.listdir(mods) == ["pack.7z"]  # no work directory is left


def test_closing_the_window_without_a_batch_can_exit_at_once(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    kinds = []
    controller.subscribe(lambda change: kinds.append(change.kind))

    assert controller.request_exit() is True
    assert kinds == []
    assert entry_of(controller, a).state is EntryState.WAITING
