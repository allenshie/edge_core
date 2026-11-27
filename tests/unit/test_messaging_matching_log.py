"""matching result 的 log：預設只有第一筆記 INFO，EDGE_MATCHING_RESULT_LOG_ENABLED=1 時每筆都記 INFO。"""
from __future__ import annotations

import logging

import pytest

from edge.config import EdgeConfig
from edge.messaging import MATCHING_BROADCAST_ROUTE, MESSAGING_CLIENT_RESOURCE
from edge.runtime.messaging_runtime import start_messaging_subscriber

LOGGER_NAME = "test.matching_log"
NOTE = "（之後的更新記為 DEBUG；EDGE_MATCHING_RESULT_LOG_ENABLED=1 時每筆都記 INFO）"
PAYLOAD = {
    "schema_version": 1,
    "message_type": "matching_result",
    "generated_at": "2026-06-23T00:00:00Z",
    "camera_matches": {"cam09": [{"local_id": 7, "global_id": "G-7", "class_name": "person"}]},
}


class _FakeMessagingClient:
    def __init__(self) -> None:
        self.subscriptions: dict[str, object] = {}

    def subscribe(self, route_key: str, callback) -> None:
        self.subscriptions[route_key] = callback


class _Context:
    def __init__(self, config: EdgeConfig) -> None:
        self.config = config
        self.logger = logging.getLogger(LOGGER_NAME)
        self._resources: dict[str, object] = {}

    def set_resource(self, key: str, value) -> None:
        self._resources[key] = value

    def get_resource(self, key: str, default=None):
        return self._resources.get(key, default)


def _deliver(monkeypatch, caplog, count: int, log_enabled: str | None):
    monkeypatch.setenv("EDGE_CAMERA_ID", "cam09")
    monkeypatch.setenv("EDGE_PHASE_ENABLED", "0")
    monkeypatch.setenv("EDGE_MATCHING_RESULT_ENABLED", "1")
    if log_enabled is None:
        monkeypatch.delenv("EDGE_MATCHING_RESULT_LOG_ENABLED", raising=False)
    else:
        monkeypatch.setenv("EDGE_MATCHING_RESULT_LOG_ENABLED", log_enabled)
    context = _Context(EdgeConfig())
    client = _FakeMessagingClient()
    context.set_resource(MESSAGING_CLIENT_RESOURCE, client)
    start_messaging_subscriber(context)
    callback = client.subscriptions[MATCHING_BROADCAST_ROUTE]

    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        for _ in range(count):
            callback(PAYLOAD)
    return [(r.levelno, r.getMessage()) for r in caplog.records if r.getMessage().startswith("Matching result update")]


@pytest.mark.parametrize("log_enabled", [None, "0"])
def test_default_logs_first_result_as_info_with_note_and_later_as_debug(monkeypatch, caplog, log_enabled) -> None:
    records = _deliver(monkeypatch, caplog, 3, log_enabled)

    assert records == [
        (logging.INFO, f"Matching result update: camera=cam09 matches=1 version=1{NOTE}"),
        (logging.DEBUG, "Matching result update: camera=cam09 matches=1 version=2"),
        (logging.DEBUG, "Matching result update: camera=cam09 matches=1 version=3"),
    ]


def test_enabled_logs_every_result_as_info_without_note(monkeypatch, caplog) -> None:
    records = _deliver(monkeypatch, caplog, 3, "1")

    assert records == [
        (logging.INFO, f"Matching result update: camera=cam09 matches=1 version={n}") for n in (1, 2, 3)
    ]


def test_parse_failure_still_warns_and_does_not_count_as_first(monkeypatch, caplog) -> None:
    monkeypatch.setenv("EDGE_PHASE_ENABLED", "0")
    monkeypatch.setenv("EDGE_MATCHING_RESULT_ENABLED", "1")
    monkeypatch.delenv("EDGE_MATCHING_RESULT_LOG_ENABLED", raising=False)
    context = _Context(EdgeConfig())
    client = _FakeMessagingClient()
    context.set_resource(MESSAGING_CLIENT_RESOURCE, client)
    start_messaging_subscriber(context)
    callback = client.subscriptions[MATCHING_BROADCAST_ROUTE]

    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        callback([1, 2])  # 不是 mapping，解析失敗
        callback(PAYLOAD)

    levels = [(r.levelno, r.getMessage()) for r in caplog.records if r.name == LOGGER_NAME]
    assert levels[0][0] == logging.WARNING and levels[0][1].startswith("matching result payload parse failed")
    assert levels[1][0] == logging.INFO and levels[1][1].endswith(f"version=1{NOTE}")
