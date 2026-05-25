"""Tests for CLI deploy exit code propagation."""

import sys
import os
import tempfile
import json
from io import StringIO
from unittest.mock import patch

import pytest

from src.cli.main import cli, _cmd_deploy, _cmd_init, _cmd_status, _cmd_logs


class TestDeployExitCodes:
    """Regression tests for #4032 - Propagate deploy failure exit codes."""

    def test_deploy_returns_0_on_success(self, tmp_path):
        """Deploy with a valid manifest should return exit code 0."""
        manifest = tmp_path / "agent.json"
        manifest.write_text(json.dumps({"name": "test-agent", "version": "1.0"}))
        args = type('Args', (), {'manifest': str(manifest)})()
        assert _cmd_deploy(args) == 0

    def test_deploy_returns_1_on_missing_file(self):
        """Deploy with a missing manifest file should return exit code 1."""
        args = type('Args', (), {'manifest': '/nonexistent/path/manifest.json'})()
        assert _cmd_deploy(args) == 1

    def test_deploy_returns_1_on_invalid_json(self, tmp_path):
        """Deploy with invalid JSON manifest should return exit code 1."""
        manifest = tmp_path / "bad.json"
        manifest.write_text("{invalid json content!!!")
        args = type('Args', (), {'manifest': str(manifest)})()
        assert _cmd_deploy(args) == 1

    def test_deploy_returns_1_on_empty_file(self, tmp_path):
        """Deploy with empty manifest file should return exit code 1."""
        manifest = tmp_path / "empty.json"
        manifest.write_text("")
        args = type('Args', (), {'manifest': str(manifest)})()
        assert _cmd_deploy(args) == 1

    def test_init_returns_0(self):
        """Init command should return exit code 0."""
        args = type('Args', (), {'name': 'test-project'})()
        assert _cmd_init(args) == 0

    def test_status_returns_0(self):
        """Status command should return exit code 0."""
        args = type('Args', (), {})()
        assert _cmd_status(args) == 0

    def test_logs_returns_0(self):
        """Logs command should return exit code 0."""
        args = type('Args', (), {'agent_id': 'agent-123'})()
        assert _cmd_logs(args) == 0


class TestCliIntegration:
    """Integration tests for CLI exit code propagation."""

    def test_cli_deploy_missing_manifest_exits_1(self):
        """CLI deploy with missing manifest should exit with code 1."""
        with pytest.raises(SystemExit) as exc_info:
            with patch.object(sys, 'argv', ['ao', 'deploy', '/nonexistent/manifest.json']):
                cli()
        assert exc_info.value.code == 1

    def test_cli_deploy_valid_manifest_exits_0(self, tmp_path):
        """CLI deploy with valid manifest should exit with code 0."""
        manifest = tmp_path / "agent.json"
        manifest.write_text(json.dumps({"name": "test", "version": "1.0"}))
        with pytest.raises(SystemExit) as exc_info:
            with patch.object(sys, 'argv', ['ao', 'deploy', str(manifest)]):
                cli()
        assert exc_info.value.code == 0

    def test_cli_init_exits_0(self):
        """CLI init should exit with code 0."""
        with pytest.raises(SystemExit) as exc_info:
            with patch.object(sys, 'argv', ['ao', 'init', 'my-project']):
                cli()
        assert exc_info.value.code == 0

    def test_cli_no_command_exits_1(self):
        """CLI with no command should exit with code 1."""
        with pytest.raises(SystemExit) as exc_info:
            with patch.object(sys, 'argv', ['ao']):
                cli()
        assert exc_info.value.code == 1
