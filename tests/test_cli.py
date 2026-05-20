import json
import os
import sys
import pytest

from src.cli.main import cli


class TestCLIDeploy:
    def test_deploy_missing_manifest_exits_nonzero(self, tmp_path, capsys, monkeypatch):
        missing = str(tmp_path / "nonexistent.yaml")
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", missing])
        with pytest.raises(SystemExit) as exc_info:
            cli()
        assert exc_info.value.code == 2

    def test_deploy_missing_manifest_stderr(self, tmp_path, capsys, monkeypatch):
        missing = str(tmp_path / "nonexistent.yaml")
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", missing])
        with pytest.raises(SystemExit):
            cli()
        captured = capsys.readouterr()
        assert "Manifest not found" in captured.err

    def test_deploy_missing_manifest_no_deploy_output(self, tmp_path, capsys, monkeypatch):
        missing = str(tmp_path / "nonexistent.yaml")
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", missing])
        with pytest.raises(SystemExit):
            cli()
        captured = capsys.readouterr()
        assert "Deploying agent" not in captured.out

    def test_deploy_directory_path_exits_nonzero(self, tmp_path, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", str(tmp_path)])
        with pytest.raises(SystemExit) as exc_info:
            cli()
        assert exc_info.value.code == 2

    def test_deploy_invalid_json_exits_nonzero(self, tmp_path, monkeypatch):
        manifest = tmp_path / "bad.json"
        manifest.write_text("{not valid json}")
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", str(manifest)])
        with pytest.raises(SystemExit) as exc_info:
            cli()
        assert exc_info.value.code == 2

    def test_deploy_valid_manifest_succeeds(self, tmp_path, capsys, monkeypatch):
        manifest = tmp_path / "agent.json"
        manifest.write_text(json.dumps({"name": "test-agent", "version": "1.0"}))
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", str(manifest)])
        with pytest.raises(SystemExit) as exc_info:
            cli()
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "Deploying agent from manifest" in captured.out

    def test_deploy_expands_tilde(self, tmp_path, capsys, monkeypatch, tmp_path_factory):
        manifest = tmp_path / "agent.json"
        manifest.write_text(json.dumps({"name": "test-agent"}))
        home = os.path.expanduser("~")
        rel = os.path.relpath(manifest, home)
        monkeypatch.setattr(sys, "argv", ["ao", "deploy", f"~/{rel}"])
        with pytest.raises(SystemExit) as exc_info:
            cli()
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "Deploying agent from manifest" in captured.out


class TestCLIOutputConvention:
    """Tests for issue #366: errors go to stderr, data goes to stdout."""

    def test_no_command_help_goes_to_stderr(self, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["ao"])
        with pytest.raises(SystemExit):
            cli()
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err != ""

    def test_init_output_goes_to_stdout(self, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["ao", "init", "myproject"])
        cli()
        captured = capsys.readouterr()
        assert "Initializing project: myproject" in captured.out
        assert "Initializing project" not in captured.err

    def test_status_output_goes_to_stdout(self, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["ao", "status"])
        cli()
        captured = capsys.readouterr()
        assert "Checking agent status..." in captured.out
        assert "Checking agent status" not in captured.err

    def test_logs_output_goes_to_stdout(self, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["ao", "logs", "agent-123"])
        cli()
        captured = capsys.readouterr()
        assert "Fetching logs for agent: agent-123" in captured.out
        assert "Fetching logs" not in captured.err
