"""README screenshots are rendered from a recorded demo run, deterministically."""

import pytest

from deepunzip.modules import i18n
from scripts import generate_screenshots as screenshots


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_screenshots_are_deterministic(language):
    first = screenshots.render_svg(language)
    assert first == screenshots.render_svg(language)
    i18n.set_language(language)
    assert i18n.t("product") in first and "Concert.7z" in first


def test_wide_characters_get_two_cells():
    svg = '<text textLength="24.4" x="0">中文</text>'
    assert screenshots._widen_wide_characters(svg) == (
        '<text textLength="48.8" x="0">中文</text>'
    )


def test_screenshots_never_show_the_recording_machine():
    fixture = screenshots.FIXTURE.read_text(encoding="utf-8")
    assert screenshots.DISPLAY_ROOT not in fixture  # replaced on replay
    for language in i18n.LANGUAGES:
        svg = screenshots.render_svg(language)
        assert "temp.deepunzip-" not in svg and "AppData" not in svg


def test_recording_uses_the_built_in_rules_not_the_user_rules_file(program_dir):
    """The screenshots show what the program does out of the box."""
    (program_dir / "cloaked_file_rules.json").write_text(
        '{"rules": []}', encoding="utf-8"
    )
    detector = screenshots.built_in_detector()
    assert len(detector.rules) == 8
    assert "cloaked_7z_multipart" in {rule.name for rule in detector.rules}


# ------------------------------
# The window screenshots
# ------------------------------


def test_the_window_demo_holds_only_placeholder_files(tmp_path):
    roots = screenshots.make_window_demo(tmp_path)

    assert all(root.is_dir() and str(root).startswith(str(tmp_path)) for root in roots)
    for root in roots:
        for path in root.rglob("*"):
            if path.name == "passwords.txt":
                lines = path.read_text(encoding="utf-8").split()
                assert all(line.startswith("placeholder-") for line in lines)
            elif path.is_file():
                # The head only: the placeholders are hundreds of megabytes.
                with open(path, "rb") as handle:
                    head = handle.read(64)
                # Empty placeholders; the disguised one starts like a 7z file.
                assert head.strip(b"\0") in (b"", screenshots.SEVEN_Z_MAGIC), path


def test_paths_under_the_demo_folder_are_shown_under_home(tmp_path):
    shown = screenshots.display_path(str(tmp_path / "Downloads" / "Mods"), tmp_path)

    assert shown == "~/Downloads/Mods"
    assert screenshots.display_path("/elsewhere/x", tmp_path) == "/elsewhere/x"


def test_the_window_screenshots_are_one_png_per_language_and_repeatable(tmp_path):
    pytest.importorskip("PySide6")

    first = screenshots.render_windows(tmp_path / "a")
    second = screenshots.render_windows(tmp_path / "b")

    assert [path.name for path in first] == [
        f"window-{language}.png" for language in i18n.LANGUAGES
    ]
    for one, two in zip(first, second):
        assert one.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert one.read_bytes() == two.read_bytes(), one.name
