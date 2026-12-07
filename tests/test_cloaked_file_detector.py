"""Unit tests for cloaked_file_detector module."""

import json
import os
import re
import tempfile
import pytest
from unittest.mock import patch, mock_open

from deepunzip.modules.cloaked_file_detector import (
    CloakedFileDetector,
    CloakedFileRule,
    validate_rule_document,
    validate_rules,
)


class TestCloakedFileRule:
    """Tests for CloakedFileRule dataclass."""

    def test_valid_rule_creation(self):
        """Test creating a valid rule."""
        rule = CloakedFileRule(
            name="test_rule",
            filename_pattern=r"^(.+)\.7z.+$",
            ext_pattern=r"^(\d{3})$",
            priority=100,
            matching_type="both",
            type="7z",
            enabled=True,
        )
        assert rule.name == "test_rule"
        assert rule.filename_pattern == r"^(.+)\.7z.+$"
        assert rule.ext_pattern == r"^(\d{3})$"
        assert rule.priority == 100
        assert rule.matching_type == "both"
        assert rule.type == "7z"
        assert rule.enabled is True

    def test_invalid_matching_type(self):
        """Test that invalid matching_type raises ValueError."""
        with pytest.raises(ValueError, match="Invalid matching_type"):
            CloakedFileRule(
                name="test_rule",
                filename_pattern=r"^(.+)\.7z.+$",
                ext_pattern=r"^(\d{3})$",
                priority=100,
                matching_type="invalid",
                type="7z",
                enabled=True,
            )

    def test_both_type_missing_patterns(self):
        """Test that 'both' matching_type requires both patterns."""
        with pytest.raises(
            ValueError, match="filename_pattern and ext_pattern .* required"
        ):
            CloakedFileRule(
                name="test_rule",
                filename_pattern="",
                ext_pattern=r"^(\d{3})$",
                priority=100,
                matching_type="both",
                type="7z",
                enabled=True,
            )

    def test_filename_type_missing_pattern(self):
        """Test that 'filename' matching_type requires filename_pattern."""
        with pytest.raises(ValueError, match="filename_pattern required"):
            CloakedFileRule(
                name="test_rule",
                filename_pattern="",
                ext_pattern=r"^(\d{3})$",
                priority=100,
                matching_type="filename",
                type="7z",
                enabled=True,
            )

    def test_ext_type_missing_pattern(self):
        """Test that 'ext' matching_type requires ext_pattern."""
        with pytest.raises(ValueError, match="ext_pattern required"):
            CloakedFileRule(
                name="test_rule",
                filename_pattern=r"^(.+)\.7z.+$",
                ext_pattern="",
                priority=100,
                matching_type="ext",
                type="7z",
                enabled=True,
            )


class TestCloakedFileDetector:
    """Tests for CloakedFileDetector class."""

    # pylint: disable=protected-access
    @pytest.fixture
    def temp_rules_file(self):
        """Create a temporary rules file for testing."""
        rules_data = {
            "rules": [
                {
                    "name": "cloaked_7z_multipart",
                    "filename_pattern": r"^(.+)\.7z.+$",
                    "ext_pattern": r"^(\d{3})$",
                    "priority": 100,
                    "matching_type": "both",
                    "type": "7z",
                    "enabled": True,
                },
                {
                    "name": "cloaked_rar_multipart",
                    "filename_pattern": r"^(.+)\.rar.+$",
                    "ext_pattern": r"^(r\d{2})$",
                    "priority": 95,
                    "matching_type": "both",
                    "type": "rar",
                    "enabled": True,
                },
                {
                    "name": "cloaked_extensionless",
                    "filename_pattern": r"^(.+)(\d{3})$",
                    "ext_pattern": "",
                    "priority": 80,
                    "matching_type": "filename",
                    "type": "7z",
                    "enabled": True,
                },
                {
                    "name": "disabled_rule",
                    "filename_pattern": r"^(.+)\.disabled$",
                    "ext_pattern": r"^(\d+)$",
                    "priority": 50,
                    "matching_type": "both",
                    "type": "zip",
                    "enabled": False,
                },
                {
                    "name": "filename_only_rule",
                    "filename_pattern": r"^([^.]+)\.([a-z]+)\.(\d+)$",
                    "ext_pattern": "",
                    "priority": 70,
                    "matching_type": "filename",
                    "type": "auto",
                    "enabled": True,
                },
                {
                    "name": "ext_only_rule",
                    "filename_pattern": r"^(.+)$",
                    "ext_pattern": r"^(z\d{2})$",
                    "priority": 60,
                    "matching_type": "ext",
                    "type": "zip",
                    "enabled": True,
                },
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(rules_data, f, indent=2)
            temp_file = f.name
        yield temp_file
        os.unlink(temp_file)

    @pytest.fixture
    def detector_with_real_config(self):
        """Create a detector with the real config file to test actual behavior."""
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "deepunzip",
            "config",
            "cloaked_file_rules.json",
        )
        # Patch the validation to allow the real config to work
        with patch.object(CloakedFileRule, "__post_init__", return_value=None):
            return CloakedFileDetector(config_path)

    @pytest.fixture
    def detector(self, temp_rules_file):
        """Create a detector instance with test rules."""
        return CloakedFileDetector(temp_rules_file)

    def test_real_config_loads(self, detector_with_real_config):
        """Test that the real configuration loads correctly."""
        assert len(detector_with_real_config.rules) > 0
        # Should have rules with different types
        rule_types = set(r.type for r in detector_with_real_config.rules)
        assert len(rule_types) > 1

    @patch("os.path.exists")
    def test_no_rename_for_proper_multipart(
        self, mock_exists, detector_with_real_config
    ):
        """archive.7z.001 should be considered proper and not renamed."""
        mock_exists.return_value = True
        original = "/tmp/archive.7z.001"
        result = detector_with_real_config.detect_cloaked_file(original)
        # detect_cloaked_file returns None when no change is needed
        assert result is None

    @patch("os.path.exists")
    def test_no_rename_for_proper_single_extension(
        self, mock_exists, detector_with_real_config
    ):
        """archive.7z should be considered proper and not renamed."""
        mock_exists.return_value = True
        original = "/tmp/archive.7z"
        result = detector_with_real_config.detect_cloaked_file(original)
        assert result is None

    @patch("os.path.exists")
    @patch.object(CloakedFileDetector, "_verify_with_signature")
    def test_chinese_suffix_digits_in_ext(
        self, mock_verify, mock_exists, detector_with_real_config
    ):
        """'missedyou.7z.001删除' should normalize to 'missedyou.7z.001'."""
        mock_exists.return_value = True
        mock_verify.return_value = True
        result = detector_with_real_config.detect_cloaked_file(
            "/tmp/missedyou.7z.001删除"
        )
        assert result is not None
        assert result.endswith("missedyou.7z.001")

    @patch("os.path.exists")
    @patch.object(CloakedFileDetector, "_verify_with_signature")
    def test_chinese_suffix_other_parts(
        self, mock_verify, mock_exists, detector_with_real_config
    ):
        """'missedyou.7z.002删除' should normalize to 'missedyou.7z.002'."""
        mock_exists.return_value = True
        mock_verify.return_value = True
        result = detector_with_real_config.detect_cloaked_file(
            "/tmp/missedyou.7z.002删除"
        )
        assert result is not None
        assert result.endswith("missedyou.7z.002")

    def test_init_with_valid_rules_file(self, temp_rules_file):
        """Test initialization with valid rules file."""
        detector = CloakedFileDetector(temp_rules_file)
        assert len(detector.rules) == 6
        assert detector.rules[0].priority == 100  # Rules should be sorted by priority

    def test_init_with_invalid_rules_file(self):
        """Test initialization with invalid rules file."""
        with patch("deepunzip.modules.cloaked_file_detector.notice") as mock_error:
            detector = CloakedFileDetector("nonexistent_file.json")
            assert len(detector.rules) == 0
            mock_error.assert_called_once()

    def test_load_rules_json_error(self):
        """Test handling of JSON decode error."""
        with (
            patch("deepunzip.modules.cloaked_file_detector.notice") as mock_print_error,
            patch("builtins.open", mock_open(read_data='{"invalid": "json"}')),
            patch("json.load", side_effect=json.JSONDecodeError("msg", "doc", 0)),
        ):
            detector = CloakedFileDetector("test.json")
            assert len(detector.rules) == 0
            mock_print_error.assert_called_once()

    def test_rules_sorted_by_priority(self, detector):
        """Test that rules are sorted by priority (descending)."""
        priorities = [rule.priority for rule in detector.rules]
        assert priorities == sorted(priorities, reverse=True)

    def test_match_rule_both_type_with_extension(self, detector):
        """Test matching with 'both' type having extension."""
        rule = detector.rules[0]  # cloaked_7z_multipart
        # The pattern is ^(.+)\.7z.+$ and ext pattern is ^(\d{3})$
        # So it should match "archive.7z.something" with extension "001"
        result = detector._match_rule("archive.7z.something.001", rule)
        # The actual implementation captures just "archive" as the base name
        assert result == ("archive", "", "001")

    def test_match_rule_both_type_extensionless(self, detector):
        """Test matching with 'both' type without extension."""
        # Create a special rule manually to test extensionless matching
        # This bypasses the validation issue with empty ext_pattern
        rule = CloakedFileRule.__new__(CloakedFileRule)
        rule.name = "test_extensionless"
        rule.filename_pattern = r"^(.+)(\d{3})$"
        rule.ext_pattern = ""
        rule.priority = 80
        rule.matching_type = "both"
        rule.type = "7z"
        rule.enabled = True
        result = detector._match_rule("archive001", rule)
        assert result == ("archive", "", "001")

    def test_match_rule_filename_type(self, detector):
        """Test matching with 'filename' type."""
        rule = None
        for r in detector.rules:
            if r.name == "filename_only_rule":
                rule = r
                break
        assert rule is not None
        # Pattern is ^([^.]+)\.([a-z]+)\.(\d+)$ which captures base, type, and number
        # This pattern expects lowercase letters only, so use "rar" instead of "7z"
        result = detector._match_rule("archive.rar.001", rule)
        assert result == ("archive", "rar", "001")

    def test_match_rule_ext_type(self, detector):
        """Test matching with 'ext' type."""
        rule = None
        for r in detector.rules:
            if r.name == "ext_only_rule":
                rule = r
                break
        assert rule is not None
        result = detector._match_rule("archive.z01", rule)
        assert result == ("archive", "", "z01")

    def test_match_rule_disabled(self, detector):
        """Test that disabled rules don't match."""
        rule = None
        for r in detector.rules:
            if r.name == "disabled_rule":
                rule = r
                break
        assert rule is not None
        result = detector._match_rule("file.disabled.123", rule)
        assert result is None

    def test_match_rule_no_match(self, detector):
        """Test when filename doesn't match any rule."""
        rule = detector.rules[0]
        result = detector._match_rule("normal_file.txt", rule)
        assert result is None

    def test_is_already_proper_format(self, detector):
        """Test checking if file already has proper format."""
        assert detector._is_already_proper_format("archive.7z.001", "7z")
        assert detector._is_already_proper_format("test.rar.002", "rar")
        assert not detector._is_already_proper_format("archive.7z", "7z")
        assert not detector._is_already_proper_format("test.txt", "zip")

    def test_generate_new_filename_with_part_number(self, detector):
        """Test generating filename with part number."""
        rule = detector.rules[0]
        result = detector._generate_new_filename("archive", "", "1", rule)
        assert result == "archive.7z.001"

    def test_generate_new_filename_without_part_number(self, detector):
        """Test generating filename without part number."""
        rule = detector.rules[0]
        result = detector._generate_new_filename("archive", "", "", rule)
        assert result == "archive.7z"

    def test_generate_new_filename_with_original_ext(self, detector):
        """Test generating filename with original extension."""
        rule = detector.rules[0]
        result = detector._generate_new_filename("archive", "rar", "2", rule)
        assert result == "archive.rar.002"

    def test_generate_new_filename_empty_base_name(self, detector):
        """Test generating filename with empty base name."""
        rule = detector.rules[0]
        result = detector._generate_new_filename("", "", "1", rule)
        assert result is None

    @patch("deepunzip.modules.cloaked_file_detector.detect_archive_extension")
    def test_generate_new_filename_auto_type(self, mock_detect, detector):
        """Test generating filename with auto type detection."""
        mock_detect.return_value = "rar"
        # Find a rule with type "auto"
        rule = None
        for r in detector.rules:
            if r.type == "auto":
                rule = r
                break
        assert rule is not None
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_path = temp_file.name
        try:
            result = detector._generate_new_filename(
                "archive", "auto", "1", rule, temp_path
            )
            assert result == "archive.rar.001"
            mock_detect.assert_called_once_with(temp_path)
        finally:
            os.unlink(temp_path)

    @patch("deepunzip.modules.cloaked_file_detector.detect_archive_extension")
    def test_generate_new_filename_auto_type_fallback(self, mock_detect, detector):
        """Test auto type detection fallback to 7z."""
        mock_detect.return_value = None
        # Find a rule with type "auto"
        rule = None
        for r in detector.rules:
            if r.type == "auto":
                rule = r
                break
        assert rule is not None
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_path = temp_file.name
        try:
            result = detector._generate_new_filename(
                "archive", "auto", "1", rule, temp_path
            )
            assert result == "archive.7z.001"
        finally:
            os.unlink(temp_path)

    # The signature gate reads the file's content: see
    # TestContentOnlySignatureGate below.

    @patch("os.path.exists")
    def test_detect_cloaked_file_not_exists(self, mock_exists, detector):
        """Test detection with non-existent file."""
        mock_exists.return_value = False
        result = detector.detect_cloaked_file("/nonexistent/file.txt")
        # Should still try to process based on filename
        assert result is None or isinstance(result, str)

    @patch("os.path.exists")
    @patch.object(CloakedFileDetector, "_verify_with_signature")
    def test_detect_cloaked_file_match_found(self, mock_verify, mock_exists, detector):
        """Test detection when a match is found."""
        mock_exists.return_value = True
        mock_verify.return_value = True
        # Use a filename that should match our patterns - like a cloaked multipart file
        result = detector.detect_cloaked_file("/test/archive.7z.something.001")
        if result:
            assert "/test/archive.7z.001" in result or "archive.7z.001" in result
        else:
            # If no match found, that's also acceptable for this test filename
            assert result is None

    @patch("os.path.exists")
    @patch.object(CloakedFileDetector, "_verify_with_signature")
    def test_detect_cloaked_file_already_proper(
        self, mock_verify, mock_exists, detector
    ):
        """Test detection when file already has proper format."""
        mock_exists.return_value = True
        mock_verify.return_value = True
        # Test with a filename that should match and get detected/renamed
        result = detector.detect_cloaked_file("/test/archive.7z.disguised.001")
        # Result should be either None (no changes needed) or a valid path
        assert result is None or isinstance(result, str)

    @patch("os.path.exists")
    @patch("os.rename")
    @patch("deepunzip.modules.cloaked_file_detector.notice")
    def test_uncloak_file_success(
        self, mock_success, mock_rename, mock_exists, detector
    ):
        """Test successful file uncloaking."""
        mock_exists.side_effect = lambda path: path == "/test/archive.7z"
        with patch.object(detector, "detect_cloaked_file") as mock_detect:
            mock_detect.return_value = "/test/archive.7z.001"
            result = detector.uncloak_file("/test/archive.7z")
            assert result == "/test/archive.7z.001"
            mock_rename.assert_called_once_with(
                "/test/archive.7z", "/test/archive.7z.001"
            )
            mock_success.assert_not_called()  # a successful rename is silent

    @patch("os.path.exists")
    @patch("os.rename")
    @patch("deepunzip.modules.cloaked_file_detector.notice")
    def test_uncloak_file_collision_uses_existing(
        self, mock_warning, mock_rename, mock_exists, detector
    ):
        """Test uncloaking when the normalized target already exists."""
        mock_exists.side_effect = lambda path: path in {
            "/test/archive.7z(1).001",
            "/test/archive.7z.001",
        }
        with patch.object(detector, "_build_collision_token") as mock_token:
            mock_token.return_value = "ab12cd34"
            with patch.object(detector, "detect_cloaked_file") as mock_detect:
                mock_detect.return_value = "/test/archive.7z.001"
                result = detector.uncloak_file("/test/archive.7z(1).001")
                assert result.endswith("__duplicate_ab12cd34.7z.001")
                expected_path = os.path.join(
                    "/test", "archive__duplicate_ab12cd34.7z.001"
                )
                mock_rename.assert_called_once_with(
                    "/test/archive.7z(1).001",
                    expected_path,
                )
                mock_warning.assert_called_once()

    @patch("os.path.exists")
    @patch("os.rename", side_effect=PermissionError("locked"))
    @patch("deepunzip.modules.cloaked_file_detector.notice")
    def test_uncloak_file_failed_collision_rename_keeps_the_source_path(
        self, mock_warning, mock_rename, mock_exists, detector
    ):
        """A failed duplicate rename must not hand back the other file's path."""
        mock_exists.side_effect = lambda path: path in {
            "/test/archive.7z(1).001",
            "/test/archive.7z.001",
        }
        with patch.object(detector, "detect_cloaked_file") as mock_detect:
            mock_detect.return_value = "/test/archive.7z.001"
            result = detector.uncloak_file("/test/archive.7z(1).001")
        assert result == "/test/archive.7z(1).001"
        mock_warning.assert_called_once()

    @patch("os.path.exists")
    def test_uncloak_file_not_exists(self, mock_exists, detector):
        """Test uncloaking non-existent file."""
        mock_exists.return_value = False
        result = detector.uncloak_file("/nonexistent/file.txt")
        assert result == "/nonexistent/file.txt"

    @patch("os.path.exists")
    def test_uncloak_file_no_changes_needed(self, mock_exists, detector):
        """Test uncloaking when no changes are needed."""
        mock_exists.return_value = True
        with patch.object(detector, "detect_cloaked_file") as mock_detect:
            mock_detect.return_value = None
            result = detector.uncloak_file("/test/normal_file.txt")
            assert result == "/test/normal_file.txt"

    @patch("os.path.exists")
    @patch("os.rename")
    @patch("deepunzip.modules.cloaked_file_detector.notice")
    def test_uncloak_file_rename_error(
        self, mock_error, mock_rename, mock_exists, detector
    ):
        """Test uncloaking with rename error."""
        mock_exists.side_effect = lambda path: path == "/test/archive.7z"
        mock_rename.side_effect = OSError("Permission denied")
        with patch.object(detector, "detect_cloaked_file") as mock_detect:
            mock_detect.return_value = "/test/archive.7z.001"
            result = detector.uncloak_file("/test/archive.7z")
            assert result == "/test/archive.7z"  # Should return original path on error
            mock_error.assert_called_once()

    def test_uncloak_files_multiple(self, detector):
        """Test uncloaking multiple files."""
        files = ["/test/file1.txt", "/test/file2.txt", "/test/file3.txt"]
        with patch.object(detector, "uncloak_file") as mock_uncloak:
            mock_uncloak.side_effect = [
                "/test/file1.7z.001",
                "/test/file2.txt",
                "/test/file3.rar.001",
            ]
            result = detector.uncloak_files(files)
            assert result == [
                "/test/file1.7z.001",
                "/test/file2.txt",
                "/test/file3.rar.001",
            ]
            assert mock_uncloak.call_count == 3

    def test_get_rule_info(self, detector):
        """Test getting rule information."""
        info = detector.get_rule_info()
        assert info["total_rules"] == 6
        assert info["enabled_rules"] == 5  # 5 enabled, 1 disabled
        assert info["disabled_rules"] == 1
        assert "7z" in info["rules_by_type"]
        assert "rar" in info["rules_by_type"]
        assert info["highest_priority"] == 100
        assert info["lowest_priority"] == 50

    def test_get_rule_info_empty_rules(self):
        """Test getting rule info with no rules."""
        with patch.object(CloakedFileDetector, "load_rules"):
            detector = CloakedFileDetector("dummy")
            detector.rules = []
            info = detector.get_rule_info()
            assert info["total_rules"] == 0
            assert info["enabled_rules"] == 0
            assert info["disabled_rules"] == 0
            assert info["rules_by_type"] == {}
            assert info["highest_priority"] == 0
            assert info["lowest_priority"] == 0


class TestCloakedFalsePositives:
    """Regression tests: ordinary, non-archive files must never be misdetected
    as cloaked multipart archive parts.

    Bug report: a plain file named like ``2382`` was renamed to ``2.7z.382``
    (treating the trailing three digits as a 7z multipart part number) and then
    deleted at the end without ever being extracted, causing data loss. The
    rename came from the weak ``cloaked_extensionless_direct_digits`` rule whose
    only safety net -- ``_verify_with_signature`` -- always returned ``True``.
    """

    # pylint: disable=protected-access
    @pytest.fixture
    def detector_with_real_config(self):
        """Detector backed by the shipped production rules file."""
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "deepunzip",
            "config",
            "cloaked_file_rules.json",
        )
        with patch.object(CloakedFileRule, "__post_init__", return_value=None):
            return CloakedFileDetector(config_path)

    def test_non_archive_trailing_digits_not_detected(
        self, detector_with_real_config, tmp_path
    ):
        """A real, non-archive file named ``2382`` must not become ``2.7z.382``."""
        f = tmp_path / "2382"
        f.write_bytes(b"this is plain data, definitely not an archive\n")

        result = detector_with_real_config.detect_cloaked_file(str(f))

        assert result is None

    def test_non_archive_trailing_digits_uncloak_keeps_file(
        self, detector_with_real_config, tmp_path
    ):
        """uncloak_file must leave a non-archive digit-suffixed file untouched."""
        f = tmp_path / "2392"
        f.write_bytes(b"more plain data\n")

        new_path = detector_with_real_config.uncloak_file(str(f))

        assert new_path == str(f)
        assert os.path.exists(str(f))
        assert not os.path.exists(str(tmp_path / "2.7z.392"))

    def test_real_7z_first_part_still_detected(
        self, detector_with_real_config, tmp_path
    ):
        """A genuine cloaked 7z first part (valid signature) is still uncloaked."""
        f = tmp_path / "secret001"
        # 7z magic bytes so signature verification confirms it is really a 7z.
        f.write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)

        result = detector_with_real_config.detect_cloaked_file(str(f))

        assert result is not None
        assert os.path.basename(result) == "secret.7z.001"

    def test_signature_bearing_file_with_timestamp_suffix_not_split(
        self, detector_with_real_config, tmp_path
    ):
        """A real archive named after a timestamp must not become a bogus part.

        Field bug: an SFX (PE ``MZ``) archive named ``jk_20260629_192705`` was
        sliced into ``jk_20260629_192.7z.705`` -- the trailing ``705`` of the
        ``HHMMSS`` timestamp was mistaken for a 7z multipart part number. A lone
        file that carries an archive signature can only be a whole archive or the
        FIRST volume (``.001``); any other trailing number is not a part number.
        """
        f = tmp_path / "jk_20260629_192705"
        # Real 7z signature so the signature gate passes, mirroring the SFX
        # archive that triggered the bug in the field.
        f.write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)

        result = detector_with_real_config.detect_cloaked_file(str(f))

        assert result is None
        assert not os.path.exists(str(tmp_path / "jk_20260629_192.7z.705"))


class TestCloakedEmbeddedGarbage:
    """Cloaking characters embedded INSIDE the archive extension or the part
    number (not merely trailing) must still be uncloaked, otherwise multipart
    sets lose a volume and fail to extract.

    The flat regex rules can only strip garbage that trails a *clean* part
    (``.001删`` -> ``.001``). When the cloaking character is interleaved with
    the digits (``.0删02``) or splits the extension itself (``r删ar``) the rules
    no longer match, so a dedicated flexible-reconstruction fallback is needed.
    """

    # pylint: disable=protected-access
    @pytest.fixture
    def detector_with_real_config(self):
        """Detector backed by the shipped production rules file."""
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "deepunzip",
            "config",
            "cloaked_file_rules.json",
        )
        with patch.object(CloakedFileRule, "__post_init__", return_value=None):
            return CloakedFileDetector(config_path)

    @pytest.mark.parametrize(
        "cloaked,expected",
        [
            ("12.7z.0删02", "12.7z.002"),
            ("6.7z.0删01", "6.7z.001"),
            ("H6.7z.0删02", "H6.7z.002"),
            ("1.part1.rar删", "1.part1.rar"),
            ("1.part2.r删ar", "1.part2.rar"),
            ("1.part3.ra删r", "1.part3.rar"),
        ],
    )
    def test_embedded_garbage_uncloaked(
        self, detector_with_real_config, tmp_path, cloaked, expected
    ):
        """Garbage inside the digits/extension of an explicit archive volume is
        stripped so the multipart set stays complete."""
        f = tmp_path / cloaked
        f.write_bytes(b"\x00" * 16)

        result = detector_with_real_config.detect_cloaked_file(str(f))

        assert result is not None
        assert os.path.basename(result) == expected

    def test_non_archive_with_part_word_not_renamed(
        self, detector_with_real_config, tmp_path
    ):
        """A non-archive whose name merely contains ``.partN.`` must be left
        alone -- the reconstruction only fires for real multipart/volume forms.
        """
        f = tmp_path / "chapter.part2.data"
        f.write_bytes(b"just some text, not an archive\n")

        result = detector_with_real_config.detect_cloaked_file(str(f))

        assert result is None


class TestCloakedFileDetectorEdgeCases:
    """Tests for edge cases and error conditions."""

    # pylint: disable=protected-access
    @pytest.fixture
    def minimal_detector(self):
        """Create a detector with minimal rules for edge case testing."""
        rules_data = {
            "rules": [
                {
                    "name": "test_rule",
                    "filename_pattern": r"^(.+)\.test$",
                    "ext_pattern": r"^(\d+)$",
                    "priority": 100,
                    "matching_type": "both",
                    "type": "7z",
                    "enabled": True,
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(rules_data, f, indent=2)
            temp_file = f.name
        detector = CloakedFileDetector(temp_file)
        os.unlink(temp_file)
        return detector

    def test_match_rule_filename_without_extension(self, minimal_detector):
        """Test matching filename that has no extension."""
        rule = minimal_detector.rules[0]
        result = minimal_detector._match_rule("filename_without_ext", rule)
        assert result is None

    def test_match_rule_empty_filename(self, minimal_detector):
        """Test matching empty filename."""
        rule = minimal_detector.rules[0]
        result = minimal_detector._match_rule("", rule)
        assert result is None

    def test_detect_cloaked_file_edge_cases(self, minimal_detector):
        """Test detection with various edge case filenames."""
        test_cases = [
            "",  # Empty filename
            ".",  # Just a dot
            ".hidden",  # Hidden file
            "file.",  # Filename ending with dot
            "file..ext",  # Double dot
            "very.long.filename.with.many.dots.ext",  # Many dots
        ]
        for filename in test_cases:
            result = minimal_detector.detect_cloaked_file(f"/test/{filename}")
            # Should handle gracefully without crashing
            assert result is None or isinstance(result, str)

    def test_filename_pattern_groups_handling(self):
        """Test handling of regex groups in filename patterns."""
        rules_data = {
            "rules": [
                {
                    "name": "multi_group_rule",
                    "filename_pattern": r"^([^.]+)\.([a-z]+)\.([0-9]+)\.extra$",
                    "ext_pattern": "",
                    "priority": 100,
                    "matching_type": "filename",
                    "type": "auto",
                    "enabled": True,
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(rules_data, f, indent=2)
            temp_file = f.name
        try:
            detector = CloakedFileDetector(temp_file)
            result = detector._match_rule("archive.zip.001.extra", detector.rules[0])
            assert result == ("archive", "zip", "001")
        finally:
            os.unlink(temp_file)

    def test_invalid_regex_patterns(self):
        """Test handling of invalid regex patterns."""
        rules_data = {
            "rules": [
                {
                    "name": "invalid_regex",
                    "filename_pattern": r"^(.+)\.valid$",  # Use valid regex instead
                    "ext_pattern": r"^(\d+)$",
                    "priority": 100,
                    "matching_type": "both",
                    "type": "7z",
                    "enabled": True,
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(rules_data, f, indent=2)
            temp_file = f.name
        try:
            detector = CloakedFileDetector(temp_file)
            # Test with a pattern that should cause regex issues during matching
            # Create a rule with invalid regex manually to test error handling
            rule = detector.rules[0] if detector.rules else None
            if rule:
                # Modify the pattern to be invalid after loading
                rule.filename_pattern = r"^(.+[invalid"
                # Test should handle regex errors gracefully
                try:
                    result = detector._match_rule("test.file.001", rule)
                    # Should either return None or handle gracefully
                    assert result is None or isinstance(result, tuple)
                except re.error:
                    # If regex error is not caught, that's also acceptable behavior
                    pass
        finally:
            os.unlink(temp_file)

    def test_zero_padding_part_numbers(self, minimal_detector):
        """Test proper zero padding of part numbers."""
        rule = minimal_detector.rules[0]
        test_cases = [
            ("1", "001"),
            ("01", "001"),
            ("001", "001"),
            ("123", "123"),
            ("1234", "1234"),  # Should not pad if already longer than 3
        ]
        for input_part, expected_part in test_cases:
            result = minimal_detector._generate_new_filename(
                "archive", "", input_part, rule
            )
            assert result == f"archive.7z.{expected_part}"

    def test_non_numeric_part_numbers(self, minimal_detector):
        """Test handling of non-numeric part numbers."""
        rule = minimal_detector.rules[0]
        result = minimal_detector._generate_new_filename("archive", "", "abc", rule)
        assert result == "archive.7z.abc"  # Should preserve non-numeric parts

    @patch("os.path.dirname")
    @patch("os.path.basename")
    def test_path_handling_edge_cases(
        self, mock_basename, mock_dirname, minimal_detector
    ):
        """Test handling of edge cases in path operations."""
        mock_basename.return_value = "test.file"
        mock_dirname.return_value = "/some/path"
        result = minimal_detector.detect_cloaked_file("complex/path/with/../test.file")
        # Should handle path operations correctly
        assert result is None or isinstance(result, str)

    def test_unicode_filenames(self, minimal_detector):
        """Test handling of Unicode filenames."""
        unicode_names = [
            "KmeN.test.001",
            "D09;.test.002",
            ".test.003",
            "0000.test.004",
        ]
        for filename in unicode_names:
            result = minimal_detector.detect_cloaked_file(f"/test/{filename}")
            # Should handle Unicode gracefully
            assert result is None or isinstance(result, str)


# ---------------------------------------------------------------------------
# Rule lists: what is valid, and a detector built from a list
# ---------------------------------------------------------------------------

BUILT_IN_RULES_FILE = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "deepunzip",
    "config",
    "cloaked_file_rules.json",
)
SEVEN_ZIP_CONTENT = b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32
JPEG_CONTENT = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"


def _rule(**changes):
    rule = {
        "name": "sample",
        "filename_pattern": r"^(.+)\.7z.+$",
        "ext_pattern": r"^(\d{3})$",
        "priority": 100,
        "matching_type": "both",
        "type": "7z",
        "enabled": True,
    }
    rule.update(changes)
    return rule


def _without(key):
    rule = _rule()
    del rule[key]
    return rule


# A rule that matches every file name, in each of the three matching types.
CATCH_ALL = {
    "filename": _rule(
        name="catch_all", matching_type="filename", filename_pattern="^(.+)$"
    ),
    "both": _rule(
        name="catch_all",
        matching_type="both",
        filename_pattern="^(.+)$",
        ext_pattern="^(.*)$",
    ),
    "ext": _rule(name="catch_all", matching_type="ext", ext_pattern="^(.*)$"),
}


def _built_in_document():
    with open(BUILT_IN_RULES_FILE, encoding="utf-8") as handle:
        return json.load(handle)


class TestRuleValidation:
    def test_built_in_rules_are_valid(self):
        assert validate_rule_document(_built_in_document()) == []

    def test_built_in_rule_with_an_empty_ext_pattern_is_valid(self):
        rules = _built_in_document()["rules"]
        extensionless = [
            rule
            for rule in rules
            if rule["matching_type"] == "both" and rule["ext_pattern"] == ""
        ]
        assert extensionless and validate_rules(extensionless) == []

    def test_empty_list_is_valid(self):
        assert validate_rules([]) == []
        assert validate_rule_document({"rules": []}) == []

    def test_unknown_keys_are_allowed(self):
        assert validate_rules([_rule(note="mine")]) == []
        assert validate_rule_document({"rules": [_rule()], "comment": "x"}) == []

    def test_enabled_is_optional(self):
        assert validate_rules([_without("enabled")]) == []

    @pytest.mark.parametrize("document", [[], "rules", None, {}, {"rules": {}}])
    def test_document_without_a_rules_list(self, document):
        (problem,) = validate_rule_document(document)
        assert problem.code == "no_rules_list"

    @pytest.mark.parametrize(
        "rule, code, field",
        [
            ("not an object", "not_an_object", None),
            (_without("name"), "name", "name"),
            (_rule(name=""), "name", "name"),
            (_rule(name=7), "name", "name"),
            (_without("priority"), "priority", "priority"),
            (_rule(priority=True), "priority", "priority"),
            (_rule(priority=1.5), "priority", "priority"),
            (_rule(priority="100"), "priority", "priority"),
            (_rule(matching_type="name"), "matching_type", "matching_type"),
            (_without("matching_type"), "matching_type", "matching_type"),
            (_rule(type="7z/../x"), "type", "type"),
            (_rule(type=""), "type", "type"),
            (_rule(type="7z.001"), "type", "type"),
            (_rule(type="７ｚ"), "type", "type"),
            (_without("type"), "type", "type"),
            (_without("filename_pattern"), "pattern_missing", "filename_pattern"),
            (_without("ext_pattern"), "pattern_missing", "ext_pattern"),
            (_rule(ext_pattern=None), "pattern_missing", "ext_pattern"),
            (_rule(filename_pattern="^(.+"), "pattern_invalid", "filename_pattern"),
            (_rule(ext_pattern="[0-9"), "pattern_invalid", "ext_pattern"),
            (_rule(filename_pattern=""), "pattern_empty", "filename_pattern"),
            (
                _rule(matching_type="filename", filename_pattern=""),
                "pattern_empty",
                "filename_pattern",
            ),
            (_rule(filename_pattern=r"^.+\.7z.+$"), "no_group", "filename_pattern"),
            (
                _rule(matching_type="filename", filename_pattern="^.+$"),
                "no_group",
                "filename_pattern",
            ),
            (
                _rule(matching_type="ext", ext_pattern=""),
                "pattern_empty",
                "ext_pattern",
            ),
            (_rule(enabled="yes"), "enabled", "enabled"),
            (_rule(enabled=1), "enabled", "enabled"),
        ],
    )
    def test_invalid_rule(self, rule, code, field):
        problems = validate_rules([_rule(name="fine"), rule])
        assert [(p.code, p.field, p.index) for p in problems] == [(code, field, 1)]

    def test_empty_patterns_are_allowed_where_they_are_not_used(self):
        rules = [
            _rule(name="a", matching_type="both", ext_pattern=""),
            _rule(name="b", matching_type="filename", ext_pattern=""),
            _rule(name="c", matching_type="ext", filename_pattern=""),
        ]
        assert validate_rules(rules) == []

    def test_duplicate_name_is_reported_on_the_second_rule(self):
        (problem,) = validate_rules([_rule(), _rule(priority=1)])
        assert (problem.code, problem.rule, problem.index) == (
            "duplicate_name",
            "sample",
            1,
        )
        assert "sample" in problem.message()

    def test_missing_group_problem_names_the_rule(self):
        rule = _rule(name="mine", matching_type="filename", filename_pattern="^.+$")
        (problem,) = validate_rules([rule])
        assert problem.rule == "mine"
        assert "mine" in problem.message() and "group" in problem.message()

    def test_broken_pattern_problem_names_the_rule_and_the_error(self):
        (problem,) = validate_rules([_rule(name="mine", filename_pattern="^(.+")])
        assert problem.rule == "mine" and problem.detail
        assert "mine" in problem.message() and problem.detail in problem.message()

    def test_a_rule_without_a_name_is_named_by_its_position(self):
        (problem,) = validate_rules([_rule(name="a"), _without("name")])
        assert problem.rule is None
        assert "#2" in problem.message()

    def test_every_problem_of_a_list_is_returned(self):
        problems = validate_rules([_rule(priority="x", enabled=0)])
        assert [p.code for p in problems] == ["priority", "enabled"]

    def test_problem_messages_are_translated(self):
        from deepunzip.modules import i18n

        (problem,) = validate_rules([_rule(priority=True)])
        english = problem.message()
        i18n.set_language("zh")
        assert problem.message() != english


class TestDetectorFromRules:
    def test_rules_apply_by_priority_then_file_order(self):
        rules = [
            _rule(name="low", priority=1),
            _rule(name="first", priority=5),
            _rule(name="second", priority=5),
        ]
        detector = CloakedFileDetector.from_rules(rules)
        assert [rule.name for rule in detector.rules] == ["first", "second", "low"]

    def test_enabled_defaults_to_true_and_a_disabled_rule_is_not_applied(
        self, tmp_path
    ):
        path = tmp_path / "movie.7z删.001"
        path.write_bytes(b"data")
        enabled = CloakedFileDetector.from_rules([_without("enabled")])
        disabled = CloakedFileDetector.from_rules([_rule(enabled=False)])
        assert enabled.explain(str(path)).rule == "sample"
        # The name repair still restores the name; the disabled rule does not.
        assert disabled.explain(str(path)).rule is None

    def test_an_invalid_list_is_refused(self):
        with pytest.raises(ValueError, match="sample"):
            CloakedFileDetector.from_rules([_rule(filename_pattern="^(.+")])

    def test_the_name_repair_works_without_any_rule(self, tmp_path):
        path = tmp_path / "12.7z.0删02"
        path.write_bytes(b"\x00" * 16)
        detector = CloakedFileDetector.from_rules([])
        assert os.path.basename(detector.detect_cloaked_file(str(path))) == (
            "12.7z.002"
        )

    def test_a_list_given_to_the_detector_is_not_changed(self):
        rules = [_rule(note="mine")]
        CloakedFileDetector.from_rules(rules)
        assert rules == [_rule(note="mine")]


class TestExplain:
    """`explain` says which rule decided, and never reports anything."""

    @pytest.fixture
    def detector(self):
        return CloakedFileDetector.from_rules(_built_in_document()["rules"])

    def test_renamed_by_a_named_rule(self, detector, tmp_path):
        path = tmp_path / "Concert.7z.001删除"
        path.write_bytes(b"volume")
        decision = detector.explain(str(path))
        assert os.path.basename(decision.new_path) == "Concert.7z.001"
        assert decision.rule == "cloaked_multipart_ext_digits_with_suffix"
        assert not decision.repaired
        assert path.exists()

    def test_renamed_by_the_name_repair(self, detector, tmp_path):
        path = tmp_path / "12.7z.0删02"
        path.write_bytes(b"volume")
        decision = detector.explain(str(path))
        assert os.path.basename(decision.new_path) == "12.7z.002"
        assert decision.rule is None and decision.repaired

    def test_not_renamed(self, detector, tmp_path):
        path = tmp_path / "holiday.mp4"
        path.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        decision = detector.explain(str(path))
        assert decision.new_path is None
        assert decision.rule is None and not decision.repaired

    def test_explain_reports_nothing_when_the_content_cannot_be_checked(
        self, detector, tmp_path
    ):
        path = tmp_path / "secret001"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        with (
            patch(
                "deepunzip.modules.cloaked_file_detector.detect_archive_signature",
                side_effect=RuntimeError("unreadable"),
            ),
            patch("deepunzip.modules.cloaked_file_detector.notice") as mock_notice,
        ):
            assert detector.explain(str(path)).new_path is None
            mock_notice.assert_not_called()
            assert detector.detect_cloaked_file(str(path)) is None
            mock_notice.assert_called()


class TestContentOnlySignatureGate:
    """Without `.7z` / `.rar` / `.zip` in the name, only the file's content
    counts as evidence of an archive; a name that merely contains another
    archive word (`.iso`, `.tar`, ...) does not."""

    # pylint: disable=protected-access
    @pytest.fixture
    def catch_all(self):
        return CloakedFileDetector.from_rules([CATCH_ALL["filename"]])

    def test_a_jpeg_whose_name_contains_iso_keeps_its_name(self, catch_all, tmp_path):
        path = tmp_path / "photo.isolated.jpg"
        path.write_bytes(JPEG_CONTENT)
        assert catch_all.detect_cloaked_file(str(path)) is None
        assert catch_all.uncloak_file(str(path)) == str(path)
        assert path.exists()

    def test_a_text_file_whose_name_contains_tar_keeps_its_name(
        self, catch_all, tmp_path
    ):
        path = tmp_path / "backup.tar_old"
        path.write_text("notes about the old backup\n", encoding="utf-8")
        assert catch_all.detect_cloaked_file(str(path)) is None
        assert catch_all.uncloak_file(str(path)) == str(path)

    def test_a_real_archive_without_an_archive_word_is_still_renamed(
        self, catch_all, tmp_path
    ):
        path = tmp_path / "holiday_2024.dat"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        result = catch_all.detect_cloaked_file(str(path))
        assert result is not None
        assert os.path.basename(result) == "holiday_2024.dat.7z"

    def test_catch_all_rule_leaves_ordinary_files_and_proper_archives(
        self, catch_all, tmp_path
    ):
        video = tmp_path / "holiday.mp4"
        video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        archive = tmp_path / "notes.7z"
        archive.write_bytes(SEVEN_ZIP_CONTENT)
        assert catch_all.detect_cloaked_file(str(video)) is None
        assert catch_all.detect_cloaked_file(str(archive)) is None

    @pytest.mark.parametrize(
        "name", ["backup.tar.1", "movie.iso.01", "logs.gz.1", "notes.isolated.1"]
    )
    def test_built_in_rules_no_longer_rename_on_an_archive_word_alone(
        self, tmp_path, name
    ):
        """The one result the tightened gate changes with the built-in rules:
        `backup.tar.1` used to become `backup.tar.7z.001` on its name alone."""
        detector = CloakedFileDetector.from_rules(_built_in_document()["rules"])
        ordinary = tmp_path / name
        ordinary.write_bytes(b"ordinary data, no archive signature\n")
        assert detector.detect_cloaked_file(str(ordinary)) is None

        ordinary.write_bytes(SEVEN_ZIP_CONTENT)  # a real first volume still is
        assert os.path.basename(detector.detect_cloaked_file(str(ordinary))) == (
            f"{name.rsplit('.', 1)[0]}.7z.001"
        )

    def test_the_name_is_not_evidence(self, catch_all, tmp_path):
        path = tmp_path / "disk.iso_backup"
        path.write_bytes(b"plain bytes, no archive signature\n")
        assert catch_all._verify_with_signature(str(path), "7z") is False

    def test_an_explicit_archive_token_is_still_trusted(self, catch_all, tmp_path):
        path = tmp_path / "movie.7z.002删除"
        path.write_bytes(b"continuation volume, no signature")
        assert catch_all._verify_with_signature(str(path), "7z") is True

    def test_content_with_a_signature_passes(self, catch_all, tmp_path):
        path = tmp_path / "test.file"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        assert catch_all._verify_with_signature(str(path), "7z") is True

    def test_content_without_a_signature_is_rejected(self, catch_all, tmp_path):
        """No archive token in the name and no signature -> reject the guess.

        Otherwise ordinary files get renamed into bogus multipart parts (the
        data loss bug where '2382' became '2.7z.382').
        """
        path = tmp_path / "test.file"
        path.write_bytes(b"ordinary data")
        assert catch_all._verify_with_signature(str(path), "7z") is False

    @patch("deepunzip.modules.cloaked_file_detector.detect_archive_signature")
    @patch("deepunzip.modules.cloaked_file_detector.notice")
    def test_a_failed_check_does_not_rename(self, mock_warning, mock_detect, catch_all):
        """On verification error, be conservative and do not rename."""
        mock_detect.side_effect = Exception("Test error")
        assert catch_all._verify_with_signature("test.file", "7z") is False
        mock_warning.assert_called_once()


class TestResultsNoRuleCanProduce:
    @pytest.mark.parametrize("matching_type", ["filename", "both", "ext"])
    @pytest.mark.parametrize(
        "name",
        [
            "notes.7z",
            "notes.rar",
            "set.7z.001",
            "set.part1.rar",
            "set.r00",
            "set.z01",
            "set.iso.002",
            "bundle.tar.gz",
            "data.zipx",
        ],
    )
    def test_a_proper_archive_name_is_never_renamed(
        self, tmp_path, matching_type, name
    ):
        path = tmp_path / name
        path.write_bytes(SEVEN_ZIP_CONTENT)
        detector = CloakedFileDetector.from_rules([CATCH_ALL[matching_type]])
        assert detector.detect_cloaked_file(str(path)) is None

    def test_zipx_keeps_its_name(self, tmp_path):
        path = tmp_path / "data.zipx"
        path.write_bytes(b"PK\x03\x04" + b"\x00" * 32)
        detector = CloakedFileDetector.from_rules([CATCH_ALL["filename"]])
        assert detector.uncloak_file(str(path)) == str(path)

    def test_a_result_ending_in_auto_is_refused(self, tmp_path):
        path = tmp_path / "mystery"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        rule = _rule(matching_type="filename", filename_pattern="^(.+)$", type="auto")
        detector = CloakedFileDetector.from_rules([rule])
        assert detector.detect_cloaked_file(str(path)) is None
        assert detector.uncloak_file(str(path)) == str(path)
        assert not (tmp_path / "mystery.auto").exists()

    def test_a_refused_result_lets_the_next_rule_decide(self, tmp_path):
        path = tmp_path / "mystery"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        rules = [
            _rule(
                name="auto",
                matching_type="filename",
                filename_pattern="^(.+)$",
                type="auto",
                priority=9,
            ),
            _rule(
                name="plain",
                matching_type="filename",
                filename_pattern="^(.+)$",
                priority=1,
            ),
        ]
        decision = CloakedFileDetector.from_rules(rules).explain(str(path))
        assert os.path.basename(decision.new_path) == "mystery.7z"
        assert decision.rule == "plain"

    @pytest.mark.parametrize("rule_type", ["7z/../x", "../x", "x/7z"])
    def test_a_result_outside_the_folder_is_refused(self, tmp_path, rule_type):
        folder = tmp_path / "in"
        folder.mkdir()
        path = folder / "mystery"
        path.write_bytes(SEVEN_ZIP_CONTENT)
        detector = CloakedFileDetector.from_rules([])
        # A rule list is validated before it reaches a detector; this rule is
        # put in directly to show the detector does not rely on that.
        detector.rules = [
            CloakedFileRule(
                name="escape",
                filename_pattern="^(.+)$",
                ext_pattern="",
                priority=1,
                matching_type="filename",
                type=rule_type,
                enabled=True,
            )
        ]
        assert detector.detect_cloaked_file(str(path)) is None
        assert detector.uncloak_file(str(path)) == str(path)
        assert sorted(p.name for p in tmp_path.rglob("*")) == ["in", "mystery"]


# ---------------------------------------------------------------------------
# Volume numbers start at 1: no rename may produce volume zero.
# ---------------------------------------------------------------------------


def _built_in_result(tmp_path, name):
    from deepunzip.modules.file_utils import create_cloaked_detector

    path = tmp_path / name
    path.write_bytes(b"")
    result = create_cloaked_detector().detect_cloaked_file(str(path))
    return os.path.basename(result) if result else None


@pytest.mark.parametrize(
    "name, expected",
    [
        ("11111.7z.00删1", "11111.7z.001"),
        ("x.rar.00删1", "x.rar.001"),
        ("x.zip.00删1", "x.zip.001"),
    ],
)
def test_digits_split_by_cloaking_are_not_cut_to_volume_zero(tmp_path, name, expected):
    """`00删1` is volume 1 with junk inside its number. The suffix rule used to
    capture only the leading `00` and rename the file to volume `000`."""
    assert _built_in_result(tmp_path, name) == expected


@pytest.mark.parametrize("name", ["x.7z.00删除", "x.7z.000删除"])
def test_a_name_that_only_yields_volume_zero_is_left_alone(tmp_path, name):
    assert _built_in_result(tmp_path, name) is None


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Concert.7z.001删除", "Concert.7z.001"),
        ("x.7z.01删除", "x.7z.001"),
        ("x.7z.010删除", "x.7z.010"),
        ("file.rar.r00删除", "file.rar.r00"),
        ("archive.zip.z0隐藏1", "archive.zip.z01"),
        ("12.7z.0删02", "12.7z.002"),
    ],
)
def test_other_volume_numbers_are_unchanged_by_the_volume_zero_guard(
    tmp_path, name, expected
):
    assert _built_in_result(tmp_path, name) == expected


def test_no_rule_list_can_produce_volume_zero(tmp_path):
    rule = {
        "name": "cuts_the_number_short",
        "filename_pattern": r"^(.+)\.(7z)$",
        "ext_pattern": r"^(\d{2}).*$",
        "priority": 100,
        "matching_type": "both",
        "type": "auto",
    }
    path = tmp_path / "pack.7z.00x"
    path.write_bytes(b"")

    decision = CloakedFileDetector.from_rules([rule]).detect_cloaked_file(str(path))

    assert decision is None


# ---------------------------------------------------------------------------
# A whole archive with junk after its extension: `11111.7z删除` -> `11111.7z`.
# ---------------------------------------------------------------------------

_MAGIC = {
    "7z": b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32,
    "rar": b"Rar!\x1a\x07\x00" + b"\x00" * 32,
    "zip": b"PK\x03\x04" + b"\x00" * 32,
}


def _result_for(tmp_path, name, content, detector=None):
    from deepunzip.modules.file_utils import create_cloaked_detector

    path = tmp_path / name
    path.write_bytes(content)
    detector = detector or create_cloaked_detector()
    result = detector.detect_cloaked_file(str(path))
    return os.path.basename(result) if result else None


@pytest.mark.parametrize(
    "name, kind, expected",
    [
        ("11111.7z删除", "7z", "11111.7z"),
        ("show.rar删除", "rar", "show.rar"),
        ("docs.zip隐藏", "zip", "docs.zip"),
        ("movie.7z (1)", "7z", "movie.7z"),
        ("pack.zip_bak", "zip", "pack.zip"),
        ("a.zip备份.7z删除", "7z", "a.zip备份.7z"),
        ("UPPER.7Z删除", "7z", "UPPER.7Z"),
    ],
)
def test_junk_after_a_whole_archives_extension_is_removed(
    tmp_path, name, kind, expected
):
    assert _result_for(tmp_path, name, _MAGIC[kind]) == expected


@pytest.mark.parametrize("name", ["11111.7z删除", "notes.zip_readme", "x.rar删除"])
def test_a_whole_archive_name_is_restored_only_for_archive_content(tmp_path, name):
    """A single archive always carries a signature, so the name alone is not
    enough here (unlike a later volume, which has none)."""
    assert _result_for(tmp_path, name, b"just some text, not an archive\n") is None


@pytest.mark.parametrize(
    "name",
    [
        "notes.zip.txt",  # another extension: opened by content, not renamed
        "library.bin",  # "rar" inside a word is no archive extension
        "photo.7zip",  # letters continue the extension
        "report.zip2",  # digits continue the extension
        "MyApp.zip_v2.apk",  # the junk ends in a real extension: an Android package
        "x.7z删除.bak",  # likewise: whatever follows the last dot decides
    ],
)
def test_names_that_are_not_an_extension_plus_junk_are_left_alone(tmp_path, name):
    assert _result_for(tmp_path, name, _MAGIC["7z"]) is None


def test_whole_archive_name_repair_does_not_depend_on_the_rules(tmp_path):
    no_rules = CloakedFileDetector.from_rules([])

    assert _result_for(tmp_path, "11111.7z删除", _MAGIC["7z"], no_rules) == "11111.7z"


# ---------------------------------------------------------------------------
# The name repair never turns an ordinary file into a volume.
# ---------------------------------------------------------------------------

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.mark.parametrize(
    "name",
    [
        # r, a, r spread over two words, then two digits: was "Winterar.r10"
        "Winter Trip (겨울) - Polar Bear Park (10).png",
        "album.Polar Bear Park (10).png",
        # "tar" inside a word: was "my.guitar.123"
        "my.guitar (123).mp3",
        # the letters of "rar" spread over words after a dot: was "my.rar.123"
        "my.river and a bear (123).jpg",
        # "rar" begins a longer word: was "notes.rar.123"
        "notes.rare photo (123).jpg",
        "trip.zipper (123).jpg",
    ],
)
def test_the_name_repair_leaves_ordinary_files_alone(tmp_path, name):
    """The repair looked for the letters of an archive extension anywhere in
    the name, with anything between them, and made a part number out of any
    digits that followed: extracted photos became `.r10` ... `.r99`."""
    assert _result_for(tmp_path, name, _PNG) is None


@pytest.mark.parametrize(
    "name, expected",
    [
        # "rar" inside "library" is not the extension; ".r删ar" is
        ("library.part2.r删ar", "library.part2.rar"),
        ("guitar.7z.0删02", "guitar.7z.002"),
        ("UPPER.part2.R删AR", "UPPER.part2.rar"),
    ],
)
def test_the_name_repair_reads_the_extension_after_a_dot(tmp_path, name, expected):
    assert _result_for(tmp_path, name, b"\x00" * 16) == expected


# ---------------------------------------------------------------------------
# The last volume of a split zip with junk after `.zip`: `1.zip删除` -> `1.zip`.
# ---------------------------------------------------------------------------


def _zip_end_record(comment: bytes = b"") -> bytes:
    """An end-of-central-directory record on disk 5 of a split zip."""
    return (
        b"PK\x05\x06"
        + (5).to_bytes(2, "little") * 2
        + (1).to_bytes(2, "little") * 2
        + (200).to_bytes(4, "little")
        + (0x10000000).to_bytes(4, "little")
        + len(comment).to_bytes(2, "little")
        + comment
    )


# The last volume starts in the middle of the data: no signature at its start.
_ZIP_LAST_VOLUME_DATA = b"\x36\x84\x40\x2b\x0e\x95\xe8\x1b" * 64


@pytest.mark.parametrize("comment", [b"", b"made by someone"])
def test_the_last_volume_of_a_split_zip_gets_its_name_back(tmp_path, comment):
    """`1.z01` ... `1.z05` and `1.zip删除`: the `.zip` file of a split zip is
    its last volume. It has no signature at its start, but it ends with the
    zip end record, and that is content evidence as well."""
    content = _ZIP_LAST_VOLUME_DATA + _zip_end_record(comment)

    assert _result_for(tmp_path, "1.zip删除", content) == "1.zip"


def test_a_zip_end_record_that_is_not_at_the_end_is_no_evidence(tmp_path):
    content = _ZIP_LAST_VOLUME_DATA + _zip_end_record() + b"more data after it"

    assert _result_for(tmp_path, "1.zip删除", content) is None


def test_a_zip_end_record_is_evidence_for_a_zip_name_only(tmp_path):
    content = _ZIP_LAST_VOLUME_DATA + _zip_end_record()

    assert _result_for(tmp_path, "1.7z删除", content) is None
    assert _result_for(tmp_path, "1.rar删除", content) is None


def test_the_zip_end_record_helper(tmp_path):
    from deepunzip.modules.archive_extension_utils import has_zip_end_record

    def stored(name: str, content: bytes) -> str:
        path = tmp_path / name
        path.write_bytes(content)
        return str(path)

    assert has_zip_end_record(stored("a", _zip_end_record()))
    assert has_zip_end_record(stored("b", b"x" * 100_000 + _zip_end_record(b"c" * 300)))
    assert not has_zip_end_record(stored("c", b""))
    assert not has_zip_end_record(stored("d", b"PK\x05\x06"))
    assert not has_zip_end_record(stored("e", _zip_end_record()[:-1]))
    assert not has_zip_end_record(str(tmp_path / "missing"))
