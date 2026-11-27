"""布林環境變數的解析：config.py、HealthSettings、is_health_enabled 都用同一套規則。

1/true/yes/on 為開啟、0/false/no/off 為關閉（去空白、不分大小寫）；未設定、空白與無法辨識的值用預設值。
"""
from __future__ import annotations

import pytest

from edge.config import load_config
from edge.env_rules import KEYS, parse_bool
from edge.runtime.health_runtime import is_health_enabled
from edge.runtime.health_settings import HealthSettings

CONFIG_BOOLS = {
    "EDGE_VISUAL_SHOW_TRACK_INFO": lambda c: c.overlay.show_track_info,
    "EDGE_VISUAL_SHOW_SCORE_INFO": lambda c: c.overlay.show_score_info,
    "EDGE_PUBLISH_ENABLED": lambda c: c.publish.enabled,
    "EDGE_MQTT_AUTH_ENABLED": lambda c: c.mqtt.auth_enabled,
    "EDGE_PHASE_ENABLED": lambda c: c.phase_messaging.enabled,
    "EDGE_MATCHING_RESULT_ENABLED": lambda c: c.matching_result.enabled,
    "EDGE_MATCHING_RESULT_LOG_ENABLED": lambda c: c.matching_result.log_enabled,
    "EDGE_FILE_LOOP": lambda c: c.ingestion.file.loop,
    "EDGE_STREAMING_ENABLED": lambda c: c.streaming.enabled,
    "EDGE_STREAMING_RECORD_ENABLED": lambda c: c.streaming.recording.enabled,
}
HEALTH_BOOLS = {
    "EDGE_HEALTH_ENABLED": lambda s: s.enabled,
    "EDGE_HEALTH_EXIT_ON_FAILURE": lambda s: s.exit_on_failure,
}

# (值, 預期)：None 表示用該鍵的預設值。
ROWS = [
    ("off", False), ("OFF", False),
    ("", None),
    (" 0", False), ("1 ", True), (" No ", False),
    ("ture", None), ("enable", None),
    ("yes", True), ("On", True), ("false", False),
]


def _default(name: str) -> bool:
    return parse_bool(KEYS[name].default, False)


def _expected(name: str, expected: bool | None) -> bool:
    return _default(name) if expected is None else expected


def test_config_reads_ten_bool_keys() -> None:
    assert sorted(CONFIG_BOOLS) == sorted(n for n, s in KEYS.items() if s.type == "bool" and s.category not in {"E", "H"}
                                         and n not in HEALTH_BOOLS)


@pytest.mark.parametrize(("value", "expected"), ROWS)
@pytest.mark.parametrize("name", sorted(CONFIG_BOOLS))
def test_config_bool(monkeypatch, name: str, value: str, expected: bool | None) -> None:
    monkeypatch.setenv(name, value)

    assert CONFIG_BOOLS[name](load_config()) is _expected(name, expected)


@pytest.mark.parametrize(("value", "expected"), ROWS)
@pytest.mark.parametrize("name", sorted(HEALTH_BOOLS))
def test_health_settings_bool(name: str, value: str, expected: bool | None) -> None:
    assert HEALTH_BOOLS[name](HealthSettings.from_env({name: value})) is _expected(name, expected)


@pytest.mark.parametrize(("value", "expected"), ROWS + [(None, None)])
def test_health_server_switch(monkeypatch, value: str | None, expected: bool | None) -> None:
    if value is None:
        monkeypatch.delenv("EDGE_HEALTH_SERVER_ENABLED", raising=False)
    else:
        monkeypatch.setenv("EDGE_HEALTH_SERVER_ENABLED", value)

    assert is_health_enabled() is (False if expected is None else expected)
