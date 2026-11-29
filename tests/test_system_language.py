"""The system UI language on macOS when the locale variables are absent.

An app started by double click has no LANG; the user's preferred languages
are then read from the system. The reader is injected: no test reads the
developer's own preferences.
"""

import plistlib

import pytest

from deepunzip.modules import i18n


def _never():
    raise AssertionError("the preferred languages must not be read")


@pytest.mark.parametrize(
    "preferred, expected",
    [
        (["ko-KR", "en-US"], "ko"),
        (["ja-JP"], "ja"),
        (["zh-Hans-CN", "en-US"], "zh"),
        (["zh-Hant-TW"], "zh-TW"),
        (["zh-Hant-HK", "ja-JP"], "zh-TW"),
        (["en-GB", "ja-JP"], "en"),
        # Like the system: the first preferred language the program has.
        (["fr-FR", "ja-JP"], "ja"),
        (["fr-FR", "de-DE"], None),
        ([], None),
    ],
)
def test_macos_without_locale_variables_reads_the_preferred_languages(
    preferred, expected
):
    language = i18n.system_language(
        platform="darwin", env={}, preferred_languages=lambda: preferred
    )

    assert language == expected


def test_macos_locale_variables_win_over_the_preferred_languages():
    language = i18n.system_language(
        platform="darwin", env={"LANG": "ja_JP.UTF-8"}, preferred_languages=_never
    )

    assert language == "ja"


def test_other_posix_systems_do_not_read_the_preferred_languages():
    assert (
        i18n.system_language(platform="linux", env={}, preferred_languages=_never)
        is None
    )
    assert (
        i18n.system_language(
            platform="linux", env={"LANG": "ko_KR.UTF-8"}, preferred_languages=_never
        )
        == "ko"
    )


def test_resolution_uses_the_macos_language_when_nothing_else_is_set():
    def system():
        return i18n.system_language(
            platform="darwin", env={}, preferred_languages=lambda: ["ko-KR"]
        )

    assert i18n.resolve_language(env={}, system_language=system) == "ko"


def test_preferred_languages_are_read_from_the_users_global_preferences(tmp_path):
    preferences = tmp_path / ".GlobalPreferences.plist"
    with open(preferences, "wb") as handle:
        plistlib.dump(
            {"AppleLanguages": ["ko-KR", "en-US"]}, handle, fmt=plistlib.FMT_BINARY
        )

    assert i18n.macos_preferred_languages(str(preferences)) == ["ko-KR", "en-US"]


@pytest.mark.parametrize(
    "content",
    [None, b"not a property list", plistlib.dumps({"AppleLanguages": "ko-KR"})],
)
def test_unreadable_preferences_give_no_language(tmp_path, content):
    preferences = tmp_path / ".GlobalPreferences.plist"
    if content is not None:
        preferences.write_bytes(content)

    assert i18n.macos_preferred_languages(str(preferences)) == []
