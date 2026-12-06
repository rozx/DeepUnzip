"""The five READMEs stay in step, and the old project name stays retired."""

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from scripts import release

ROOT = Path(__file__).resolve().parents[1]
READMES = {
    "README.md": "简体中文",
    "README.en.md": "English",
    "README.zh-TW.md": "繁體中文",
    "README.ja.md": "日本語",
    "README.ko.md": "한국어",
}
# The output language of each README: its screenshots are in that language.
LANGUAGE_OF = {
    "README.md": "zh",
    "README.en.md": "en",
    "README.zh-TW.md": "zh-TW",
    "README.ja.md": "ja",
    "README.ko.md": "ko",
}
OLD_NAME = re.compile(
    r"complex[-_ ]unzip[-_ ]tool[-_ ]v2|复杂解压工具|複雜解壓工具", re.IGNORECASE
)
# History may keep the old name: release notes before 2.0.0 (and the rename
# notice of 2.0.0), and the OpenSpec changes that describe the rename. This
# file names it in OLD_NAME.
ALLOWED = re.compile(
    r"^(docs/releaseNotes/v1\.|docs/releaseNotes/v2\.0\.0\.md$|openspec/changes/"
    r"|tests/test_docs\.py$)"
)


def _text(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", READMES)
def test_readme_has_the_switcher_with_its_language_marked(name):
    switcher = " | ".join(
        f"**{label}**" if other == name else f"[{label}]({other})"
        for other, label in READMES.items()
    )
    assert switcher in _text(name).splitlines()


@pytest.mark.parametrize("name", READMES)
def test_readme_sections_match_the_chinese_master(name):
    def sections(text):
        return len(re.findall(r"^## ", text, re.MULTILINE))

    assert sections(_text(name)) == sections(_text("README.md")) == 10


# Sections by their place in the shared structure (the headings are translated).
QUICK_START, RELEASE_PACKAGES, FAQ, DEVELOPMENT = 3, 6, 7, 8


def _sections(name):
    """The body of every `##` section, in order."""
    return re.split(r"^## .*$", _text(name), flags=re.MULTILINE)[1:]


@pytest.mark.parametrize("name", READMES)
def test_release_packages_lists_both_downloads_for_every_target(name):
    section = _sections(name)[RELEASE_PACKAGES]
    for target, (_, _, extension) in release.TARGETS.items():
        for program in ("deepunzip", "deepunzip-gui"):
            archive = rf"`{program}-v\d+\.\d+\.\d+-{target}{re.escape(extension)}`"
            assert re.search(archive, section), (name, program, target)
    names = re.findall(r"`(deepunzip(?:-gui)?-v[^`]+)`", section)
    assert len(names) == len(set(names)) == 10
    # One release, one version.
    assert len({re.search(r"-v(\d+\.\d+\.\d+)-", n).group(1) for n in names}) == 1
    assert "SHA256SUMS" in section


@pytest.mark.parametrize("name", READMES)
def test_quick_start_describes_starting_both_packages(name):
    section = _sections(name)[QUICK_START]
    for started in (
        "deepunzip.exe",
        "./deepunzip ",
        "deepunzip-gui.exe",
        "DeepUnzip.app",
        "./deepunzip-gui",
    ):
        assert started in section, (name, started)
    # On Windows and Linux the graphical program is one file, in no folder.
    assert "deepunzip-gui/deepunzip-gui" not in section, name


def _locked_toolkit():
    """The graphical toolkit as the lock file pins it: its version and the
    system minimums its published wheels name."""
    lock = tomllib.loads(_text("poetry.lock"))
    (toolkit,) = [p for p in lock["package"] if p["name"] == "pyside6-essentials"]
    wheels = " ".join(entry["file"] for entry in toolkit["files"])
    macos = re.search(r"macosx_(\d+)_0_universal2", wheels).group(1)
    linux_x64 = re.search(r"manylinux_(\d+)_(\d+)_x86_64", wheels).groups()
    linux_arm64 = re.search(r"manylinux_(\d+)_(\d+)_aarch64", wheels).groups()
    return toolkit["version"], macos, ".".join(linux_x64), ".".join(linux_arm64)


@pytest.mark.parametrize("name", READMES)
def test_faq_states_the_requirements_of_the_graphical_package(name):
    section = _sections(name)[FAQ]
    version, macos, linux_x64, linux_arm64 = _locked_toolkit()
    for fact in (
        f"PySide6 {version}",
        f"macOS {macos}",
        f"glibc {linux_x64}",
        f"glibc {linux_arm64}",
        # The quarantine step for the app: the whole bundle, hence -r.
        "xattr -dr com.apple.quarantine DeepUnzip.app",
        "xattr -d com.apple.quarantine ./deepunzip",
    ):
        assert fact in section, (name, fact)


@pytest.mark.parametrize("name", READMES)
def test_only_development_sends_a_reader_to_a_source_run(name):
    """The graphical program is a download now, not a source run."""
    for place, section in enumerate(_sections(name)):
        if place != DEVELOPMENT:
            assert "poetry" not in section, (name, place)
    assert "poetry run deepunzip-gui" in _sections(name)[DEVELOPMENT]
    assert "poetry run build --gui" in _sections(name)[DEVELOPMENT]


@pytest.mark.parametrize("name", READMES)
def test_readme_images_exist(name):
    text = _text(name)
    images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", text)
    images += re.findall(r'<img src="([^"]+)"', text)
    local = [image for image in images if not image.startswith("http")]
    assert "icons/app_icon.svg" in local, name
    assert all((ROOT / image).is_file() for image in local), local


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_old_project_name_is_only_in_history():
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    offenders = []
    for name in listed:
        path = ROOT / name
        if ALLOWED.match(name) or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binaries
        if OLD_NAME.search(text):
            offenders.append(name)
    assert offenders == []


@pytest.mark.parametrize("name", READMES)
def test_readme_shows_the_window_and_the_terminal_of_its_language(name):
    text = _text(name)
    language = LANGUAGE_OF[name]

    window = text.find(f"docs/images/window-{language}.png")
    terminal = text.find(f"docs/images/terminal-{language}.svg")
    assert 0 < window < terminal, name
