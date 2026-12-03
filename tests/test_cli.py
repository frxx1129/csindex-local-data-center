"""Offline contract tests for the command-line adapter."""

import json
from pathlib import Path

import pytest

from csindex_local import cli
from csindex_local.config import AppConfig
from csindex_local.db import Database
from csindex_local.models import IndexRecord


@pytest.fixture
def initialized_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    config = AppConfig.default(tmp_path)
    config.save(tmp_path / "config.json")
    database = Database(Path(config.data_dir) / "csindex.db")
    database.initialize()
    database.upsert_indices(
        [IndexRecord("000300", "沪深300", "是", {}), IndexRecord("000905", "中证500", "是", {})]
    )
    monkeypatch.setenv("CSINDEX_LOCAL_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture
def cli_runner(monkeypatch: pytest.MonkeyPatch):
    def run(argv: list[str]):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = cli.main(argv)
        return type(
            "Result",
            (),
            {"exit_code": exit_code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()},
        )()

    return run


def test_status_returns_json(cli_runner, initialized_app):
    result = cli_runner(["status", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert {"indices", "snapshots", "pending_tasks"} <= payload.keys()


def test_crawl_accepts_2000_scope(cli_runner, initialized_app):
    result = cli_runner(["crawl", "--scope", "2000", "--mode", "missing", "--dry-run"])
    assert result.exit_code == 0
    assert "将创建" in result.stdout


def test_code_file_scope_uses_content_digest(tmp_path: Path):
    code_file = tmp_path / "codes.txt"
    code_file.write_text("000300\n000905\n", encoding="utf-8")
    selection, scope_id, expected = cli._scope_selection(str(code_file), tmp_path)
    assert scope_id.startswith("codes:")
    assert len(scope_id.split(":", 1)[1]) == 12
    assert selection.value == ("000300", "000905")
    assert expected == 2


def test_reset_running_is_offline(cli_runner, initialized_app):
    result = cli_runner(["reset-running"])
    assert result.exit_code == 0
    assert "重置" in result.stdout


def test_help_and_invalid_arguments_return_codes(cli_runner):
    help_result = cli_runner(["--help"])
    invalid_result = cli_runner(["not-a-command"])
    assert help_result.exit_code == 0
    assert invalid_result.exit_code == 2


def test_init_uses_relative_config_and_creates_data_in_selected_folder(cli_runner, tmp_path):
    root = tmp_path / "桌面 测试" / "中证指数"
    result = cli_runner(["init", "--root", str(root)])

    assert result.exit_code == 0, result.stderr
    config = AppConfig.load(root / "config.json")
    assert config.data_dir == "data"
    assert config.export_dir == "exports"
    assert (root / "data" / "csindex.db").is_file()
    assert (root / "exports").is_dir()


def test_nuitka_onefile_uses_launcher_directory(monkeypatch: pytest.MonkeyPatch):
    from types import SimpleNamespace

    exe_dir = Path(r"C:\Users\测试用户\Desktop\中证指数")
    monkeypatch.setattr(cli, "__compiled__", SimpleNamespace(containing_dir=str(exe_dir)), raising=False)
    monkeypatch.setattr(cli.sys, "executable", r"C:\Temp\onefile_123\csindex.exe")

    assert cli._source_root() == exe_dir.resolve()


def test_other_frozen_build_uses_executable_directory(monkeypatch: pytest.MonkeyPatch):
    exe_dir = Path(r"E:\apps\csindex")
    monkeypatch.delattr(cli, "__compiled__", raising=False)
    monkeypatch.setattr(cli.sys, "frozen", True, raising=False)
    monkeypatch.setattr(cli.sys, "executable", str(exe_dir / "csindex.exe"))

    assert cli._source_root() == exe_dir.resolve()


def test_status_missing_database_returns_four_without_creating_it(
    cli_runner, tmp_path: Path
):
    config = AppConfig.default(tmp_path)
    config.save(tmp_path / "config.json")
    database_path = Path(config.data_dir) / "csindex.db"
    assert not database_path.exists()
    result = cli_runner(["status", "--json", "--root", str(tmp_path)])
    assert result.exit_code == 4
    assert not database_path.exists()
