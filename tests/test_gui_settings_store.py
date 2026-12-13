"""The settings file of the graphical program: `deepunzip-gui-settings.json`
in the program folder. A missing or damaged file never stops the program,
keys this version does not know survive a save, and the file is never
scanned as input. Needs no graphical toolkit."""

import json

import pytest

from deepunzip.gui import settings_store
from deepunzip.gui.settings_store import Settings, SettingsStore
from deepunzip.modules import const, file_utils, i18n


def _write(program_dir, content):
    path = program_dir / settings_store.FILE_NAME
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(json.dumps(content), encoding="utf-8")
    return path


def test_the_file_is_in_the_program_folder(program_dir):
    assert settings_store.FILE_NAME == "deepunzip-gui-settings.json"
    assert SettingsStore().path == str(program_dir / "deepunzip-gui-settings.json")


def test_the_program_folder_is_asked_each_time_not_remembered(
    program_dir, monkeypatch, tmp_path
):
    store = SettingsStore()
    monkeypatch.setattr(
        settings_store.program_folder, "program_folder", lambda: tmp_path
    )

    assert store.path == str(tmp_path / settings_store.FILE_NAME)


def test_without_a_file_the_choices_are_the_defaults(program_dir):
    settings = SettingsStore().load()

    assert settings == Settings(language="system", permanent_delete=False)
    assert settings == Settings()
    # Reading creates nothing.
    assert list(program_dir.iterdir()) == []


def test_the_language_choices_are_follow_the_system_and_the_five_languages():
    assert settings_store.LANGUAGE_CHOICES == ("system", *i18n.LANGUAGES)


def test_saved_choices_are_read_back(program_dir):
    SettingsStore().save(Settings(language="ja", permanent_delete=True))

    assert SettingsStore().load() == Settings(language="ja", permanent_delete=True)
    written = json.loads(
        (program_dir / settings_store.FILE_NAME).read_text(encoding="utf-8")
    )
    assert written == {
        "version": 1,
        "language": "ja",
        "permanent_delete": True,
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }
    # The temporary file of the save is gone.
    assert [path.name for path in program_dir.iterdir()] == [settings_store.FILE_NAME]


@pytest.mark.parametrize("language", settings_store.LANGUAGE_CHOICES)
def test_every_language_choice_survives_a_round_trip(program_dir, language):
    SettingsStore().save(Settings(language=language))

    assert SettingsStore().load().language == language


@pytest.mark.parametrize(
    "content",
    [
        b"{not json",
        b"",
        b"\xff\xfe\x00broken",
        b"[1, 2, 3]",
        b'"ja"',
        b"null",
        b"[" * 100000,
    ],
    # Short names: the test's name goes into an environment variable, and
    # Windows refuses one that is longer than 32767 characters.
    ids=[
        "cut_off",
        "empty",
        "not_text",
        "a_list",
        "a_string",
        "null",
        "nested_too_deep",
    ],
)
def test_a_file_that_is_not_a_json_object_gives_the_defaults(program_dir, content):
    _write(program_dir, content)

    assert SettingsStore().load() == Settings()


def test_a_file_that_cannot_be_read_gives_the_defaults(program_dir):
    # A folder with the file's name: opening it fails with an OSError.
    (program_dir / settings_store.FILE_NAME).mkdir()

    assert SettingsStore().load() == Settings()


@pytest.mark.parametrize("language", ["fr", "", "ZH", "zh_TW", None, 3, ["ja"], {}])
def test_an_unknown_language_gives_the_default_for_that_choice_only(
    program_dir, language
):
    _write(program_dir, {"version": 1, "language": language, "permanent_delete": True})

    assert SettingsStore().load() == Settings(language="system", permanent_delete=True)


@pytest.mark.parametrize("value", ["true", "yes", 1, 0, None, [True], {}])
def test_only_a_real_true_means_permanent_deletion(program_dir, value):
    _write(program_dir, {"version": 1, "language": "ko", "permanent_delete": value})

    assert SettingsStore().load() == Settings(language="ko", permanent_delete=False)


def test_missing_keys_give_their_defaults(program_dir):
    _write(program_dir, {"language": "zh-TW"})
    assert SettingsStore().load() == Settings(language="zh-TW")

    _write(program_dir, {"permanent_delete": True})
    assert SettingsStore().load() == Settings(permanent_delete=True)


def test_a_file_saved_with_a_byte_order_mark_is_read(program_dir):
    text = json.dumps({"version": 1, "language": "ko"})
    _write(program_dir, b"\xef\xbb\xbf" + text.encode("utf-8"))

    assert SettingsStore().load().language == "ko"


def test_keys_this_version_does_not_know_survive_a_save(program_dir):
    path = _write(
        program_dir,
        {
            "version": 1,
            "window": {"width": 1200, "名前": "値"},
            "language": "en",
            "permanent_delete": False,
            "theme": "dark",
        },
    )

    SettingsStore().save(Settings(language="ko", permanent_delete=True))

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {
        "version": 1,
        "window": {"width": 1200, "名前": "値"},
        "language": "ko",
        "permanent_delete": True,
        "theme": "dark",
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }
    # Written as text a person can read, not as escapes.
    assert "名前" in path.read_text(encoding="utf-8")


def test_unknown_keys_written_after_loading_are_kept_too(program_dir):
    store = SettingsStore()
    store.load()
    path = _write(program_dir, {"version": 1, "language": "en", "later": [1, 2]})

    store.save(Settings(language="ja"))

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {
        "version": 1,
        "language": "ja",
        "later": [1, 2],
        "permanent_delete": False,
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }


def test_saving_over_a_damaged_file_replaces_it(program_dir):
    path = _write(program_dir, b"{not json")

    SettingsStore().save(Settings(language="zh"))

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {
        "version": 1,
        "language": "zh",
        "permanent_delete": False,
        "output_folder": None,
        "auto_extract_on_open": False,
        "auto_close_after_extract": False,
    }


def test_a_save_that_fails_raises_and_leaves_the_file_as_it_was(
    program_dir, monkeypatch
):
    path = _write(program_dir, {"version": 1, "language": "ja"})
    before = path.read_bytes()

    def refuse(path, text):
        raise PermissionError(13, "read-only", path)

    monkeypatch.setattr(settings_store, "write_text_atomic", refuse)

    with pytest.raises(OSError):
        SettingsStore().save(Settings(language="ko"))

    assert path.read_bytes() == before


def test_the_file_is_written_in_one_step(program_dir, monkeypatch):
    written = []
    real = settings_store.write_text_atomic

    def record(path, text):
        written.append(path)
        real(path, text)

    monkeypatch.setattr(settings_store, "write_text_atomic", record)

    SettingsStore().save(Settings())

    assert written == [str(program_dir / settings_store.FILE_NAME)]


# ------------------------------
# Never scanned as input
# ------------------------------


def test_the_settings_file_is_an_ignored_input_file():
    assert settings_store.FILE_NAME in const.IGNORED_FILES
    # Left behind only when a save is interrupted.
    assert settings_store.FILE_NAME + ".tmp" in const.IGNORED_FILES


def test_the_settings_file_is_not_scanned_when_the_program_folder_is_an_input_root(
    program_dir,
):
    SettingsStore().save(Settings(language="ja"))
    (program_dir / (settings_store.FILE_NAME + ".tmp")).write_text("{}")
    archive = program_dir / "a.7z"
    archive.write_bytes(b"archive")

    assert file_utils.read_dir([str(program_dir)]) == [str(archive)]
    assert file_utils.read_dir([str(program_dir / settings_store.FILE_NAME)]) == []


# ------------------------------
# The default output folder
# ------------------------------


def test_the_default_output_folder_survives_a_round_trip(program_dir, tmp_path):
    folder = str(tmp_path / "out")

    SettingsStore().save(Settings(output_folder=folder))

    assert SettingsStore().load().output_folder == folder
    stored = json.loads((program_dir / settings_store.FILE_NAME).read_text("utf-8"))
    assert stored["output_folder"] == folder


def test_by_default_extracted_files_go_into_each_input_folder(program_dir):
    assert Settings().output_folder is None
    SettingsStore().save(Settings())

    stored = json.loads((program_dir / settings_store.FILE_NAME).read_text("utf-8"))
    assert stored["output_folder"] is None


@pytest.mark.parametrize("value", ["relative/out", "", 7, ["/out"], True])
def test_an_unusable_output_folder_gives_the_default(program_dir, value):
    (program_dir / settings_store.FILE_NAME).write_text(
        json.dumps({"version": 1, "output_folder": value}), encoding="utf-8"
    )

    assert SettingsStore().load().output_folder is None


# ------------------------------
# Quick-open and previous default handlers
# ------------------------------


def test_quick_open_choices_default_off_and_round_trip(program_dir):
    assert Settings().auto_extract_on_open is False
    assert Settings().auto_close_after_extract is False

    SettingsStore().save(
        Settings(auto_extract_on_open=True, auto_close_after_extract=True)
    )

    loaded = SettingsStore().load()
    assert loaded.auto_extract_on_open is True
    assert loaded.auto_close_after_extract is True


@pytest.mark.parametrize("value", ["true", 1, 0, None, [True], {}])
def test_only_real_booleans_enable_quick_open_choices(program_dir, value):
    _write(
        program_dir,
        {
            "version": 1,
            "auto_extract_on_open": value,
            "auto_close_after_extract": value,
        },
    )

    loaded = SettingsStore().load()
    assert loaded.auto_extract_on_open is False
    assert loaded.auto_close_after_extract is False


def test_previous_default_handlers_round_trip_and_omit_when_empty(program_dir):
    handlers = (("macos:public.zip-archive", "com.apple.archiveutility"),)
    SettingsStore().save(Settings(previous_default_handlers=handlers))

    loaded = SettingsStore().load()
    assert loaded.previous_default_handlers == handlers
    raw = json.loads((program_dir / settings_store.FILE_NAME).read_text("utf-8"))
    assert raw["previous_default_handlers"] == {
        "macos:public.zip-archive": "com.apple.archiveutility"
    }

    # Saving empty handlers removes the key from JSON.
    SettingsStore().save(Settings(previous_default_handlers=()))
    raw_empty = json.loads((program_dir / settings_store.FILE_NAME).read_text("utf-8"))
    assert "previous_default_handlers" not in raw_empty
