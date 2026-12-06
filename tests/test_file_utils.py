"""Unit tests for file_utils module."""

import os
import tempfile
import shutil
import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

import deepunzip.modules.file_utils as fu


class TestReadDir:
    """Tests for read_dir function."""

    def setup_method(self):
        """Set up test directory structure."""
        self.test_dir = tempfile.mkdtemp()
        self.sub_dir = os.path.join(self.test_dir, "subdir")
        os.makedirs(self.sub_dir)

        # Create test files
        self.test_files = [
            os.path.join(self.test_dir, "file1.txt"),
            os.path.join(self.test_dir, "file2.zip"),
            os.path.join(self.sub_dir, "nested.7z"),
        ]
        for file_path in self.test_files:
            with open(file_path, "w") as f:
                f.write("test content")

    def teardown_method(self):
        """Clean up test directory."""
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_read_directory(self):
        """Test reading files from a directory."""
        result = fu.read_dir([self.test_dir])
        assert len(result) >= 3  # Should include all test files
        assert any("file1.txt" in path for path in result)
        assert any("file2.zip" in path for path in result)
        assert any("nested.7z" in path for path in result)

    def test_read_directory_skips_output_and_work_directories(self):
        """Leftover work directories and the output folder are never inputs."""
        for folder in ("temp.deepunzip-abc123", "unzipped"):
            os.makedirs(os.path.join(self.test_dir, folder, "deep"))
            with open(os.path.join(self.test_dir, folder, "deep", "x.7z"), "w") as f:
                f.write("x")
        result = fu.read_dir([self.test_dir])
        assert not any("temp.deepunzip-" in path for path in result)
        assert not any(os.sep + "unzipped" + os.sep in path for path in result)
        assert any("nested.7z" in path for path in result)

    def test_read_directory_skips_the_rename_history_file(self):
        """A leftover rename-history file is the tool's own state, not input."""
        from deepunzip.modules.rename_history import HISTORY_FILENAME

        with open(os.path.join(self.test_dir, HISTORY_FILENAME), "w") as f:
            f.write("{}")
        result = fu.read_dir([self.test_dir])
        assert not any(HISTORY_FILENAME in path for path in result)
        assert any("file1.txt" in path for path in result)

    def test_read_individual_files(self):
        """Test reading individual file paths."""
        result = fu.read_dir(self.test_files)
        assert len(result) == 3
        for file_path in self.test_files:
            assert file_path in result

    def test_mixed_files_and_directories(self):
        """Test reading mix of files and directories."""
        paths = [self.test_dir, self.test_files[0]]
        result = fu.read_dir(paths)
        assert self.test_files[0] in result
        # Directory contents should also be included
        assert any("file2.zip" in path for path in result)

    def test_nonexistent_paths(self):
        """Test handling of nonexistent paths."""
        # read_dir includes non-directory paths in result regardless of existence
        result = fu.read_dir(["/nonexistent/path"])
        assert result == [
            "/nonexistent/path"
        ]  # Function adds non-directory paths as-is

    def test_empty_input(self):
        """Test with empty input list."""
        result = fu.read_dir([])
        assert result == []


class TestRenameFile:
    """Tests for rename_file function."""

    def setup_method(self):
        """Set up test files."""
        self.test_dir = tempfile.mkdtemp()
        self.source_file = os.path.join(self.test_dir, "source.txt")
        self.target_file = os.path.join(self.test_dir, "target.txt")

        with open(self.source_file, "w") as f:
            f.write("test content")

    def teardown_method(self):
        """Clean up test files."""
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_successful_rename(self):
        """Test successful file rename."""
        result = fu.rename_file(self.source_file, self.target_file)
        assert result is True
        assert os.path.exists(self.target_file)
        assert not os.path.exists(self.source_file)

    def test_rename_nonexistent_file(self):
        """Test renaming a nonexistent file."""
        callback_mock = Mock()
        result = fu.rename_file("/nonexistent/file", self.target_file, callback_mock)
        assert result is False
        callback_mock.assert_called_once()
        assert "Error renaming file" in callback_mock.call_args[0][0]

    def test_rename_with_error_callback(self):
        """Test rename with error callback."""
        # Make target directory read-only to cause permission error
        callback_mock = Mock()
        readonly_dir = os.path.join(self.test_dir, "readonly")
        os.makedirs(readonly_dir)

        with patch("os.rename", side_effect=PermissionError("Permission denied")):
            result = fu.rename_file(
                self.source_file, os.path.join(readonly_dir, "test.txt"), callback_mock
            )
            assert result is False
            callback_mock.assert_called_once()
            assert "Permission denied" in callback_mock.call_args[0][0]


class TestSafeRemove:
    """Tests for safe_remove function."""

    def setup_method(self):
        """Set up test files."""
        self.test_dir = tempfile.mkdtemp()
        self.test_file = os.path.join(self.test_dir, "test.txt")

        with open(self.test_file, "w") as f:
            f.write("test content")

    def teardown_method(self):
        """Clean up test files."""
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch("deepunzip.modules.file_utils.send2trash")
    def test_remove_to_recycle_bin(self, mock_send2trash):
        """Test removing file to recycle bin."""
        result = fu.safe_remove(self.test_file, use_recycle_bin=True)
        assert result is True
        mock_send2trash.assert_called_once_with(self.test_file)

    def test_permanent_remove(self):
        """Test permanent file removal."""
        result = fu.safe_remove(self.test_file, use_recycle_bin=False)
        assert result is True
        assert not os.path.exists(self.test_file)

    def test_permanent_remove_of_a_folder(self):
        """A folder is removed with everything in it."""
        folder = os.path.join(self.test_dir, "work", "sub")
        os.makedirs(folder)
        Path(folder, "partial.txt").write_text("x")
        result = fu.safe_remove(os.path.dirname(folder), use_recycle_bin=False)
        assert result is True
        assert not os.path.exists(os.path.dirname(folder))

    def test_remove_nonexistent_file(self):
        """Test removing nonexistent file."""
        result = fu.safe_remove("/nonexistent/file")
        assert result is False

    def test_remove_with_error_callback(self):
        """Test remove with error callback."""
        callback_mock = Mock()

        with patch("os.remove", side_effect=PermissionError("Permission denied")):
            result = fu.safe_remove(
                self.test_file, use_recycle_bin=False, error_callback=callback_mock
            )
            assert result is False
            callback_mock.assert_called_once()
            assert "Permission denied" in callback_mock.call_args[0][0]


class TestMoveFilesPreservingStructure:
    """Tests for move_files_preserving_structure function."""

    def setup_method(self):
        """Set up test directory structure."""
        self.source_dir = tempfile.mkdtemp()
        self.dest_dir = tempfile.mkdtemp()

        # Create nested directory structure
        self.subdir = os.path.join(self.source_dir, "subdir")
        os.makedirs(self.subdir)

        # Create test files
        self.test_files = [
            os.path.join(self.source_dir, "file1.txt"),
            os.path.join(self.subdir, "file2.txt"),
        ]

        for file_path in self.test_files:
            with open(file_path, "w") as f:
                f.write("test content")

    def teardown_method(self):
        """Clean up test directories."""
        shutil.rmtree(self.source_dir, ignore_errors=True)
        shutil.rmtree(self.dest_dir, ignore_errors=True)

    def test_move_files_basic(self):
        """Test basic file moving with structure preservation."""
        result = fu.move_files_preserving_structure(
            self.test_files, self.source_dir, self.dest_dir
        )

        assert len(result) == 2
        assert "file1.txt" in result
        assert (
            os.path.join("subdir", "file2.txt") in result
            or "subdir/file2.txt" in result
        )

        # Check that files were actually moved
        assert os.path.exists(os.path.join(self.dest_dir, "file1.txt"))
        assert os.path.exists(os.path.join(self.dest_dir, "subdir", "file2.txt"))

        # Source files should be gone
        assert not os.path.exists(self.test_files[0])
        assert not os.path.exists(self.test_files[1])

    def test_move_with_callbacks(self):
        """Test moving with progress and success callbacks."""
        progress_callback = Mock()
        success_callback = Mock()

        result = fu.move_files_preserving_structure(
            self.test_files,
            self.source_dir,
            self.dest_dir,
            verbose=True,
            progress_callback=progress_callback,
            success_callback=success_callback,
        )

        assert len(result) == 2
        assert progress_callback.call_count == 2  # Called for each file
        assert success_callback.call_count == 2  # Called for each successful move

    def test_move_with_duplicate_handling(self):
        """Test handling of duplicate filenames."""
        # Create a file in destination that would conflict
        dest_file = os.path.join(self.dest_dir, "file1.txt")
        with open(dest_file, "w") as f:
            f.write("existing content")

        result = fu.move_files_preserving_structure(
            [self.test_files[0]], self.source_dir, self.dest_dir  # Just move one file
        )

        assert len(result) == 1
        # Should have created file1_1.txt or similar
        assert any(
            os.path.exists(os.path.join(self.dest_dir, f"file1_{i}.txt"))
            for i in range(1, 5)
        )

    def test_move_nonexistent_files(self):
        """Test moving nonexistent files."""
        error_callback = Mock()

        result = fu.move_files_preserving_structure(
            ["/nonexistent/file.txt"],
            self.source_dir,
            self.dest_dir,
            error_callback=error_callback,
        )

        assert len(result) == 0
        # Error callback should not be called for nonexistent files (they're just skipped)

    def test_move_with_permission_error(self):
        """Test handling permission errors during move."""
        error_callback = Mock()

        with patch("shutil.move", side_effect=PermissionError("Permission denied")):
            result = fu.move_files_preserving_structure(
                self.test_files,
                self.source_dir,
                self.dest_dir,
                error_callback=error_callback,
            )

            assert len(result) == 0  # No files successfully moved
            assert error_callback.call_count == 2  # Error called for each file


class TestOutputPathNormalization:
    def test_normalize_numeric_only_folder(self):
        assert (
            fu.normalize_output_relative_path(os.path.join("1", "aaa.jpg")) == "aaa.jpg"
        )

    def test_normalize_numeric_symbol_folder_chain(self):
        assert (
            fu.normalize_output_relative_path(os.path.join("1", "5555+", "222.jpg"))
            == "222.jpg"
        )

    def test_date_folder_is_not_flattened(self):
        assert fu.normalize_output_relative_path(
            os.path.join("2024-01-01", "aaa.jpg")
        ) == os.path.join("2024-01-01", "aaa.jpg")

    def test_meaningful_prefix_stops_flattening(self):
        assert fu.normalize_output_relative_path(
            os.path.join("photos", "1", "aaa.jpg")
        ) == os.path.join("photos", "1", "aaa.jpg")

    def test_only_leading_meaningless_folders_are_flattened(self):
        assert fu.normalize_output_relative_path(
            os.path.join("1", "photos", "1", "aaa.jpg")
        ) == os.path.join("photos", "1", "aaa.jpg")

    def test_move_files_preserving_structure_flattens_meaningless_prefix(
        self, tmp_path
    ):
        src_root = tmp_path / "src"
        dest_root = tmp_path / "unzipped"
        (src_root / "1").mkdir(parents=True, exist_ok=True)
        dest_root.mkdir(parents=True, exist_ok=True)

        src_file = src_root / "1" / "aaa.jpg"
        src_file.write_bytes(b"aaa")

        moved = fu.move_files_preserving_structure(
            [str(src_file)],
            source_root=str(src_root),
            destination_root=str(dest_root),
        )

        assert moved == [os.path.join("aaa.jpg")]
        assert (dest_root / "aaa.jpg").exists()

    def test_move_files_preserving_structure_only_flattens_leading_meaningless(
        self, tmp_path
    ):
        src_root = tmp_path / "src"
        dest_root = tmp_path / "unzipped"
        (src_root / "1" / "photos" / "1").mkdir(parents=True, exist_ok=True)
        dest_root.mkdir(parents=True, exist_ok=True)

        src_file = src_root / "1" / "photos" / "1" / "aaa.jpg"
        src_file.write_bytes(b"aaa")

        moved = fu.move_files_preserving_structure(
            [str(src_file)],
            source_root=str(src_root),
            destination_root=str(dest_root),
        )

        assert moved == [os.path.join("photos", "1", "aaa.jpg")]
        assert (dest_root / "photos" / "1" / "aaa.jpg").exists()

    def test_move_files_preserving_structure_keeps_date_folder(self, tmp_path):
        src_root = tmp_path / "src"
        dest_root = tmp_path / "unzipped"
        (src_root / "2024-01-01").mkdir(parents=True, exist_ok=True)
        dest_root.mkdir(parents=True, exist_ok=True)

        src_file = src_root / "2024-01-01" / "aaa.jpg"
        src_file.write_bytes(b"aaa")

        fu.move_files_preserving_structure(
            [str(src_file)],
            source_root=str(src_root),
            destination_root=str(dest_root),
        )

        assert (dest_root / "2024-01-01" / "aaa.jpg").exists()

    def test_collisions_are_handled_after_flattening(self, tmp_path):
        src_root = tmp_path / "src"
        dest_root = tmp_path / "unzipped"
        (src_root / "1").mkdir(parents=True, exist_ok=True)
        (src_root / "2").mkdir(parents=True, exist_ok=True)
        dest_root.mkdir(parents=True, exist_ok=True)

        f1 = src_root / "1" / "aaa.jpg"
        f2 = src_root / "2" / "aaa.jpg"
        f1.write_bytes(b"one")
        f2.write_bytes(b"two")

        fu.move_files_preserving_structure(
            [str(f1), str(f2)],
            source_root=str(src_root),
            destination_root=str(dest_root),
        )

        files = sorted(p.name for p in dest_root.iterdir() if p.is_file())
        assert "aaa.jpg" in files
        assert any(name.startswith("aaa_") and name.endswith(".jpg") for name in files)
        assert len(files) == 2


if __name__ == "__main__":
    pytest.main([__file__])
