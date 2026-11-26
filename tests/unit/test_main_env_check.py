"""edge 啟動時的環境變數檢查：在 load_config() 之前記錄，只記 log、不改變啟動結果。"""
from __future__ import annotations

import logging
import os

import pytest

import edge.main as edge_main
from edge.env_rules import all_keys

CLEAN = {
    "EDGE_CAMERA_ID": "cam07",
    "EDGE_RTSP_URL": "rtsp://example.invalid/stream",
    "EDGE_MQTT_HOST": "broker.invalid",
}


class _Stop(Exception):
    pass


@pytest.fixture
def clean_env(monkeypatch):
    for key in list(os.environ):
        if key in all_keys() or key.startswith("EDGE_"):
            monkeypatch.delenv(key)
    for key, value in CLEAN.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(edge_main, "setup_logging", lambda: None)

    def stop():
        raise _Stop

    monkeypatch.setattr(edge_main, "load_config", stop)
    return monkeypatch


def _env_records(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == "edge.env"]


def test_warnings_are_logged_before_load_config(clean_env, caplog) -> None:
    clean_env.setenv("EDGE_MQTT_PASWORD", "hunter2-Secret")
    clean_env.setenv("EDGE_MODE_SERVER_PORT", "9100")

    with caplog.at_level(logging.INFO, logger="edge.env"), pytest.raises(_Stop):
        edge_main.main()

    records = _env_records(caplog)
    assert [r.levelno for r in records] == [logging.WARNING] * 3
    assert "2 項警告" in records[0].getMessage() and "docs/ENV.md" in records[0].getMessage()
    assert records[1].getMessage().startswith("EDGE_MODE_SERVER_PORT: ")
    assert records[2].getMessage().startswith("EDGE_MQTT_PASWORD: ")
    assert all("hunter2" not in r.getMessage() for r in records)


def test_clean_env_logs_one_info_line(clean_env, caplog) -> None:
    with caplog.at_level(logging.DEBUG, logger="edge.env"), pytest.raises(_Stop):
        edge_main.main()

    records = _env_records(caplog)
    assert [r.levelno for r in records] == [logging.INFO]
    assert f"{len(CLEAN)} 個鍵" in records[0].getMessage()


def test_check_does_not_block_startup(clean_env, monkeypatch, caplog) -> None:
    clean_env.setenv("EDGE_STREAMING_ENABLED", "ture")
    ran: list[object] = []
    monkeypatch.setattr(edge_main, "load_config", lambda: "config")
    monkeypatch.setattr(edge_main, "run_daemon", ran.append)

    with caplog.at_level(logging.INFO, logger="edge.env"):
        edge_main.main()

    assert ran == ["config"]
    assert any(r.levelno == logging.WARNING for r in _env_records(caplog))


def test_check_failure_does_not_block_startup(clean_env, monkeypatch, caplog) -> None:
    def broken(env):
        raise RuntimeError("bug")

    monkeypatch.setattr(edge_main, "check_env", broken)

    with caplog.at_level(logging.INFO, logger="edge.env"), pytest.raises(_Stop):
        edge_main.main()

    assert [r.levelno for r in _env_records(caplog)] == [logging.ERROR]
