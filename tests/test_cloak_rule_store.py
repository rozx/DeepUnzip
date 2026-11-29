"""The rule store: built-in rules, the user rules file in the program folder,
and save / reset / state / test-a-file.

The autouse `program_dir` fixture (conftest.py) is the program folder, so no
test reads a rules file of the developer's own.
"""

import builtins
import json
import os
from pathlib import Path

import pytest

import deepunzip.main as main
from deepunzip.modules import cloak_rule_store as store
from deepunzip.modules import const, events, file_utils
from deepunzip.modules import utils

SEVEN_ZIP_CONTENT = b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32
BUILT_IN_FILE = (
    Path(__file__).resolve().parents[1]
    / "deepunzip"
    / "config"
    / "cloaked_file_rules.json"
)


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


def _without(key):
    rule = _rule()
    del rule[key]
    return rule


def _built_in_rules():
    return json.loads(BUILT_IN_FILE.read_text(encoding="utf-8"))["rules"]


def _user_file(program_dir) -> Path:
    return program_dir / "cloaked_file_rules.json"


def _write_user(program_dir, document, encoding="utf-8") -> Path:
    path = _user_file(program_dir)
    text = document if isinstance(document, str) else json.dumps(document)
    path.write_text(text, encoding=encoding)
    return path


def _names(detector):
    return [rule.name for rule in detector.rules]


@pytest.fixture
def notices():
    """Everything written to the output of a running extraction."""
    seen = []
    events.set_sink(seen.append)
    yield seen
    events.set_sink(None)


@pytest.fixture
def extract(monkeypatch, notices):
    """Run `extract_files` without 7-Zip and return the notices of the call."""
    monkeypatch.setattr(main.archive_utils, "resolve_seven_zip_path", lambda *a: "7z")
    monkeypatch.setattr(
        main.archive_utils, "is_valid_archive", lambda *args, **kwargs: False
    )

    def run(*roots):
        del notices[:]
        main.extract_files([str(root) for root in roots], interactive=False)
        return [event for event in notices if isinstance(event, events.Notice)]

    return run


def _roots(tmp_path, count=2):
    roots = [tmp_path / f"root{index}" for index in range(count)]
    for root in roots:
        root.mkdir()
    return roots


# ---------- where the active rules come from ----------


def test_user_rules_file_is_in_the_program_folder(program_dir):
    assert Path(store.user_rules_path()) == _user_file(program_dir)
    assert store.USER_RULES_FILENAME == "cloaked_file_rules.json"


def test_no_user_file_means_the_built_in_rules(program_dir):
    active = store.load_active()

    assert active.source == store.SOURCE_BUILTIN
    assert active.rules == _built_in_rules()
    assert active.problem is None and not active.builtin_changed
    assert store.state() == store.STATE_NO_USER_FILE
    assert sorted(_names(store.create_detector())) == sorted(
        rule["name"] for rule in _built_in_rules()
    )
    assert not _user_file(program_dir).exists()  # looking creates nothing


def test_built_in_rules_are_a_copy(program_dir):
    store.builtin_rules()[0]["name"] = "changed"
    assert store.builtin_rules() == _built_in_rules()


def test_valid_user_file_replaces_the_built_in_rules(program_dir, tmp_path):
    _write_user(program_dir, {"rules": [_rule()]})
    boxed = tmp_path / "trip.boxed"
    boxed.write_bytes(SEVEN_ZIP_CONTENT)
    # Only the built-in rule for extensionless names would rename this one.
    built_in_only = tmp_path / "secret001"
    built_in_only.write_bytes(SEVEN_ZIP_CONTENT)

    active = store.load_active()
    detector = store.create_detector()

    assert active.source == store.SOURCE_USER and active.rules == [_rule()]
    assert _names(detector) == ["boxed"]
    assert Path(detector.detect_cloaked_file(str(boxed))).name == "trip.7z"
    assert detector.detect_cloaked_file(str(built_in_only)) is None


def test_empty_user_list_means_no_rule_and_the_name_repair_still_works(
    program_dir, tmp_path
):
    _write_user(program_dir, {"rules": []})
    built_in_only = tmp_path / "secret001"
    built_in_only.write_bytes(SEVEN_ZIP_CONTENT)
    stray = tmp_path / "12.7z.0删02"
    stray.write_bytes(b"volume")

    detector = store.create_detector()

    assert store.load_active().source == store.SOURCE_USER
    assert detector.rules == []
    assert detector.detect_cloaked_file(str(built_in_only)) is None
    assert Path(detector.detect_cloaked_file(str(stray))).name == "12.7z.002"


def test_user_file_with_a_byte_order_mark_loads(program_dir):
    _write_user(program_dir, {"rules": [_rule()]}, encoding="utf-8-sig")
    assert _user_file(program_dir).read_bytes().startswith(b"\xef\xbb\xbf")

    active = store.load_active()

    assert active.source == store.SOURCE_USER and active.problem is None
    assert active.rules == [_rule()]


def test_detector_can_be_built_from_rules_already_loaded(program_dir):
    _write_user(program_dir, {"rules": [_rule()]})
    active = store.load_active()
    _user_file(program_dir).unlink()

    assert _names(store.create_detector(active)) == ["boxed"]


# ---------- an invalid user file: built-in rules, one warning, file kept ----------

INVALID = {
    "not JSON": ("{not json", "not_json"),
    "not UTF-8": (b"\xff\xfe\x00rules", "unreadable"),
    "no rules list": ({"rule": []}, "no_rules_list"),
    "not an object": ([_rule()], "no_rules_list"),
    "missing name": ({"rules": [_without("name")]}, "name"),
    "empty name": ({"rules": [_rule(name="")]}, "name"),
    "duplicate name": ({"rules": [_rule(), _rule()]}, "duplicate_name"),
    "boolean priority": ({"rules": [_rule(priority=True)]}, "priority"),
    "non-integer priority": ({"rules": [_rule(priority=1.5)]}, "priority"),
    "unknown matching type": (
        {"rules": [_rule(matching_type="name")]},
        "matching_type",
    ),
    "type with a separator": ({"rules": [_rule(type="7z/../x")]}, "type"),
    "missing pattern key": ({"rules": [_without("ext_pattern")]}, "pattern_missing"),
    "pattern does not compile": (
        {"rules": [_rule(filename_pattern="^(.+")]},
        "pattern_invalid",
    ),
    "empty filename_pattern for both": (
        {"rules": [_rule(matching_type="both", filename_pattern="")]},
        "pattern_empty",
    ),
    "empty filename_pattern for filename": (
        {"rules": [_rule(filename_pattern="")]},
        "pattern_empty",
    ),
    "no capturing group": ({"rules": [_rule(filename_pattern="^.+$")]}, "no_group"),
    "empty ext_pattern for ext": (
        {"rules": [_rule(matching_type="ext", ext_pattern="")]},
        "pattern_empty",
    ),
    "enabled is not a boolean": ({"rules": [_rule(enabled="yes")]}, "enabled"),
}


def _write_invalid(program_dir, content) -> bytes:
    path = _user_file(program_dir)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        _write_user(program_dir, content)
    return path.read_bytes()


@pytest.mark.parametrize("case", INVALID)
def test_invalid_user_file_falls_back_to_the_built_in_rules(
    program_dir, tmp_path, extract, case
):
    content, code = INVALID[case]
    before = _write_invalid(program_dir, content)

    active = store.load_active()
    warnings = [e for e in extract(*_roots(tmp_path)) if e.level == "warning"]

    assert active.source == store.SOURCE_BUILTIN
    assert active.rules == _built_in_rules()
    assert active.problem is not None and active.problem.code == code
    assert store.state() == store.STATE_INVALID
    # One warning for the whole call, although it has two input roots.
    assert [event.key for event in warnings] == ["notice.rules_invalid"]
    assert Path(warnings[0].params["path"]) == _user_file(program_dir)
    assert warnings[0].params["problem"] == active.problem.message()
    assert _user_file(program_dir).read_bytes() == before


def test_unreadable_user_file_falls_back_to_the_built_in_rules(
    program_dir, tmp_path, extract
):
    _user_file(program_dir).mkdir()  # opening it fails on every platform

    active = store.load_active()
    warnings = [e for e in extract(*_roots(tmp_path)) if e.level == "warning"]

    assert active.source == store.SOURCE_BUILTIN
    assert active.rules == _built_in_rules()
    assert active.problem.code == "unreadable" and active.problem.detail
    assert [event.key for event in warnings] == ["notice.rules_invalid"]
    assert _user_file(program_dir).is_dir()


def test_warning_names_the_rule_and_the_pattern_problem(program_dir, tmp_path, extract):
    _write_user(program_dir, {"rules": [_rule(name="mine", filename_pattern="^(.+")]})

    (warning,) = [e for e in extract(*_roots(tmp_path, 1)) if e.level == "warning"]
    text = main.t(warning.key, **warning.params)

    assert "mine" in text and "filename_pattern" in text
    assert str(_user_file(program_dir)) in text


def test_run_completes_with_a_user_file_that_is_not_json(
    program_dir, tmp_path, extract
):
    _write_user(program_dir, "{not json")
    (root,) = _roots(tmp_path, 1)
    (root / "notes.txt").write_text("x", encoding="utf-8")

    extract(root)

    assert (root / "notes.txt").read_text(encoding="utf-8") == "x"


def test_valid_user_file_gives_no_warning(program_dir, tmp_path, extract):
    _write_user(program_dir, {"rules": [_rule()]})
    assert extract(*_roots(tmp_path)) == []


# ---------- save ----------


def test_save_writes_the_list_to_the_user_file(program_dir):
    result = store.save([_rule()])

    assert result.saved and not result.problems and result.error is None
    assert Path(result.path) == _user_file(program_dir)
    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))
    assert saved["rules"] == [_rule()]
    assert store.load_active().rules == [_rule()]
    assert _names(store.create_detector()) == ["boxed"]


def test_save_refuses_an_invalid_list_and_names_the_rule_and_the_reason(program_dir):
    result = store.save([_rule(), _rule(priority=1)])

    assert not result.saved and result.error is None
    assert [(p.code, p.rule) for p in result.problems] == [("duplicate_name", "boxed")]
    assert "boxed" in result.message()
    assert not _user_file(program_dir).exists()


def test_save_validates_before_it_writes(program_dir):
    store.save([_rule()])
    before = _user_file(program_dir).read_bytes()

    result = store.save([_rule(filename_pattern="^.+$")])

    assert not result.saved
    assert result.problems[0].code == "no_group"
    assert _user_file(program_dir).read_bytes() == before
    assert sorted(os.listdir(program_dir)) == ["cloaked_file_rules.json"]


def test_save_replaces_the_file_through_a_temporary_file(monkeypatch, program_dir):
    store.save([_rule()])
    replaced = []
    real_replace = os.replace

    def replace(src, dst):
        # The old list is still complete when the new one takes its place.
        old = json.loads(Path(dst).read_text(encoding="utf-8"))
        replaced.append((Path(src).name, Path(dst).name, old["rules"]))
        return real_replace(src, dst)

    monkeypatch.setattr(utils.os, "replace", replace)
    store.save([_rule(name="second")])

    [(staged, target, old)] = replaced
    assert staged.startswith(const.STAGING_PREFIX) and staged.endswith(".tmp")
    assert const.is_ignored_file(staged)
    assert (target, old) == ("cloaked_file_rules.json", [_rule()])
    assert store.load_active().rules == [_rule(name="second")]
    assert sorted(os.listdir(program_dir)) == ["cloaked_file_rules.json"]


def test_save_into_a_read_only_folder_is_an_error_and_keeps_the_active_rules(
    monkeypatch, program_dir
):
    store.save([_rule()])
    before = _user_file(program_dir).read_bytes()
    real_open = builtins.open

    def deny_writes(file, mode="r", *args, **kwargs):
        inside = isinstance(file, str) and Path(file).parent == program_dir
        if inside and any(flag in mode for flag in "wax"):
            raise PermissionError(13, "Permission denied", str(file))
        return real_open(file, mode, *args, **kwargs)

    real_os_open = os.open

    def deny_creates(file, flags, *args, **kwargs):
        if Path(file).parent == program_dir and flags & os.O_CREAT:
            raise PermissionError(13, "Permission denied", str(file))
        return real_os_open(file, flags, *args, **kwargs)

    from deepunzip.modules import utils

    real_create = utils._create_staging

    def deny_staging(directory, source):
        # On Windows the staging file is made with CreateFileW, not os.open.
        if Path(directory) == program_dir:
            raise PermissionError(13, "Permission denied", directory)
        return real_create(directory, source)

    monkeypatch.setattr(builtins, "open", deny_writes)
    monkeypatch.setattr(os, "open", deny_creates)
    monkeypatch.setattr(utils, "_create_staging", deny_staging)
    result = store.save([_rule(name="second")])

    assert not result.saved and not result.problems
    assert "Permission denied" in result.error
    assert str(_user_file(program_dir)) in result.message()
    assert _user_file(program_dir).read_bytes() == before
    assert store.load_active().rules == [_rule()]


def test_save_with_no_user_file_and_a_read_only_folder_keeps_the_built_ins(
    monkeypatch, program_dir
):
    def fail(src, dst):
        raise PermissionError(13, "Permission denied", str(dst))

    monkeypatch.setattr(utils.os, "replace", fail)
    result = store.save([_rule()])

    assert not result.saved and result.error
    assert os.listdir(program_dir) == []  # no half-written file is left
    assert store.load_active().source == store.SOURCE_BUILTIN


def test_unknown_keys_survive_load_and_save(program_dir):
    _write_user(
        program_dir,
        {
            "comment": "my rules",
            "rules": [_rule(note="found on a forum", tags=["a", "b"])],
            "editor": {"version": 3},
        },
    )

    loaded = store.load_active()
    assert loaded.source == store.SOURCE_USER and loaded.problem is None
    assert store.save(loaded.rules).saved

    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))
    assert saved["comment"] == "my rules" and saved["editor"] == {"version": 3}
    assert saved["rules"] == [_rule(note="found on a forum", tags=["a", "b"])]


def test_save_does_not_change_the_list_it_is_given(program_dir):
    rules = [_rule(note="mine")]
    store.save(rules)
    assert rules == [_rule(note="mine")]


def test_saved_file_is_readable_text_with_non_ascii_kept(program_dir):
    store.save([_rule(name="去掉后缀", filename_pattern=r"^(.+)\.7z删除$")])
    text = _user_file(program_dir).read_text(encoding="utf-8")
    assert "去掉后缀" in text and "删除" in text and text.endswith("\n")


# ---------- reset ----------


def test_reset_moves_the_user_file_to_the_recycle_bin(monkeypatch, program_dir):
    store.save([_rule()])
    recycled = []

    def recycle(path):
        recycled.append(Path(path))
        Path(path).unlink()

    monkeypatch.setattr(store, "send2trash", recycle)
    result = store.reset()

    assert result.ok and result.removed and result.error is None
    assert recycled == [_user_file(program_dir)]
    assert not _user_file(program_dir).exists()
    assert store.load_active().source == store.SOURCE_BUILTIN


def test_reset_can_remove_the_user_file_permanently(monkeypatch, program_dir):
    store.save([_rule()])
    monkeypatch.setattr(store, "send2trash", lambda path: pytest.fail("recycled"))

    result = store.reset(use_recycle_bin=False)

    assert result.ok and result.removed
    assert not _user_file(program_dir).exists()
    assert store.state() == store.STATE_NO_USER_FILE


@pytest.mark.parametrize("use_recycle_bin", [True, False])
def test_reset_that_cannot_remove_the_file_is_a_failure(
    monkeypatch, program_dir, use_recycle_bin
):
    store.save([_rule()])

    def fail(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(store, "send2trash", fail)
    monkeypatch.setattr(store.os, "remove", fail)
    result = store.reset(use_recycle_bin=use_recycle_bin)

    assert not result.ok and not result.removed
    assert "Permission denied" in result.error
    assert str(_user_file(program_dir)) in result.message()
    assert store.load_active().rules == [_rule()]  # the user rules stay in effect


def test_reset_without_a_user_file_succeeds_and_changes_nothing(
    monkeypatch, program_dir
):
    monkeypatch.setattr(store, "send2trash", lambda path: pytest.fail("recycled"))

    result = store.reset()

    assert result.ok and not result.removed and result.error is None
    assert os.listdir(program_dir) == []


# ---------- which built-in set a user file was derived from ----------


@pytest.fixture
def other_built_ins(monkeypatch, tmp_path):
    """Swap the built-in rules for another set, as an upgrade would."""

    def swap():
        newer = tmp_path / "newer_built_in_rules.json"
        rules = _built_in_rules() + [_rule(name="added_by_an_upgrade")]
        newer.write_text(json.dumps({"rules": rules}), encoding="utf-8")
        monkeypatch.setattr(store, "builtin_rules_path", lambda: str(newer))

    return swap


def test_saved_file_records_the_built_in_fingerprint(program_dir):
    store.save([_rule()])

    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))
    assert saved[store.BASED_ON_KEY] == store.builtin_fingerprint()
    assert len(store.builtin_fingerprint()) == 64


def test_fingerprint_ignores_how_the_built_in_file_is_written(monkeypatch, tmp_path):
    expected = store.builtin_fingerprint()
    rewritten = tmp_path / "rules.json"
    text = json.dumps({"rules": _built_in_rules()}, indent=4).replace("\n", "\r\n")
    rewritten.write_text("﻿" + text, encoding="utf-8")
    monkeypatch.setattr(store, "builtin_rules_path", lambda: str(rewritten))

    assert store.builtin_fingerprint() == expected


def test_state_tells_the_three_cases_apart(program_dir, other_built_ins):
    assert store.state() == store.STATE_NO_USER_FILE

    store.save([_rule()])
    assert store.state() == store.STATE_CURRENT
    assert not store.load_active().builtin_changed

    other_built_ins()
    active = store.load_active()
    assert store.state() == store.STATE_BUILTIN_CHANGED
    assert active.builtin_changed
    assert active.source == store.SOURCE_USER and active.rules == [_rule()]

    # Saving again derives the file from the built-in rules of this version.
    store.save(active.rules)
    assert store.state() == store.STATE_CURRENT


def test_hand_written_file_without_a_fingerprint_is_not_reported_as_outdated(
    program_dir, other_built_ins
):
    _write_user(program_dir, {"rules": [_rule()]})
    other_built_ins()

    assert store.state() == store.STATE_CURRENT
    assert not store.load_active().builtin_changed


def test_run_says_once_that_the_built_in_rules_changed(
    program_dir, tmp_path, extract, other_built_ins
):
    store.save([_rule()])
    other_built_ins()

    seen = extract(*_roots(tmp_path))

    assert [(event.level, event.key) for event in seen] == [
        ("info", "notice.rules_builtin_changed")
    ]
    assert Path(seen[0].params["path"]) == _user_file(program_dir)
    assert _names(store.create_detector()) == ["boxed"]  # still the user rules


def test_run_says_nothing_about_rules_when_the_user_file_is_current(
    program_dir, tmp_path, extract
):
    store.save([_rule()])
    assert extract(*_roots(tmp_path)) == []


def test_unusable_built_in_file_is_a_warning_and_no_rule(
    monkeypatch, program_dir, tmp_path, extract
):
    missing = tmp_path / "missing.json"
    monkeypatch.setattr(store, "builtin_rules_path", lambda: str(missing))
    stray = tmp_path / "12.7z.0删02"
    stray.write_bytes(b"volume")

    active = store.load_active()
    detector = store.create_detector()
    (warning,) = extract(*_roots(tmp_path))

    assert active.rules == [] and active.builtin_problem.code == "unreadable"
    assert (warning.level, warning.key) == ("warning", "notice.rules_failed")
    assert Path(warning.params["path"]) == missing
    assert Path(detector.detect_cloaked_file(str(stray))).name == "12.7z.002"


# ---------- the store reports nothing itself ----------


def test_store_functions_write_nothing_into_a_running_extraction(
    monkeypatch, program_dir, tmp_path, notices
):
    monkeypatch.setattr(store, "send2trash", lambda path: Path(path).unlink())
    volume = tmp_path / "secret001"
    volume.write_bytes(SEVEN_ZIP_CONTENT)

    assert store.validate([_rule(filename_pattern="^(.+")])
    assert store.validate([_rule()]) == []
    assert not store.save([_rule(), _rule()]).saved
    assert store.save([_rule()]).saved
    store.load_active()
    store.state()
    store.create_detector()
    store.preview_file(str(volume))
    store.preview_file(str(volume), [_rule()])
    store.preview_file(str(volume), [_rule(type="7z/../x")])
    store.preview_file(str(tmp_path / "missing001"))
    assert store.reset().ok
    _write_user(program_dir, "{not json")
    assert store.load_active().problem is not None
    store.create_detector()
    store.preview_file(str(volume))
    monkeypatch.setattr(
        utils.os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError("no"))
    )
    assert not store.save([_rule()]).saved

    assert notices == []


# ---------- test a rule list against a real file ----------


def _snapshot(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_preview_of_a_disguised_volume_names_the_rule(program_dir, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    before = _snapshot(tmp_path)

    preview = store.preview_file(str(volume), store.builtin_rules())

    assert preview.outcome == store.OUTCOME_RULE
    assert preview.new_name == "Concert.7z.001"
    assert preview.rule == "cloaked_multipart_ext_digits_with_suffix"
    assert _snapshot(tmp_path) == before


def test_preview_of_a_name_only_the_repair_restores(program_dir, tmp_path):
    volume = tmp_path / "12.7z.0删02"
    volume.write_bytes(b"volume")
    before = _snapshot(tmp_path)

    preview = store.preview_file(str(volume), store.builtin_rules())

    assert preview.outcome == store.OUTCOME_REPAIR
    assert preview.new_name == "12.7z.002" and preview.rule is None
    assert _snapshot(tmp_path) == before


def test_preview_of_an_ordinary_file(program_dir, tmp_path):
    video = tmp_path / "holiday.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    preview = store.preview_file(str(video), store.builtin_rules())

    assert preview.outcome == store.OUTCOME_UNCHANGED
    assert preview.new_name is None and preview.rule is None
    assert _snapshot(tmp_path) == {"holiday.mp4": b"\x00\x00\x00\x18ftypmp42"}


def test_preview_reports_the_name_before_collision_handling(program_dir, tmp_path):
    (tmp_path / "Concert.7z.001").write_bytes(b"already there")
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    before = _snapshot(tmp_path)

    preview = store.preview_file(str(volume), store.builtin_rules())

    assert preview.new_name == "Concert.7z.001"
    assert _snapshot(tmp_path) == before


def test_preview_reads_the_content_when_the_gate_needs_it(program_dir, tmp_path):
    archive = tmp_path / "secret001"
    archive.write_bytes(SEVEN_ZIP_CONTENT)
    ordinary = tmp_path / "invoice002"
    ordinary.write_bytes(b"ordinary data")

    renamed = store.preview_file(str(archive), store.builtin_rules())
    kept = store.preview_file(str(ordinary), store.builtin_rules())

    assert (renamed.outcome, renamed.new_name) == (store.OUTCOME_RULE, "secret.7z.001")
    assert renamed.rule == "cloaked_extensionless_direct_digits"
    assert kept.outcome == store.OUTCOME_UNCHANGED


def test_preview_uses_the_list_it_is_given_or_the_active_rules(program_dir, tmp_path):
    boxed = tmp_path / "trip.boxed"
    boxed.write_bytes(SEVEN_ZIP_CONTENT)

    assert store.preview_file(str(boxed)).outcome == store.OUTCOME_UNCHANGED
    unsaved = store.preview_file(str(boxed), [_rule()])
    assert (unsaved.outcome, unsaved.new_name, unsaved.rule) == (
        store.OUTCOME_RULE,
        "trip.7z",
        "boxed",
    )
    assert not _user_file(program_dir).exists()

    store.save([_rule()])
    assert store.preview_file(str(boxed)).rule == "boxed"


def test_preview_with_an_invalid_list_returns_its_problems(program_dir, tmp_path):
    boxed = tmp_path / "trip.boxed"
    boxed.write_bytes(SEVEN_ZIP_CONTENT)

    preview = store.preview_file(str(boxed), [_rule(filename_pattern="^(.+")])

    assert preview.outcome == store.OUTCOME_INVALID and preview.new_name is None
    assert [p.code for p in preview.problems] == ["pattern_invalid"]


# ---------- the user file is not input ----------


def test_user_rules_file_in_an_input_root_is_not_scanned(program_dir):
    store.save([_rule()])
    (program_dir / "data.bin").write_bytes(b"x")
    (program_dir / "cloaked_file_rules.json.tmp").write_text("half", encoding="utf-8")

    assert "cloaked_file_rules.json" in const.IGNORED_FILES
    assert "cloaked_file_rules.json.tmp" in const.IGNORED_FILES
    assert [Path(p).name for p in file_utils.read_dir([str(program_dir)])] == [
        "data.bin"
    ]
