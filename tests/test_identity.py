"""DeepUnzip names: package metadata, commands, aliases and continuity."""

import json
import os
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

import deepunzip
from deepunzip import main
from deepunzip.modules import i18n
from deepunzip.modules.rename_history import HISTORY_FILENAME

ROOT = Path(__file__).resolve().parents[1]
DESCRIPTION = (
    "DeepUnzip extracts nested, password-protected, multipart and disguised "
    "archives in one pass."
)


def _pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_package_metadata():
    poetry = _pyproject()["tool"]["poetry"]
    assert poetry["name"] == "deepunzip"
    assert poetry["description"] == DESCRIPTION
    assert poetry["packages"] == [{"include": "deepunzip"}]


def test_commands_and_aliases():
    scripts = _pyproject()["tool"]["poetry"]["scripts"]
    assert scripts["deepunzip"] == scripts["dz"] == "deepunzip.main:app"


def test_the_aliases_deprecated_in_2_0_0_are_gone_in_3_0_0():
    """`main` and `cuz` said they would be removed in 3.0.0."""
    scripts = _pyproject()["tool"]["poetry"]["scripts"]
    assert "main" not in scripts and "cuz" not in scripts
    assert all(
        not hasattr(main, name)
        for name in ("main_alias", "cuz_alias", "_deprecated_alias")
    )
    assert "cli.deprecated_alias" not in i18n.CATALOG


@pytest.mark.parametrize("language, product", [("en", "DeepUnzip"), ("zh", "深度解压")])
def test_version_names_the_product(language, product):
    i18n.set_language(language)
    result = CliRunner().invoke(main.app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"{product} {deepunzip.__version__}"


def test_history_left_by_1_3_2_is_still_recovered(monkeypatch, tmp_path):
    """1.3.2 wrote entries without a kind, bound to group keys."""
    original = tmp_path / "movie.7z.001删"
    renamed = tmp_path / "movie.7z.001"
    renamed.write_bytes(b"volume")
    payload = {
        "version": 1,
        "input_root": str(tmp_path),
        "started_at": "2026-09-30T10:00:00",
        "entries": [
            {
                "original": str(original),
                "renamed": str(renamed),
                "group": "movie|7z",
            }
        ],
    }
    (tmp_path / HISTORY_FILENAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    monkeypatch.setattr("builtins.input", lambda *a, **k: "y")

    main._maybe_recover_pending_renames(str(tmp_path), interactive=True)

    assert original.read_bytes() == b"volume"
    assert not renamed.exists()
    assert not os.path.exists(tmp_path / HISTORY_FILENAME)


def test_the_author_shown_in_the_window_is_the_projects():
    """The window names the author; the name comes from the package, which
    must agree with pyproject.toml (the name only, never the address)."""
    (author,) = _pyproject()["tool"]["poetry"]["authors"]
    assert deepunzip.__author__ == author.split(" <")[0] == "Rozx"
