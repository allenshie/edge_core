"""build_context() 建立的 MonitoringClient 不帶 endpoint；EdgeConfig 不再有 monitor 相關欄位。"""
from __future__ import annotations

import dataclasses
import logging
import warnings

import pytest
import smart_workflow

import edge.main as edge_main
from edge.config import EdgeConfig

MONITOR_KEYS = ("MONITOR_ENDPOINT", "EDGE_MONITOR_SERVICE_NAME", "MONITOR_SERVICE_NAME")


def _set_monitor_env(monkeypatch, configured: bool) -> None:
    for key in MONITOR_KEYS:
        monkeypatch.delenv(key, raising=False)
    if configured:
        monkeypatch.setenv("MONITOR_ENDPOINT", "http://monitor.invalid:9400")
        monkeypatch.setenv("EDGE_MONITOR_SERVICE_NAME", "edge-x")
        monkeypatch.setenv("MONITOR_SERVICE_NAME", "edge-y")


@pytest.mark.parametrize("configured", [False, True], ids=["unset", "set"])
def test_build_context_creates_client_without_endpoint(monkeypatch, configured: bool) -> None:
    _set_monitor_env(monkeypatch, configured)
    calls: list[tuple[tuple, dict]] = []

    class _Recorder:
        def __init__(self, *args, **kwargs) -> None:
            calls.append((args, kwargs))

    monkeypatch.setattr(edge_main, "MonitoringClient", _Recorder)

    context = edge_main.build_context(EdgeConfig())

    assert calls == [((None,), {})]
    assert isinstance(context.monitor, _Recorder)


@pytest.mark.parametrize("configured", [False, True], ids=["unset", "set"])
def test_build_context_does_not_emit_deprecation(monkeypatch, caplog, configured: bool) -> None:
    if not hasattr(smart_workflow.MonitoringClient, "heartbeat"):
        pytest.skip("需要實際安裝的 smart_workflow（目前是 conftest 的替身）")
    _set_monitor_env(monkeypatch, configured)

    with warnings.catch_warnings(record=True) as caught, caplog.at_level(logging.WARNING):
        warnings.simplefilter("always")
        context = edge_main.build_context(EdgeConfig())

    assert context.monitor.monitor_endpoint is None
    assert [w for w in caught if issubclass(w.category, DeprecationWarning)] == []
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_edge_config_has_no_monitor_fields() -> None:
    names = {f.name for f in dataclasses.fields(EdgeConfig)}

    assert "monitor_endpoint" not in names
    assert "monitor_service_name" not in names
