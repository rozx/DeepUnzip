"""Name-based grouping (ArchiveGroup) is retired: the work pool groups volumes
with multipart_assembly.parse_volume_name."""

import importlib

import pytest

from deepunzip.modules import const, file_utils, regex, utils


def test_archive_group_module_is_gone():
    with pytest.raises(ImportError):
        importlib.import_module("deepunzip.classes.ArchiveGroup")


@pytest.mark.parametrize(
    "module, name",
    [
        (file_utils, "create_groups_by_name"),
        (file_utils, "get_archive_base_name"),
        (file_utils, "_should_group_files"),
        (file_utils, "_are_multipart_related"),
        (file_utils, "_have_matching_multipart_pattern"),
        (regex, "first_part_regex"),
        (const, "MULTI_PART_PATTERNS"),
        (utils, "get_string_similarity"),
    ],
)
def test_grouping_helpers_are_gone(module, name):
    assert not hasattr(module, name)
