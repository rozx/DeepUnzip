"""The Rename rules page without a toolkit: the working copy, its order, its
problems, saving, restoring, trying a file, and leaving with unsaved edits.

The editor runs "try a file" inline here, so every test is plain calls. The
autouse `program_dir` fixture (conftest.py) is the program folder: no test
reads or writes a rules file of the developer's own.
"""

import ast
import json
from pathlib import Path

import pytest

import test_main
from deepunzip.gui import rule_editor
from deepunzip.gui.controller import Controller
from deepunzip.gui.rule_editor import RuleEditor
from deepunzip.modules import cloak_rule_store as store
from deepunzip.modules import events as ev
from deepunzip.modules import i18n, utils

from gui_support import entry_of, make_root, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

SEVEN_ZIP_CONTENT = b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32
BUILT_IN_ORDER = [
    "cloaked_7z_multipart",
    "cloaked_rar_multipart",
    "cloaked_zip_multipart",
    "cloaked_multipart_ext_digits_with_suffix",
    "cloaked_multipart_with_disguise",
    "cloaked_extensionless_with_disguise",
    "generic_cloaked_multipart",
    "cloaked_extensionless_direct_digits",
]


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


@pytest.fixture
def recycled(monkeypatch):
    """The recycle bin: what was moved there (never the real one)."""
    moved = []

    def recycle(path):
        moved.append(Path(path))
        Path(path).unlink()

    monkeypatch.setattr(store, "send2trash", recycle)
    return moved


def _rule(**changes):
    """A valid rule the built-in set does not have: `trip.boxed` -> `trip.7z`."""
    rule = {
        "name": "boxed",
        "filename_pattern": r"^(.+)\.boxed$",
        "ext_pattern": "",
        "priority": 50,
        "matching_type": "filename",
        "type": "7z",
        "enabled": True,
    }
    rule.update(changes)
    return rule


def _user_file(program_dir) -> Path:
    return program_dir / "cloaked_file_rules.json"


def _saved_rules(program_dir):
    return json.loads(_user_file(program_dir).read_text(encoding="utf-8"))["rules"]


def _names(editor):
    return [row.name for row in editor.view().rows]


def _row(editor, name):
    return next(row for row in editor.view().rows if row.name == name)


def _select(editor, name):
    editor.select(_row(editor, name).id)
    return editor.view().form


def _other_built_ins(monkeypatch, tmp_path):
    """Swap the built-in rules for another set, as an upgrade would."""
    newer = tmp_path / "newer_built_in_rules.json"
    rules = store.builtin_rules() + [_rule(name="added_by_an_upgrade")]
    newer.write_text(json.dumps({"rules": rules}), encoding="utf-8")
    monkeypatch.setattr(store, "builtin_rules_path", lambda: str(newer))


# ------------------------------
# The module
# ------------------------------


def test_the_editor_imports_no_graphical_toolkit():
    tree = ast.parse(Path(rule_editor.__file__).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")

    toolkits = ("PySide6", "PyQt5", "PyQt6", "shiboken6", "threading")
    assert [name for name in imported if name.split(".")[0] in toolkits] == []


# ------------------------------
# 1.1 The list
# ------------------------------


def test_built_in_rules_are_listed_by_priority_then_file_order(program_dir):
    editor = RuleEditor()

    view = editor.view()

    assert [row.name for row in view.rows] == BUILT_IN_ORDER
    assert view.source_text == "The built-in rules are in effect."
    assert view.file_problem == "" and view.builtin_changed_text == ""
    first = view.rows[0]
    assert (first.type, first.priority, first.enabled) == ("7z", "100", True)
    assert first.detail == "7z · priority 100"
    assert first.selected and not first.invalid
    assert [row.selected for row in view.rows[1:]] == [False] * 7
    assert view.form is not None and view.form.name.value == "cloaked_7z_multipart"
    assert not view.dirty and not view.can_save
    assert "from now on" in view.applies_text


def test_user_rules_file_in_effect_is_named(program_dir):
    store.save(
        [_rule(), _rule(name="later", priority=50), _rule(name="top", priority=70)]
    )

    view = RuleEditor().view()

    assert [row.name for row in view.rows] == ["top", "boxed", "later"]
    assert view.source_text == (
        f"Your rules file is in effect: {_user_file(program_dir)}"
    )
    assert not view.can_save  # nothing to save


def test_changing_the_priority_is_the_way_to_change_the_order(program_dir):
    editor = RuleEditor()
    generic = _row(editor, "generic_cloaked_multipart")

    editor.set_field(generic.id, "priority", "97")

    assert _names(editor)[3] == "generic_cloaked_multipart"
    assert _row(editor, "generic_cloaked_multipart").priority == "97"
    # The selection stays with the rule that was selected.
    assert editor.view().form.name.value == "cloaked_7z_multipart"


def test_selecting_a_rule_shows_its_fields(program_dir):
    editor = RuleEditor()

    form = _select(editor, "cloaked_rar_multipart")

    assert form.name.value == "cloaked_rar_multipart"
    assert form.priority.value == "100" and form.type.value == "rar"
    assert form.filename_pattern.value == r"^(.+)\.rar.+$"
    assert form.ext_pattern.value == r"^(r\d{2})$"
    assert form.enabled is True
    assert [(choice.value, choice.selected) for choice in form.matching_choices] == [
        ("both", True),
        ("filename", False),
        ("ext", False),
    ]
    assert _row(editor, "cloaked_rar_multipart").selected
    assert not editor.view().dirty  # selecting is not an edit


# ------------------------------
# 1.2 The working copy
# ------------------------------


def test_edits_change_only_the_working_copy(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "filename_pattern", r"^(.+)\.7z_.+$")
    editor.set_enabled(form.id, False)
    editor.set_matching_type(form.id, "filename")

    view = editor.view()
    assert view.dirty and view.can_save
    assert view.form.filename_pattern.value == r"^(.+)\.7z_.+$"
    assert view.form.enabled is False and view.rows[0].enabled is False
    assert not _user_file(program_dir).exists()
    assert store.load_active().rules == store.builtin_rules()


def test_an_edit_taken_back_leaves_nothing_to_save(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "type", "zip")
    assert editor.view().dirty
    editor.set_field(form.id, "type", "7z")

    assert not editor.view().dirty and not editor.view().can_save


def test_fields_the_editor_does_not_know_survive_a_save(program_dir):
    document = {
        "rules": [_rule(note="from a newer version", tags=["a", "b"])],
        "written_by": "something newer",
    }
    _user_file(program_dir).write_text(json.dumps(document), encoding="utf-8")
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "name", "renamed")
    editor.set_field(form.id, "priority", "60")
    assert editor.save() is True

    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))
    assert saved["written_by"] == "something newer"
    assert saved["rules"] == [
        _rule(
            name="renamed",
            priority=60,
            note="from a newer version",
            tags=["a", "b"],
        )
    ]


def test_a_rule_without_the_enabled_key_is_shown_as_enabled(program_dir):
    rule = _rule()
    del rule["enabled"]
    store.save([rule])
    editor = RuleEditor()

    assert editor.view().form.enabled is True and not editor.view().dirty

    editor.set_enabled(editor.view().form.id, False)
    assert editor.save() is True
    assert _saved_rules(program_dir) == [_rule(enabled=False)]


# ------------------------------
# 1.3 Create and delete
# ------------------------------


def test_new_rule_is_valid_switched_off_and_named_like_no_other(program_dir):
    editor = RuleEditor()

    first = editor.new_rule()
    second = editor.new_rule()

    view = editor.view()
    assert len(view.rows) == 10
    names = {row.id: row.name for row in view.rows}
    assert names[first] == "new_rule" and names[second] == "new_rule_2"
    assert view.form.id == second  # the new rule is selected
    assert view.form.enabled is False
    assert view.form.matching_type.value == "both"
    assert not any(row.invalid for row in view.rows)
    assert view.dirty and view.can_save
    assert store.validate(editor.rules()) == []
    # Tried before every other rule once it is switched on.
    assert [row.id for row in view.rows[:2]] == [second, first]


def test_new_rule_in_an_empty_list(program_dir):
    store.save([])
    editor = RuleEditor()
    assert editor.view().rows == () and editor.view().form is None
    assert not editor.view().can_delete

    editor.new_rule()

    (row,) = editor.view().rows
    assert (row.name, row.priority, row.enabled) == ("new_rule", "100", False)


def test_delete_removes_the_rule_and_selects_its_neighbour(program_dir):
    editor = RuleEditor()
    rar = _row(editor, "cloaked_rar_multipart")
    editor.select(rar.id)
    assert editor.view().can_delete

    editor.delete(rar.id)

    view = editor.view()
    assert len(view.rows) == 7 and "cloaked_rar_multipart" not in _names(editor)
    assert view.form.name.value == "cloaked_zip_multipart"
    assert view.dirty

    # A rule that is not the selected one goes without moving the selection.
    editor.delete(view.rows[0].id)
    assert editor.view().form.name.value == "cloaked_zip_multipart"
    # The last rule's place is taken by the one before it.
    last = editor.view().rows[-1]
    editor.select(last.id)
    editor.delete(last.id)
    assert len(editor.view().rows) == 5
    assert editor.view().form.name.value == editor.view().rows[-1].name


def test_deleted_rule_is_not_in_the_saved_file(program_dir):
    editor = RuleEditor()
    editor.delete(_row(editor, "generic_cloaked_multipart").id)

    assert editor.save() is True

    saved = [rule["name"] for rule in _saved_rules(program_dir)]
    assert len(saved) == 7 and "generic_cloaked_multipart" not in saved


# ------------------------------
# 1.4 Validation
# ------------------------------


def test_pattern_that_does_not_compile_is_shown_at_its_field(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "filename_pattern", "^(.+")

    view = editor.view()
    (problem,) = view.form.filename_pattern.problems
    assert "filename_pattern is not a valid regular expression" in problem
    assert "missing )" in problem  # the regular-expression error
    assert view.form.ext_pattern.problems == ()
    assert view.form.name.problems == ()
    assert view.rows[0].invalid and not any(row.invalid for row in view.rows[1:])
    assert not view.can_save
    assert view.problem_text == "1 rule has a problem. Fix it to save."


def test_each_problem_is_shown_at_its_field(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "name", "")
    editor.set_field(form.id, "priority", "high")
    editor.set_field(form.id, "type", "7z/../x")
    editor.set_field(form.id, "filename_pattern", "")
    form = editor.view().form

    assert form.name.problems == ("rule #1 has no name",)
    assert form.priority.problems == ("rule #1: priority must be a whole number",)
    assert form.priority.value == "high"
    assert form.type.problems == ("rule #1: type may only contain letters and digits",)
    assert form.filename_pattern.problems == (
        "rule #1: filename_pattern must not be empty for this matching type",
    )
    assert not editor.view().can_save


def test_pattern_without_a_group_and_empty_extension_pattern(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_field(form.id, "filename_pattern", r"^.+\.7z$")
    editor.set_matching_type(form.id, "ext")
    editor.set_field(form.id, "ext_pattern", "")
    form = editor.view().form

    # For `ext` the file name pattern needs no group; the extension pattern
    # must not be empty.
    assert form.filename_pattern.problems == ()
    assert len(form.ext_pattern.problems) == 1

    editor.set_matching_type(form.id, "both")
    form = editor.view().form
    assert "capturing group" in form.filename_pattern.problems[0]
    assert form.ext_pattern.problems == ()  # empty is allowed for `both`


def test_priority_is_a_whole_number_as_it_is_written(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    for text in ("", "1.5", "0x10", "true", " 7", "007", "+7"):
        editor.set_field(form.id, "priority", text)
        assert editor.view().form.priority.value == text
        assert editor.view().form.priority.problems != (), text
    # The row keeps the place its last whole number gave it.
    assert _names(editor)[0] == "cloaked_7z_multipart"

    editor.set_field(form.id, "priority", "-5")
    assert editor.view().form.priority.problems == ()
    assert editor.rules()[0]["priority"] == -5
    assert _names(editor)[-1] == "cloaked_7z_multipart"


def test_duplicate_name_marks_every_rule_that_has_it(program_dir):
    editor = RuleEditor()
    first = editor.view().form

    # The store reports the later rule; the one being edited is the earlier.
    editor.set_field(first.id, "name", "cloaked_zip_multipart")

    view = editor.view()
    assert view.form.name.problems == (
        "more than one rule is named cloaked_zip_multipart",
    )
    assert [row.invalid for row in view.rows[:3]] == [True, False, True]
    assert not view.can_save
    assert view.problem_text == "2 rules have problems. Fix them to save."
    other = _select(editor, "cloaked_rar_multipart")
    assert other.name.problems == ()


def test_fixing_the_problem_makes_saving_possible_again(program_dir):
    editor = RuleEditor()
    form = editor.view().form
    editor.set_field(form.id, "filename_pattern", "^(.+")
    assert not editor.view().can_save

    editor.set_field(form.id, "filename_pattern", "^(.+)$")

    view = editor.view()
    assert view.can_save and view.problem_text == ""
    assert not view.rows[0].invalid


# ------------------------------
# 1.5 Saving
# ------------------------------


def test_save_writes_the_whole_list(program_dir):
    editor = RuleEditor()
    editor.set_enabled(_row(editor, "generic_cloaked_multipart").id, False)

    assert editor.save() is True

    saved = _saved_rules(program_dir)
    assert len(saved) == 8
    assert [rule["enabled"] for rule in saved].count(False) == 1
    assert saved[-1]["name"] == "generic_cloaked_multipart"  # file order is kept
    assert saved[-1]["enabled"] is False
    view = editor.view()
    assert not view.dirty and not view.can_save and view.error == ""
    assert view.source_text.startswith("Your rules file is in effect")
    # The next folder that is started does not apply the rule.
    detector = store.create_detector()
    assert [r.enabled for r in detector.rules if r.name == saved[-1]["name"]] == [False]


def test_invalid_list_is_refused_and_keeps_the_working_copy(program_dir):
    editor = RuleEditor()
    form = editor.view().form
    editor.set_field(form.id, "filename_pattern", "^(.+")

    assert editor.save() is False

    view = editor.view()
    assert view.error.startswith("The rules were not saved: rule")
    assert view.form.filename_pattern.value == "^(.+" and view.dirty
    assert not _user_file(program_dir).exists()


def test_save_that_cannot_be_written_shows_the_error_and_keeps_the_copy(
    monkeypatch, program_dir
):
    editor = RuleEditor()
    form = editor.view().form
    editor.set_field(form.id, "type", "zip")

    def refuse(source, target):
        raise PermissionError(13, "Permission denied", str(target))

    replace = utils.os.replace
    monkeypatch.setattr(utils.os, "replace", refuse)
    assert editor.save() is False

    view = editor.view()
    assert view.error.startswith("Could not save the rules to")
    assert "Permission denied" in view.error
    assert view.dirty and view.can_save and view.form.type.value == "zip"
    assert not _user_file(program_dir).exists()

    # Not `monkeypatch.undo()`: that would also give back the real program folder.
    monkeypatch.setattr(utils.os, "replace", replace)
    assert editor.save() is True
    assert editor.view().error == ""


def test_save_with_nothing_to_save_writes_nothing(program_dir):
    editor = RuleEditor()

    assert editor.save() is False

    assert not _user_file(program_dir).exists() and editor.view().error == ""


# ------------------------------
# 1.6 A running root keeps its rules
# ------------------------------


def _root_with_a_disguise_inside(fake_7z, parent, name):
    """`<name>/<name>.7z` holds `pack.7z_x9`, which only the rule of
    `_x9_rule` restores (to `pack.7z`, which holds `final.txt`)."""
    root = make_root(fake_7z, parent, name, {f"{name}.7z": {"pack.7z_x9": "packed"}})
    fake_7z["contents"]["pack.7z"] = {"final.txt": "done"}
    return root


def _add_x9_rule(editor):
    new = editor.new_rule()
    editor.set_field(new, "name", "x9")
    editor.set_matching_type(new, "filename")
    editor.set_field(new, "filename_pattern", r"^(.+)\.7z_x9$")
    editor.set_enabled(new, True)
    return new


def test_root_started_before_a_save_keeps_its_rules_and_the_next_uses_the_new(
    fake_7z, tmp_path, program_dir
):
    a = _root_with_a_disguise_inside(fake_7z, tmp_path, "a")
    b = _root_with_a_disguise_inside(fake_7z, tmp_path, "b")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    editor = RuleEditor()
    _add_x9_rule(editor)
    saved_while = []

    def a_is_under_way():
        live = entry_of(controller, a).live
        return live is not None and live.round >= 1

    def save():
        saved_while.append(list(fake_7z["extracted"]))
        assert editor.save() is True

    when(controller, a_is_under_way, save)
    controller.start()

    assert saved_while == [[]]  # saved after `a` had started, before its archive
    assert fake_7z["extracted"] == ["a.7z", "b.7z", "pack.7z"]
    assert (a / "unzipped" / "pack.7z_x9").is_file()
    assert (b / "unzipped" / "pack" / "final.txt").is_file()
    assert entry_of(controller, a).messages == []


def test_unsaved_edits_do_not_reach_a_folder_that_is_started(
    fake_7z, tmp_path, program_dir
):
    a = _root_with_a_disguise_inside(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    editor = RuleEditor()
    _add_x9_rule(editor)
    assert editor.view().dirty

    controller.start()

    assert fake_7z["extracted"] == ["a.7z"]
    assert (a / "unzipped" / "pack.7z_x9").is_file()


# ------------------------------
# 1.7, 1.14 Restore
# ------------------------------


def test_restore_asks_then_removes_the_user_file_and_lists_the_built_ins(
    program_dir, recycled
):
    store.save([_rule()])
    editor = RuleEditor()
    assert editor.view().can_restore and editor.view().question is None

    editor.request_restore()

    question = editor.view().question
    assert question.kind == rule_editor.QUESTION_RESTORE
    assert question.title == "Restore the built-in rules?"
    assert "recycle bin" in question.text
    assert _user_file(program_dir).exists()  # nothing happened yet

    assert editor.confirm_restore() is True

    view = editor.view()
    assert view.question is None
    assert [row.name for row in view.rows] == BUILT_IN_ORDER
    assert view.source_text == "The built-in rules are in effect."
    assert recycled == [_user_file(program_dir)]
    assert not _user_file(program_dir).exists()
    assert not view.can_restore and not view.dirty


def test_restore_that_is_not_confirmed_changes_nothing(program_dir, recycled):
    store.save([_rule()])
    editor = RuleEditor()

    editor.request_restore()
    editor.close_question()

    assert editor.view().question is None and recycled == []
    assert _names(editor) == ["boxed"]


def test_restore_always_asks_for_the_recycle_bin(monkeypatch, program_dir):
    store.save([_rule()])
    asked = []

    def reset(use_recycle_bin=True):
        asked.append(use_recycle_bin)
        return store.ResetResult(True, True, store.user_rules_path())

    monkeypatch.setattr(store, "reset", reset)
    editor = RuleEditor()

    editor.request_restore()
    editor.confirm_restore()

    assert asked == [True]


def test_restore_that_cannot_remove_the_file_shows_the_error_and_keeps_the_list(
    monkeypatch, program_dir
):
    store.save([_rule()])
    editor = RuleEditor()
    editor.set_field(editor.view().form.id, "type", "zip")

    def fail(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(store, "send2trash", fail)
    editor.request_restore()
    assert editor.confirm_restore() is False

    view = editor.view()
    assert view.error.startswith("Could not remove the rules file")
    assert "Permission denied" in view.error
    assert view.question is None
    assert _names(editor) == ["boxed"] and view.form.type.value == "zip"
    assert _user_file(program_dir).exists()


def test_without_a_user_file_restore_only_takes_back_unsaved_edits(
    program_dir, recycled
):
    editor = RuleEditor()
    assert not editor.view().can_restore
    editor.request_restore()
    assert editor.view().question is None

    editor.delete(editor.view().form.id)
    assert editor.view().can_restore
    editor.request_restore()
    assert "recycle bin" not in editor.view().question.text
    assert editor.confirm_restore() is True

    assert _names(editor) == BUILT_IN_ORDER and recycled == []


# ------------------------------
# 1.8, 1.13 Try a file
# ------------------------------


def _snapshot(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_try_a_disguised_volume_names_the_rule_and_selects_it(program_dir, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    before = _snapshot(tmp_path)
    editor = RuleEditor()
    assert editor.view().trial.outcome == "" and not editor.view().trial.can_retry
    assert ".7z, .rar or .zip" in editor.view().trial.explanation

    editor.try_file(str(volume))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_RULE
    assert trial.headline == "Concert.7z.001删除 would be renamed to Concert.7z.001"
    assert trial.detail == (
        "The rule cloaked_multipart_ext_digits_with_suffix decides it."
    )
    assert trial.path == str(volume) and not trial.running and trial.can_retry
    assert editor.view().form.name.value == "cloaked_multipart_ext_digits_with_suffix"
    assert _snapshot(tmp_path) == before  # the file keeps its name


def test_try_a_name_only_the_repair_restores(program_dir, tmp_path):
    volume = tmp_path / "12.7z.0删02"
    volume.write_bytes(b"volume")
    editor = RuleEditor()
    selected = editor.view().form.id

    editor.try_file(str(volume))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_REPAIR
    assert trial.headline == "12.7z.0删02 would be renamed to 12.7z.002"
    assert trial.detail == "The built-in name repair decides it, not a rule."
    assert editor.view().form.id == selected
    assert _snapshot(tmp_path) == {"12.7z.0删02": b"volume"}


def test_try_an_ordinary_file(program_dir, tmp_path):
    video = tmp_path / "holiday.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    editor = RuleEditor()

    editor.try_file(str(video))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_UNCHANGED
    assert trial.headline == "holiday.mp4 would not be renamed."
    assert trial.detail == ""


def test_try_uses_the_working_copy_with_its_unsaved_rule(program_dir, tmp_path):
    boxed = tmp_path / "trip.boxed"
    boxed.write_bytes(SEVEN_ZIP_CONTENT)
    editor = RuleEditor()
    editor.try_file(str(boxed))
    assert editor.view().trial.outcome == rule_editor.OUTCOME_UNCHANGED

    new = editor.new_rule()
    editor.set_field(new, "name", "boxed")
    editor.set_matching_type(new, "filename")
    editor.set_field(new, "filename_pattern", r"^(.+)\.boxed$")
    editor.set_enabled(new, True)
    editor.select(editor.view().rows[-1].id)
    editor.try_again()

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_RULE
    assert trial.headline == "trip.boxed would be renamed to trip.7z"
    assert trial.detail == "The rule boxed decides it."
    assert editor.view().form.id == new
    assert not _user_file(program_dir).exists()
    assert _snapshot(tmp_path) == {"trip.boxed": SEVEN_ZIP_CONTENT}


def test_try_shows_the_problems_while_the_working_copy_is_not_valid(
    program_dir, tmp_path
):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    editor = RuleEditor()
    editor.set_field(editor.view().form.id, "filename_pattern", "^(.+")

    editor.try_file(str(volume))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_INVALID
    assert trial.headline == (
        "The rules have problems, so Concert.7z.001删除 was not tried:"
    )
    (problem,) = trial.problems
    assert "not a valid regular expression" in problem
    assert trial.can_retry


def test_an_edit_takes_the_answer_away_and_the_file_can_be_tried_again(
    program_dir, tmp_path
):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    editor = RuleEditor()
    editor.try_file(str(volume))
    decided = editor.view().form

    editor.set_enabled(decided.id, False)

    trial = editor.view().trial
    assert trial.outcome == "" and trial.headline == ""
    assert trial.path == str(volume) and trial.can_retry

    editor.try_again()
    again = editor.view().trial
    assert again.outcome == rule_editor.OUTCOME_REPAIR  # no other rule fits
    assert again.headline == "Concert.7z.001删除 would be renamed to Concert.7z.001"


def test_try_a_path_that_is_not_a_file(program_dir, tmp_path):
    editor = RuleEditor()

    editor.try_file(str(tmp_path / "gone.7z.001x"))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_FAILED
    assert trial.headline == f"Not a file: {tmp_path / 'gone.7z.001x'}"


def test_try_that_raises_is_an_answer_too(monkeypatch, program_dir, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")

    def explode(path, rules=None):
        raise OSError("cannot read")

    monkeypatch.setattr(store, "preview_file", explode)
    editor = RuleEditor()

    editor.try_file(str(volume))

    trial = editor.view().trial
    assert trial.outcome == rule_editor.OUTCOME_FAILED
    assert trial.headline == "Could not try Concert.7z.001删除: cannot read"


class _Held:
    """A background that runs a job only when the test says so."""

    def __init__(self):
        self.waiting = []

    def run(self, job, done):
        self.waiting.append((job, done))

    def finish(self, index=0):
        job, done = self.waiting.pop(index)
        done(job())


def test_try_runs_in_the_background_on_a_copy_of_the_rules(program_dir, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    held = _Held()
    editor = RuleEditor(background=held)
    changes = []
    editor.subscribe(lambda: changes.append(editor.view().trial.running))

    editor.try_file(str(volume))

    trial = editor.view().trial
    assert trial.running and trial.outcome == "" and not trial.can_retry
    assert trial.headline == "Trying Concert.7z.001删除 …"
    assert changes == [True]

    held.finish()
    assert editor.view().trial.outcome == rule_editor.OUTCOME_RULE
    assert changes == [True, False]


def test_answer_that_arrives_after_an_edit_or_another_file_is_dropped(
    program_dir, tmp_path
):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    video = tmp_path / "holiday.mp4"
    video.write_bytes(b"video")
    held = _Held()
    editor = RuleEditor(background=held)

    editor.try_file(str(volume))
    editor.try_file(str(video))
    held.finish(0)  # the answer for the volume: nobody waits for it any more
    assert editor.view().trial.running and editor.view().trial.outcome == ""
    held.finish(0)
    assert editor.view().trial.headline == "holiday.mp4 would not be renamed."

    editor.try_file(str(volume))
    editor.set_enabled(editor.view().form.id, False)  # the rules changed meanwhile
    held.finish(0)
    trial = editor.view().trial
    assert trial.outcome == "" and not trial.running and trial.can_retry


def test_try_while_an_entry_runs_adds_no_message_to_it(fake_7z, tmp_path, program_dir):
    a = make_root(fake_7z, tmp_path, "a")
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    controller = Controller()
    controller.add_paths([str(a)])
    editor = RuleEditor()
    outcomes = []

    def try_everything():
        editor.try_file(str(volume))
        outcomes.append(editor.view().trial.outcome)
        editor.set_field(editor.view().form.id, "filename_pattern", "^(.+")
        editor.try_again()
        outcomes.append(editor.view().trial.outcome)
        editor.save()
        editor.try_file(str(tmp_path / "missing"))

    when(controller, lambda: entry_of(controller, a).live is not None, try_everything)
    controller.start()

    assert outcomes == [rule_editor.OUTCOME_RULE, rule_editor.OUTCOME_INVALID]
    assert entry_of(controller, a).messages == []
    assert entry_of(controller, a).state.value == "done"


# ------------------------------
# 1.9 An invalid user file
# ------------------------------


def test_invalid_user_file_is_reported_and_left_alone(program_dir, tmp_path):
    broken = b"{not json"
    _user_file(program_dir).write_bytes(broken)
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")

    editor = RuleEditor()

    view = editor.view()
    assert [row.name for row in view.rows] == BUILT_IN_ORDER
    assert view.source_text == "The built-in rules are in effect."
    assert view.file_problem.startswith(
        f"Your rules file {_user_file(program_dir)} is not valid and is not used: "
        "the file is not valid JSON"
    )
    assert "until you save or restore" in view.file_problem
    assert view.can_restore and view.can_save and not view.dirty

    editor.set_enabled(view.form.id, False)
    editor.try_file(str(volume))
    editor.request_restore()
    editor.close_question()
    assert _user_file(program_dir).read_bytes() == broken


def test_saving_replaces_an_invalid_user_file(program_dir):
    _user_file(program_dir).write_text('{"rules": [{"name": 1}]}', encoding="utf-8")
    editor = RuleEditor()

    assert editor.save() is True

    assert [rule["name"] for rule in _saved_rules(program_dir)] == [
        rule["name"] for rule in store.builtin_rules()
    ]
    view = editor.view()
    assert view.file_problem == "" and not view.can_save
    assert view.source_text.startswith("Your rules file is in effect")


def test_restoring_removes_an_invalid_user_file(program_dir, recycled):
    _user_file(program_dir).write_bytes(b"{not json")
    editor = RuleEditor()

    editor.request_restore()
    assert editor.confirm_restore() is True

    assert recycled == [_user_file(program_dir)]
    assert editor.view().file_problem == "" and not editor.view().can_restore


def test_unusable_built_in_rules_are_reported(monkeypatch, program_dir, tmp_path):
    monkeypatch.setattr(
        store, "builtin_rules_path", lambda: str(tmp_path / "missing.json")
    )

    view = RuleEditor().view()

    assert view.rows == () and view.form is None
    assert view.file_problem.startswith("The built-in rules could not be loaded: ")


# ------------------------------
# 1.10 Leaving with unsaved edits
# ------------------------------


def test_leaving_without_edits_asks_nothing(program_dir):
    editor = RuleEditor()
    editor.select(editor.view().rows[3].id)

    assert editor.request_leave() is True
    assert editor.view().question is None


def test_leaving_with_unsaved_edits_asks_and_save_saves(program_dir):
    editor = RuleEditor()
    editor.set_enabled(editor.view().form.id, False)

    assert editor.request_leave() is False

    question = editor.view().question
    assert question.kind == rule_editor.QUESTION_LEAVE and question.can_save
    assert question.title == "Save the changes to the rules?"

    assert editor.leave_save() is True
    assert editor.view().question is None and not editor.view().dirty
    assert _saved_rules(program_dir)[0]["enabled"] is False
    assert editor.request_leave() is True


def test_leaving_with_unsaved_edits_and_discard_takes_them_back(program_dir):
    editor = RuleEditor()
    editor.delete(editor.view().form.id)

    assert editor.request_leave() is False
    assert editor.leave_discard() is True

    view = editor.view()
    assert view.question is None and not view.dirty
    assert [row.name for row in view.rows] == BUILT_IN_ORDER
    assert not _user_file(program_dir).exists()


def test_staying_keeps_the_edits(program_dir):
    editor = RuleEditor()
    editor.set_field(editor.view().form.id, "type", "zip")

    editor.request_leave()
    editor.close_question()

    view = editor.view()
    assert view.question is None and view.dirty and view.form.type.value == "zip"


def test_leaving_with_edits_that_cannot_be_saved(monkeypatch, program_dir):
    editor = RuleEditor()
    editor.set_field(editor.view().form.id, "filename_pattern", "^(.+")

    assert editor.request_leave() is False
    question = editor.view().question
    assert not question.can_save and "problems" in question.text
    assert editor.leave_save() is False  # refused: the page is not left
    assert editor.view().dirty

    editor.set_field(editor.view().form.id, "filename_pattern", "^(.+)$")
    monkeypatch.setattr(
        utils.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("read-only"))
    )
    editor.request_leave()
    assert editor.leave_save() is False
    assert "read-only" in editor.view().error and editor.view().question is None


# ------------------------------
# 1.11 Field help and enabled fields
# ------------------------------


def test_fields_of_a_rule_that_matches_name_and_extension(program_dir):
    form = RuleEditor().view().form  # cloaked_7z_multipart: both

    assert form.filename_pattern.key == "filename_pattern"
    assert form.filename_pattern.label == "File name pattern"
    assert "the part before the last dot" in form.filename_pattern.help
    assert "the part after the last dot" in form.ext_pattern.help
    assert form.filename_pattern.enabled and form.ext_pattern.enabled
    assert form.name.label == "Name" and form.name.key == "name"
    assert form.priority.help and form.type.help


def test_fields_of_a_rule_for_names_without_an_extension(program_dir):
    editor = RuleEditor()

    form = _select(editor, "cloaked_extensionless_direct_digits")  # both, ""

    assert "the whole file name" in form.filename_pattern.help
    assert "without a dot" in form.filename_pattern.help
    assert "Empty" in form.ext_pattern.help
    # Empty means something here, so the field stays open.
    assert form.filename_pattern.enabled and form.ext_pattern.enabled


def test_fields_of_a_rule_that_matches_the_whole_name(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_matching_type(form.id, "filename")
    form = editor.view().form

    assert form.matching_type.value == "filename"
    assert [choice.selected for choice in form.matching_choices] == [
        False,
        True,
        False,
    ]
    assert "the whole file name" in form.filename_pattern.help
    assert form.filename_pattern.enabled
    assert not form.ext_pattern.enabled
    assert form.ext_pattern.help == "Not used with this way of matching."
    assert form.ext_pattern.value == r"^(\d{3})$"  # kept, not dropped


def test_fields_of_a_rule_that_matches_the_extension_only(program_dir):
    editor = RuleEditor()
    form = editor.view().form

    editor.set_matching_type(form.id, "ext")
    form = editor.view().form

    assert not form.filename_pattern.enabled and form.ext_pattern.enabled
    assert form.filename_pattern.help == "Not used with this way of matching."
    assert "the part after the last dot" in form.ext_pattern.help


def test_unused_field_with_a_problem_stays_open_so_it_can_be_fixed(program_dir):
    editor = RuleEditor()
    form = editor.view().form
    editor.set_field(form.id, "ext_pattern", "(")

    editor.set_matching_type(form.id, "filename")

    form = editor.view().form
    assert form.ext_pattern.problems != () and form.ext_pattern.enabled
    assert not editor.view().can_save


@pytest.mark.parametrize("language", ["en", "zh", "zh-TW", "ja", "ko"])
def test_every_text_of_the_form_is_in_the_catalog(program_dir, language):
    i18n.set_language(language)
    editor = RuleEditor()
    form = editor.view().form
    texts = [editor.view().applies_text, editor.view().trial.explanation]

    for matching_type, ext_pattern in (
        ("both", r"^(\d{3})$"),
        ("both", ""),
        ("filename", ""),
        ("ext", r"^(\d{3})$"),
    ):
        editor.set_matching_type(form.id, matching_type)
        editor.set_field(form.id, "ext_pattern", ext_pattern)
        shown = editor.view().form
        fields = (
            shown.name,
            shown.priority,
            shown.type,
            shown.matching_type,
            shown.filename_pattern,
            shown.ext_pattern,
        )
        texts += [field.label for field in fields]
        texts += [field.help for field in fields if field is not shown.matching_type]
        texts += [choice.label for choice in shown.matching_choices]
        texts += [shown.hint, editor.view().rows[0].detail]

    # A key that is not in the catalog is shown as the key itself.
    assert not any(text.startswith("gui.") for text in texts)
    assert len([text for text in texts if text]) >= 50


# ------------------------------
# 1.12 The built-in rules changed
# ------------------------------


def test_note_when_the_built_in_rules_changed_and_saving_removes_it(
    monkeypatch, program_dir, tmp_path
):
    store.save([_rule()])
    _other_built_ins(monkeypatch, tmp_path)

    editor = RuleEditor()

    view = editor.view()
    assert view.builtin_changed_text.startswith(
        "The built-in rules have changed since this list was saved."
    )
    assert _names(editor) == ["boxed"]
    assert view.can_save and not view.dirty  # "keep the list" is a save
    assert view.can_restore

    assert editor.save() is True

    assert editor.view().builtin_changed_text == ""
    assert not editor.view().can_save
    assert store.state() == store.STATE_CURRENT


def test_no_note_for_a_current_or_hand_written_file(monkeypatch, program_dir, tmp_path):
    _user_file(program_dir).write_text(
        json.dumps({"rules": [_rule()]}), encoding="utf-8"
    )
    _other_built_ins(monkeypatch, tmp_path)

    assert RuleEditor().view().builtin_changed_text == ""


# ------------------------------
# 1.15 The broad-rule hint
# ------------------------------


def test_hint_for_an_enabled_rule_whose_patterns_name_no_archive_type(program_dir):
    editor = RuleEditor()

    assert _select(editor, "cloaked_7z_multipart").hint == ""
    assert _select(editor, "cloaked_multipart_with_disguise").hint == ""
    broad = _select(editor, "generic_cloaked_multipart")
    assert "files that come out of archives" in broad.hint
    assert "not undone" in broad.hint
    # A hint, not a problem.
    assert not _row(editor, "generic_cloaked_multipart").invalid
    assert editor.view().problem_text == ""

    editor.set_enabled(broad.id, False)
    assert editor.view().form.hint == ""
    editor.set_enabled(broad.id, True)
    editor.set_field(broad.id, "filename_pattern", r"^(.+)\.RAR_.+$")
    assert editor.view().form.hint == ""


def test_hint_looks_only_at_the_patterns_the_matching_type_uses(program_dir):
    editor = RuleEditor()
    form = editor.view().form  # ^(.+)\.7z.+$ and ^(\d{3})$

    editor.set_matching_type(form.id, "ext")

    assert editor.view().form.hint != ""


# ------------------------------
# What changed on disk meanwhile
# ------------------------------


def test_page_that_is_shown_again_reads_the_file_unless_edits_are_open(program_dir):
    editor = RuleEditor()
    store.save([_rule()])

    editor.shown()
    assert _names(editor) == ["boxed"]

    editor.set_field(editor.view().form.id, "type", "zip")
    _user_file(program_dir).unlink()
    editor.shown()
    assert _names(editor) == ["boxed"] and editor.view().form.type.value == "zip"


def test_listeners_hear_of_every_change(program_dir):
    editor = RuleEditor()
    heard = []
    editor.subscribe(lambda: heard.append(len(editor.view().rows)))

    editor.new_rule()
    editor.delete(editor.view().form.id)
    editor.select(editor.view().rows[2].id)

    assert heard == [9, 8, 8]
