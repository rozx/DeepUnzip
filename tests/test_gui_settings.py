"""The settings of the graphical program without its toolkit: what the page
shows, what each choice does and when it takes effect, the confirmation for
permanent deletion, a save that fails, and the About data.

Every decision of the Settings page is here; the page only renders
`SettingsController.view()` and forwards what the user does."""

import ast
import json
from pathlib import Path

import pytest

import deepunzip
import deepunzip.gui
import test_main
from deepunzip.gui import links, settings, settings_store
from deepunzip.gui.controller import Controller
from deepunzip.gui.settings import SettingsController
from deepunzip.gui.settings_store import Settings, SettingsStore
from deepunzip.gui.view_model import EntryState
from deepunzip.modules import i18n

from gui_support import entry_of, make_root, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

GUI = Path(deepunzip.gui.__file__).parent
RESTART = "gui.settings.language.restart"


def _controller(env=None, system="en", **options):
    """A settings controller on the temporary program folder."""
    return SettingsController(
        env={} if env is None else env, system_language=lambda: system, **options
    )


def _file(program_dir):
    path = program_dir / settings_store.FILE_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _changes(controller):
    seen = []
    controller.subscribe(lambda: seen.append(controller.view()))
    return seen


class _ReadOnlyStore(SettingsStore):
    """The program folder cannot be written."""

    def save(self, chosen):
        raise PermissionError(13, "Permission denied", self.path)


# ------------------------------
# Import rules
# ------------------------------


@pytest.mark.parametrize(
    "name", ["settings.py", "settings_store.py", "file_associations.py", "links.py"]
)
def test_the_settings_modules_import_no_graphical_toolkit(name):
    tree = ast.parse((GUI / name).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")

    toolkits = [
        module
        for module in imported
        if module.split(".")[0] in ("PySide6", "PyQt5", "PyQt6", "shiboken6")
    ]
    assert toolkits == []
    # Nothing of the views either: they import the toolkit.
    assert not [module for module in imported if module.startswith("deepunzip.gui.v")]


# ------------------------------
# Defaults, and what was saved
# ------------------------------


def test_first_start_follows_the_system_and_uses_the_recycle_bin(program_dir):
    controller = _controller()
    view = controller.view()

    assert controller.language == "system"
    assert view.language == "system"
    assert view.permanent_delete is False
    assert controller.recycle_bin() is True
    assert view.confirming is False
    assert view.save_error == ""
    # Looking at the settings writes nothing.
    assert _file(program_dir) is None


def test_the_page_offers_follow_the_system_and_each_language_in_its_own_language(
    program_dir,
):
    i18n.set_language("ko")

    choices = _controller().view().languages

    assert [(choice.value, choice.text) for choice in choices] == [
        ("system", "시스템 언어 따르기"),
        ("en", "English"),
        ("zh", "简体中文"),
        ("zh-TW", "繁體中文"),
        ("ja", "日本語"),
        ("ko", "한국어"),
    ]
    assert tuple(choice.value for choice in choices) == settings_store.LANGUAGE_CHOICES


def test_saved_choices_are_shown_after_a_restart(program_dir):
    first = _controller()
    first.choose_language("ja")
    first.choose_deletion(True)
    first.confirm_permanent_delete()

    again = _controller()

    assert again.language == "ja"
    assert again.view().language == "ja"
    assert again.view().permanent_delete is True
    assert again.recycle_bin() is False


def test_a_damaged_file_gives_the_defaults(program_dir):
    (program_dir / settings_store.FILE_NAME).write_bytes(b"{not json")

    controller = _controller()

    assert controller.view().language == "system"
    assert controller.recycle_bin() is True


def test_creating_the_controller_asks_for_no_text(program_dir, monkeypatch):
    """It is created before the language of the run is set."""
    monkeypatch.setattr(i18n, "_language", None)
    monkeypatch.setattr(
        i18n, "set_language", lambda language: pytest.fail("a text was asked for")
    )

    controller = _controller()

    assert controller.language == "system"


# ------------------------------
# The language
# ------------------------------


def test_choosing_a_language_saves_it_and_tells_the_page(program_dir):
    controller = _controller()
    seen = _changes(controller)

    controller.choose_language("ja")

    assert _file(program_dir) == {
        "version": 1,
        "language": "ja",
        "permanent_delete": False,
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }
    assert controller.language == "ja"
    assert [view.language for view in seen] == ["ja"]


def test_a_changed_language_does_not_change_the_texts_of_the_running_program(
    program_dir,
):
    controller = _controller()

    controller.choose_language("ja")

    assert i18n.get_language() == "en"
    assert controller.view().languages[0].text == "Follow the system"


def test_the_page_always_says_that_a_change_applies_at_the_next_start(program_dir):
    i18n.set_language("zh")

    assert _controller().view().language_notes == (i18n.CATALOG[RESTART]["zh"],)


def test_after_a_change_the_note_is_also_in_the_newly_chosen_language(program_dir):
    controller = _controller()

    controller.choose_language("ja")

    assert controller.view().language_notes == (
        i18n.CATALOG[RESTART]["en"],
        i18n.CATALOG[RESTART]["ja"],
    )


def test_the_note_is_not_repeated_when_the_chosen_language_is_the_current_one(
    program_dir,
):
    controller = _controller(system="en")

    controller.choose_language("en")

    assert controller.view().language_notes == (i18n.CATALOG[RESTART]["en"],)


def test_follow_the_system_gives_the_note_in_the_system_language(program_dir):
    SettingsStore().save(Settings(language="ja"))
    i18n.set_language("ja")
    controller = _controller(system="ko")

    controller.choose_language("system")

    assert controller.view().language_notes == (
        i18n.CATALOG[RESTART]["ja"],
        i18n.CATALOG[RESTART]["ko"],
    )


def test_follow_the_system_on_an_unsupported_system_means_english(program_dir):
    SettingsStore().save(Settings(language="ja"))
    i18n.set_language("ja")
    controller = _controller(system=None)

    controller.choose_language("system")

    assert controller.view().language_notes[1] == i18n.CATALOG[RESTART]["en"]


def test_going_back_to_the_language_of_this_start_leaves_one_note(program_dir):
    controller = _controller()

    controller.choose_language("ja")
    controller.choose_language("system")

    assert controller.view().language_notes == (i18n.CATALOG[RESTART]["en"],)
    assert _file(program_dir)["language"] == "system"


def test_the_page_says_when_the_environment_variable_comes_first(program_dir):
    i18n.set_language("ja")
    controller = _controller(env={"DEEPUNZIP_LANG": "JA"})

    controller.choose_language("ko")

    notes = controller.view().language_notes
    assert notes[:2] == (i18n.CATALOG[RESTART]["ja"], i18n.CATALOG[RESTART]["ko"])
    assert notes[2] == i18n.CATALOG["gui.settings.language.override"]["ja"].format(
        variable="DEEPUNZIP_LANG", language="日本語"
    )
    assert len(notes) == 3


def test_a_variable_that_names_no_language_is_not_mentioned(program_dir):
    controller = _controller(env={"DEEPUNZIP_LANG": "fr"})

    assert controller.view().language_notes == (i18n.CATALOG[RESTART]["en"],)


@pytest.mark.parametrize("choice", ["fr", "", "ZH", None])
def test_a_language_that_is_not_offered_is_not_taken(program_dir, choice):
    controller = _controller()
    seen = _changes(controller)

    controller.choose_language(choice)

    assert controller.language == "system"
    assert _file(program_dir) is None
    assert seen == []


def test_choosing_the_language_that_is_chosen_writes_nothing(program_dir):
    controller = _controller()

    controller.choose_language("system")

    assert _file(program_dir) is None


# ------------------------------
# Extracted originals
# ------------------------------


def test_permanent_deletion_asks_before_it_is_stored(program_dir):
    controller = _controller()
    seen = _changes(controller)

    controller.choose_deletion(True)

    view = controller.view()
    assert view.confirming is True
    assert view.permanent_delete is False
    assert controller.recycle_bin() is True
    assert _file(program_dir) is None
    assert [shown.confirming for shown in seen] == [True]


def test_confirming_stores_permanent_deletion(program_dir):
    controller = _controller()
    controller.choose_deletion(True)
    seen = _changes(controller)

    controller.confirm_permanent_delete()

    view = controller.view()
    assert view.confirming is False
    assert view.permanent_delete is True
    assert controller.recycle_bin() is False
    assert _file(program_dir)["permanent_delete"] is True
    assert [(shown.confirming, shown.permanent_delete) for shown in seen] == [
        (False, True)
    ]


def test_declining_keeps_the_recycle_bin(program_dir):
    controller = _controller()
    controller.choose_deletion(True)
    seen = _changes(controller)

    controller.cancel_permanent_delete()

    view = controller.view()
    assert view.confirming is False
    assert view.permanent_delete is False
    assert controller.recycle_bin() is True
    assert _file(program_dir) is None
    # The page is told, so it shows the recycle bin again.
    assert len(seen) == 1


def test_confirming_without_a_question_does_nothing(program_dir):
    controller = _controller()

    controller.confirm_permanent_delete()

    assert controller.recycle_bin() is True
    assert _file(program_dir) is None


def test_an_answer_counts_once(program_dir):
    controller = _controller()
    controller.choose_deletion(True)
    controller.cancel_permanent_delete()

    controller.confirm_permanent_delete()

    assert controller.recycle_bin() is True


def test_the_recycle_bin_needs_no_confirmation(program_dir):
    SettingsStore().save(Settings(permanent_delete=True))
    controller = _controller()

    controller.choose_deletion(False)

    view = controller.view()
    assert view.confirming is False
    assert view.permanent_delete is False
    assert controller.recycle_bin() is True
    assert _file(program_dir)["permanent_delete"] is False


def test_choosing_the_recycle_bin_withdraws_an_open_question(program_dir):
    controller = _controller()
    controller.choose_deletion(True)

    controller.choose_deletion(False)
    controller.confirm_permanent_delete()

    assert controller.view().confirming is False
    assert controller.recycle_bin() is True
    assert _file(program_dir) is None


def test_permanent_deletion_that_is_already_chosen_is_not_asked_again(program_dir):
    SettingsStore().save(Settings(permanent_delete=True))
    controller = _controller()

    controller.choose_deletion(True)

    assert controller.view().confirming is False
    assert controller.recycle_bin() is False


def test_the_language_can_change_while_the_question_is_open(program_dir):
    controller = _controller()
    controller.choose_deletion(True)

    controller.choose_language("ko")

    assert controller.view().confirming is True
    assert _file(program_dir) == {
        "version": 1,
        "language": "ko",
        "permanent_delete": False,
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }


# ------------------------------
# When a changed deletion choice takes effect
# ------------------------------


def test_a_running_root_keeps_its_mode_and_the_next_root_uses_the_new_one(
    program_dir, fake_7z, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    chosen = _controller()
    controller = Controller(recycle_bin=chosen.recycle_bin)
    controller.add_paths([str(a), str(b)])

    def choose_permanent_deletion():
        assert entry_of(controller, b).state is EntryState.WAITING
        chosen.choose_deletion(True)
        chosen.confirm_permanent_delete()

    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        choose_permanent_deletion,
    )

    controller.start()

    # `a` had started with the recycle bin; `b` started after the change.
    assert fake_7z["removed"]["a.7z"] is True
    assert fake_7z["removed"]["b.7z"] is False
    assert entry_of(controller, a).result.recycle_bin is True
    assert entry_of(controller, b).result.recycle_bin is False


def test_a_question_that_is_not_answered_changes_nothing_for_the_next_root(
    program_dir, fake_7z, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    chosen = _controller()
    controller = Controller(recycle_bin=chosen.recycle_bin)
    controller.add_paths([str(a), str(b)])
    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        lambda: chosen.choose_deletion(True),
    )

    controller.start()

    # The question was asked while `a` ran, and is still open.
    assert chosen.view().confirming is True
    assert fake_7z["removed"] == {"a.7z": True, "b.7z": True}


# ------------------------------
# A save that fails
# ------------------------------


def test_a_choice_that_cannot_be_saved_is_reported_and_still_applies(program_dir):
    controller = _controller(store=_ReadOnlyStore())
    seen = _changes(controller)

    controller.choose_language("ja")
    controller.choose_deletion(True)
    controller.confirm_permanent_delete()

    view = controller.view()
    assert view.language == "ja"
    assert view.permanent_delete is True
    assert controller.recycle_bin() is False
    path = str(program_dir / settings_store.FILE_NAME)
    assert view.save_error == (
        f"Could not save the settings to {path} (Permission denied). "
        "Your choices apply until the program closes."
    )
    assert seen[0].save_error == view.save_error
    assert _file(program_dir) is None


def test_the_report_goes_when_a_later_save_works(program_dir, monkeypatch):
    def refuse(path, text):
        raise OSError("disk full")

    controller = _controller()
    with monkeypatch.context() as patched:
        patched.setattr(settings_store, "write_text_atomic", refuse)
        controller.choose_language("ja")
    assert "disk full" in controller.view().save_error

    controller.choose_language("ko")

    assert controller.view().save_error == ""
    assert _file(program_dir)["language"] == "ko"


# ------------------------------
# About
# ------------------------------


def test_about_names_the_product_its_version_and_the_bundled_7zip(program_dir):
    about = _controller(seven_zip_version=lambda: "26.03").view().about

    assert about.product == f"DeepUnzip {deepunzip.__version__}"
    assert about.seven_zip == "Bundled 7-Zip 26.03"


def test_about_shows_the_program_version_alone_when_7zip_is_not_known(program_dir):
    about = _controller(seven_zip_version=lambda: None).view().about

    assert about.product == f"DeepUnzip {deepunzip.__version__}"
    assert about.seven_zip == ""


@pytest.mark.parametrize("version", ["26.03", None])
def test_the_bundled_7zip_version_is_looked_up_once(program_dir, version):
    asked = []

    def look_up():
        asked.append(True)
        return version

    controller = _controller(seven_zip_version=look_up)
    assert asked == []  # not before the page is shown

    controller.view()
    controller.choose_language("ja")
    controller.view()

    assert len(asked) == 1


def test_about_uses_the_product_name_of_the_language(program_dir):
    i18n.set_language("zh")

    about = _controller(seven_zip_version=lambda: "26.03").view().about

    assert about.product == f"深度解压 {deepunzip.__version__}"
    assert about.seven_zip == "内置 7-Zip 26.03"


def test_the_bundled_7zip_version_is_read_from_the_manifest_of_a_source_run():
    manifest = Path(deepunzip.__file__).resolve().parent.parent / "7z/manifest.json"
    expected = json.loads(manifest.read_text(encoding="utf-8"))["version"]

    assert settings.bundled_seven_zip_version() == expected
    assert expected in SettingsController(env={}).view().about.seven_zip


@pytest.mark.parametrize(
    "content",
    [
        None,
        b"{not json",
        b"[]",
        b"{}",
        b'{"version": 26}',
        b'{"version": ""}',
        b'{"version": "  "}',
        b'{"version": null}',
    ],
)
def test_a_manifest_that_cannot_be_read_gives_no_version(tmp_path, content):
    manifest = tmp_path / "manifest.json"
    if content is not None:
        manifest.write_bytes(content)

    assert settings.bundled_seven_zip_version(manifest) is None


def test_a_readable_manifest_gives_its_version(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"version": " 27.00 ", "packages": []}', encoding="utf-8")

    assert settings.bundled_seven_zip_version(manifest) == "27.00"


def test_a_packaged_program_looks_for_the_manifest_in_its_bundled_data(
    tmp_path, monkeypatch
):
    bundled = tmp_path / "bundle"
    (bundled / "7z").mkdir(parents=True)
    monkeypatch.setattr(settings.sys, "frozen", True, raising=False)
    monkeypatch.setattr(settings.sys, "_MEIPASS", str(bundled), raising=False)

    # Not there today: the program version is shown alone.
    assert settings.bundled_seven_zip_version() is None

    (bundled / "7z" / "manifest.json").write_text('{"version": "26.03"}')
    assert settings.bundled_seven_zip_version() == "26.03"


def test_about_shows_the_program_folder_and_the_files_kept_in_it(program_dir):
    about = _controller().view().about

    assert about.folder == str(program_dir)
    assert about.folder_note == (
        "passwords.txt, cloaked_file_rules.json and deepunzip-gui-settings.json "
        "are kept in this folder."
    )
    assert about.open_failed == ""


def test_a_folder_that_could_not_be_opened_is_reported(program_dir):
    controller = _controller()
    seen = _changes(controller)

    controller.folder_opened(False)

    assert controller.view().about.open_failed == (
        f"Could not open the folder: {program_dir}"
    )
    assert len(seen) == 1

    controller.folder_opened(True)

    assert controller.view().about.open_failed == ""


def test_about_links_to_the_project_the_issue_form_the_releases_and_the_license(
    program_dir,
):
    about = _controller().view().about

    assert [(link.text, link.url) for link in about.links] == [
        ("Project page", "https://github.com/rozx/DeepUnzip"),
        ("Report a problem", "https://github.com/rozx/DeepUnzip/issues/new"),
        ("Release notes", "https://github.com/rozx/DeepUnzip/releases"),
        ("License", "https://github.com/rozx/DeepUnzip/blob/main/LICENSE"),
    ]
    assert [link.url for link in about.links] == [
        links.PROJECT_URL,
        links.ISSUE_URL,
        links.RELEASES_URL,
        links.LICENSE_URL,
    ]
    assert about.links[2].tip == (
        "Opens in your browser: https://github.com/rozx/DeepUnzip/releases"
    )


def test_about_names_the_author(program_dir):
    about = _controller().view().about

    assert about.author == "By Rozx"


# ------------------------------
# Where extracted files go by default
# ------------------------------


def test_extracted_files_go_into_each_input_folder_at_first(program_dir):
    view = _controller().view()

    assert view.output_folder == ""
    assert view.output_inside is True


def test_a_picked_folder_is_stored_and_shown(program_dir, tmp_path):
    controller = _controller()
    changes = []
    controller.subscribe(lambda: changes.append(controller.output_folder))

    controller.picked_output_folder(str(tmp_path / "out"))

    assert controller.output_folder == str(tmp_path / "out")
    view = controller.view()
    assert view.output_inside is False and view.output_folder == str(tmp_path / "out")
    assert changes == [str(tmp_path / "out")]
    assert SettingsStore().load().output_folder == str(tmp_path / "out")


def test_a_cancelled_pick_leaves_the_choice_and_redraws(program_dir, tmp_path):
    controller = _controller()
    changes = []
    controller.subscribe(lambda: changes.append(controller.view().output_inside))

    controller.picked_output_folder("")

    assert controller.output_folder is None
    assert changes == [True]  # the page goes back to "into each input folder"


def test_choosing_each_input_folder_again_forgets_the_folder(program_dir, tmp_path):
    controller = _controller()
    controller.picked_output_folder(str(tmp_path / "out"))

    controller.choose_output_inside()

    assert controller.output_folder is None
    assert SettingsStore().load().output_folder is None


# ------------------------------
# Quick-open and default archiver
# ------------------------------


class _FakeAssociations:
    def __init__(
        self,
        *,
        platform_key="linux",
        available=True,
        needs_settings=False,
        unrestored=(),
    ):
        self.platform_key = platform_key
        self.available = available
        self.system_settings_url = (
            "ms-settings:defaultapps?registeredAppUser=DeepUnzip"
            if platform_key == "windows"
            else ""
        )
        self.defaults = set()
        self.needs_settings = needs_settings
        self.unrestored = tuple(unrestored)
        self.set_calls = []
        self.unset_calls = []

    def statuses(self):
        from deepunzip.gui import file_associations as fa

        return {
            fmt.id: (fa.STATUS_DEFAULT if fmt.id in self.defaults else fa.STATUS_OTHER)
            for fmt in fa.ARCHIVE_FORMATS
        }

    def set_defaults(self, format_ids, previous):
        from deepunzip.gui import file_associations as fa

        self.set_calls.append(tuple(format_ids))
        prev = dict(previous)
        for fid in format_ids:
            self.defaults.add(fid)
            prev.setdefault(f"{self.platform_key}:{fid}", "old.app")
        return fa.AssociationOutcome(
            changed=tuple(format_ids),
            previous_handlers=prev,
            needs_system_settings=self.needs_settings,
            settings_url=self.system_settings_url,
        )

    def unset_defaults(self, format_ids, previous):
        from deepunzip.gui import file_associations as fa

        self.unset_calls.append(tuple(format_ids))
        prev = dict(previous)
        changed = []
        for fid in format_ids:
            if fid in self.defaults and fid not in self.unrestored:
                self.defaults.remove(fid)
                prev.pop(f"{self.platform_key}:{fid}", None)
                changed.append(fid)
        return fa.AssociationOutcome(
            changed=tuple(changed),
            previous_handlers=prev,
            needs_system_settings=self.needs_settings,
            settings_url=self.system_settings_url,
            unrestored=self.unrestored,
        )


def test_quick_open_toggles_save_and_report_to_controller(program_dir):
    controller = _controller(associations=_FakeAssociations())
    assert controller.auto_extract_on_open() is False
    assert controller.auto_close_after_extract() is False

    controller.choose_auto_extract(True)
    controller.choose_auto_close(True)

    assert controller.auto_extract_on_open() is True
    assert controller.auto_close_after_extract() is True
    view = controller.view()
    assert view.auto_extract_on_open is True
    assert view.auto_close_after_extract is True

    reloaded = _controller(associations=_FakeAssociations())
    assert reloaded.auto_extract_on_open() is True
    assert reloaded.auto_close_after_extract() is True


def test_default_archiver_selection_set_and_unset(program_dir):
    backend = _FakeAssociations()
    controller = _controller(associations=backend)

    view = controller.view().default_archiver
    assert view.available is True
    assert view.all_selected is True
    assert view.can_set is True
    assert view.can_unset is False

    # Select only .zip and .7z, then set as default.
    controller.toggle_select_all()
    assert controller.view().default_archiver.can_set is False
    controller.toggle_format("zip", True)
    controller.toggle_format("7z", True)

    settings_url = controller.apply_default_archiver()
    assert settings_url is None
    assert backend.set_calls == [("zip", "7z")]
    after_set = controller.view().default_archiver
    assert after_set.can_unset is True
    assert after_set.feedback_tone == "success"
    statuses = {row.id: row.status for row in after_set.formats}
    assert statuses["zip"] == "default" and statuses["7z"] == "default"
    assert statuses["rar"] == "other"
    # Previous handler backup was persisted.
    assert (
        dict(SettingsStore().load().previous_default_handlers)["linux:zip"] == "old.app"
    )

    # Unset .zip and .7z.
    controller.unset_default_archiver()
    assert backend.unset_calls == [("zip", "7z")]
    after_unset = controller.view().default_archiver
    assert after_unset.can_unset is False
    assert SettingsStore().load().previous_default_handlers == ()


def test_windows_default_archiver_returns_system_settings_url_when_needed(program_dir):
    backend = _FakeAssociations(platform_key="windows", needs_settings=True)
    controller = _controller(associations=backend)

    url = controller.apply_default_archiver()

    assert url == "ms-settings:defaultapps?registeredAppUser=DeepUnzip"
    view = controller.view().default_archiver
    assert view.system_settings_url == url
    assert view.feedback != ""


def test_source_run_default_archiver_disables_set_and_unset(program_dir):
    backend = _FakeAssociations(available=False)
    controller = _controller(associations=backend)

    view = controller.view().default_archiver
    assert view.available is False
    assert view.can_set is False
    assert view.can_unset is False
