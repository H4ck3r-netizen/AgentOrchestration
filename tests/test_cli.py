"""Tests for the CLI module."""

import os
import sys
import tempfile
import pytest
from unittest.mock import patch

# Add the project root to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli.main import cli


class TestDeployCommand:
    """Tests for the deploy command."""

    def test_deploy_with_missing_manifest(self, capsys):
        """Deploy should fail with non-zero exit when manifest doesn't exist."""
        with pytest.raises(SystemExit) as exc_info:
            with patch("sys.argv", ["ao", "deploy", "/nonexistent/path/manifest.yaml"]):
                cli()
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Error" in captured.err
        assert "not found" in captured.err

    def test_deploy_with_existing_manifest(self, capsys):
        """Deploy should succeed when manifest file exists."""
        with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as f:
            f.write(b"test: true")
            manifest_path = f.name

        try:
            with patch("sys.argv", ["ao", "deploy", manifest_path]):
                cli()
            captured = capsys.readouterr()
            assert "Deploying agent from manifest" in captured.out
        finally:
            os.unlink(manifest_path)

    def test_deploy_with_directory_instead_of_file(self, capsys):
        """Deploy should fail when path is a directory, not a file."""
        with pytest.raises(SystemExit) as exc_info:
            with patch("sys.argv", ["ao", "deploy", "/tmp"]):
                cli()
        assert exc_info.value.code == 1
