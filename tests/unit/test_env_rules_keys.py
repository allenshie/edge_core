"""環境變數鍵清單（edge.env_rules.keys）和程式、文件、範本一致。"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from edge.env_rules import KEYS, KeySpec, all_keys, parse_bool, register
from edge.env_rules import keys as keys_module

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
ENV_RULES = SRC / "edge" / "env_rules"
KEY_RE = re.compile(r"^(EDGE|INFERENCE|INGESTION|PUBLISH|STREAMING|INTEGRATION|MONITOR)_[A-Z0-9_]+$")
# 列在清單裡、但程式不讀的鍵（由 systemd unit 或映像設定，給外部工具檢查範本用）。
NOT_READ_BY_CODE = {"OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"}


def _constants(paths) -> set[str]:
    found: set[str] = set()
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
    return found


def _src_files() -> list[Path]:
    return [p for p in SRC.rglob("*.py") if ENV_RULES not in p.parents]


def _category(name: str) -> str:
    return KEYS[name].category


def test_every_env_like_constant_in_src_is_listed() -> None:
    missing = sorted(c for c in _constants(_src_files()) if KEY_RE.match(c) and c not in KEYS)

    assert missing == []


def test_listed_keys_are_read_by_src_and_removed_keys_are_not() -> None:
    constants = _constants(_src_files())
    unread = sorted(n for n, s in KEYS.items() if s.category != "H" and n not in NOT_READ_BY_CODE and n not in constants)
    removed_but_read = sorted(n for n, s in KEYS.items() if s.category == "H" and n in constants)

    assert unread == []
    assert removed_but_read == []


def test_key_counts_per_category() -> None:
    counts: dict[str, int] = {}
    for spec in KEYS.values():
        counts[spec.category] = counts.get(spec.category, 0) + 1

    assert counts["G"] == 4 and counts["H"] == 8
    assert len(KEYS) == 120


def test_legacy_names_point_to_listed_keys() -> None:
    for spec in KEYS.values():
        if spec.replaced_by:
            assert spec.replaced_by in KEYS and _category(spec.replaced_by) not in {"G", "H"}


def test_register_adds_keys_and_rejects_conflicts(monkeypatch) -> None:
    monkeypatch.setattr(keys_module, "_REGISTERED", {})
    spec = KeySpec("EDGE_LAUNCHER_ONLY", "str", "D")

    register(spec)
    register(spec)  # 同內容重複註冊沒有作用

    assert all_keys()["EDGE_LAUNCHER_ONLY"] is spec
    with pytest.raises(ValueError, match="EDGE_LAUNCHER_ONLY"):
        register(KeySpec("EDGE_LAUNCHER_ONLY", "int", "D"))
    with pytest.raises(ValueError, match="EDGE_CAMERA_ID"):
        register(KeySpec("EDGE_CAMERA_ID", "str", "D"))
    assert "EDGE_LAUNCHER_ONLY" not in KEYS


def test_keyspec_rejects_inconsistent_fields() -> None:
    with pytest.raises(ValueError):
        KeySpec("EDGE_X", "enum", "F")
    with pytest.raises(ValueError):
        KeySpec("EDGE_X", "str", "G")
    with pytest.raises(ValueError):
        KeySpec("EDGE_X", "text", "F")


def test_import_does_not_load_edge_config_or_dependencies() -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import edge.env_rules; "
        "print(','.join(m for m in ('edge.config', 'numpy', 'smart_workflow', 'smart_messaging_core') "
        "if m in sys.modules))"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code, str(SRC)], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == ""


# --- 預設值：清單和 config.py、health_settings.py 一致 ---

def _int(value) -> int:
    return int(value)


CONFIG_GETTERS = {
    "EDGE_CAMERA_ID": lambda c: c.camera.camera_id,
    "EDGE_MODEL_NAME": lambda c: c.model.name,
    "EDGE_MODEL_PATH": lambda c: c.model.weights_path,
    "EDGE_CONF_THRESHOLD": lambda c: c.model.confidence_threshold,
    "EDGE_TRACKER_CONFIG": lambda c: c.model.tracker_config,
    "EDGE_VISUAL_SHOW_TRACK_INFO": lambda c: c.overlay.show_track_info,
    "EDGE_VISUAL_SHOW_SCORE_INFO": lambda c: c.overlay.show_score_info,
    "EDGE_RTSP_URL": lambda c: c.ingestion.rtsp.url,
    "EDGE_RTSP_DROP_FRAMES": lambda c: c.ingestion.rtsp.drop_frames,
    "EDGE_RTSP_RECONNECT": lambda c: c.ingestion.rtsp.reconnect_seconds,
    "EDGE_RTSP_FPS": lambda c: c.ingestion.rtsp.fps,
    "EDGE_RTSP_DECODER": lambda c: c.ingestion.rtsp.decoder,
    "EDGE_RTSP_TRANSPORT": lambda c: c.ingestion.rtsp.transport,
    "EDGE_RTSP_FFMPEG_BIN": lambda c: c.ingestion.rtsp.ffmpeg_bin,
    "EDGE_RTSP_FFMPEG_THREADS": lambda c: _int(c.ingestion.rtsp.ffmpeg_threads),
    "EDGE_RTSP_FFMPEG_INPUT_ARGS": lambda c: c.ingestion.rtsp.ffmpeg_input_args,
    "INTEGRATION_API_BASE": lambda c: c.integration.api_base,
    "INTEGRATION_API_TIMEOUT": lambda c: c.integration.timeout_seconds,
    "EDGE_PUBLISH_ENABLED": lambda c: c.publish.enabled,
    "EDGE_APP_INBOUND_BACKEND": lambda c: c.app_inbound.backend,
    "EDGE_MQTT_HOST": lambda c: c.mqtt.host,
    "EDGE_MQTT_PORT": lambda c: c.mqtt.port,
    "EDGE_MQTT_QOS": lambda c: c.mqtt.qos,
    "EDGE_MQTT_KEEPALIVE": lambda c: c.mqtt.keepalive,
    "EDGE_MQTT_AUTH_ENABLED": lambda c: c.mqtt.auth_enabled,
    "EDGE_HTTP_LISTEN_HOST": lambda c: c.http_messaging.listen_host,
    "EDGE_HTTP_LISTEN_PORT": lambda c: c.http_messaging.listen_port,
    "EDGE_PHASE_ENABLED": lambda c: c.phase_messaging.enabled,
    "EDGE_PHASE_CHANNEL": lambda c: c.phase_messaging.channel,
    "EDGE_PHASE_RESOURCE_NAME": lambda c: c.phase_messaging.resource_name,
    "EDGE_EVENTS_BACKEND": lambda c: c.edge_events.backend,
    "EDGE_MATCHING_RESULT_ENABLED": lambda c: c.matching_result.enabled,
    "EDGE_MATCHING_RESULT_CHANNEL": lambda c: c.matching_result.channel,
    "EDGE_MATCHING_RESULT_RESOURCE_NAME": lambda c: c.matching_result.resource_name,
    "EDGE_MATCHING_RESULT_LOG_ENABLED": lambda c: c.matching_result.log_enabled,
    "EDGE_FILE_LOOP": lambda c: c.ingestion.file.loop,
    "EDGE_CAMERA_DEVICE": lambda c: c.ingestion.camera.device,
    "EDGE_CAMERA_DROP_FRAMES": lambda c: c.ingestion.camera.drop_frames,
    "EDGE_INGESTION_OPEN_TIMEOUT_SECONDS": lambda c: c.ingestion.worker.open_timeout_seconds,
    "EDGE_INGESTION_READ_TIMEOUT_SECONDS": lambda c: c.ingestion.worker.read_timeout_seconds,
    "EDGE_INGESTION_STALL_SECONDS": lambda c: c.ingestion.worker.stall_seconds,
    "EDGE_INGESTION_STALL_MIN_FRAMES": lambda c: c.ingestion.worker.stall_min_frames,
    "EDGE_INGESTION_RECONNECT_MAX_SECONDS": lambda c: c.ingestion.worker.reconnect_max_seconds,
    "EDGE_INGESTION_WORKER_STOP_TIMEOUT_SECONDS": lambda c: c.ingestion.worker.worker_stop_timeout_seconds,
    "EDGE_INGESTION_MAX_STUCK_WORKERS": lambda c: c.ingestion.worker.max_stuck_workers,
    "EDGE_INGEST_MODE": lambda c: c.ingestion.mode,
    "EDGE_STREAMING_ENABLED": lambda c: c.streaming.enabled,
    "EDGE_STREAMING_STRATEGY": lambda c: c.streaming.strategy,
    "EDGE_STREAMING_URL": lambda c: c.streaming.url,
    "EDGE_STREAMING_QUEUE_SIZE": lambda c: c.streaming.queue_size,
    "EDGE_STREAMING_IDLE_TIMEOUT": lambda c: c.streaming.idle_timeout_seconds,
    "EDGE_STREAMING_RESTART_BACKOFF": lambda c: c.streaming.restart_backoff_seconds,
    "EDGE_STREAMING_RECORD_ENABLED": lambda c: c.streaming.recording.enabled,
    "EDGE_STREAMING_RECORD_OUTPUT_DIR": lambda c: c.streaming.recording.output_dir,
    "EDGE_STREAMING_RECORD_FILENAME_TEMPLATE": lambda c: c.streaming.recording.filename_template,
    "EDGE_POLL_INTERVAL": lambda c: c.poll_interval,
    "EDGE_RETRY_BACKOFF": lambda c: c.retry_backoff,
    "EDGE_HEALTH_REPORT_INTERVAL_SEC": lambda c: c.health_report_interval_seconds,
    "EDGE_HEALTH_SUMMARY_INTERVAL_SEC": lambda c: c.health_summary_interval_seconds,
}
HEALTH_GETTERS = {
    "EDGE_HEALTH_ENABLED": lambda s: s.enabled,
    "EDGE_HEALTH_EXIT_ON_FAILURE": lambda s: s.exit_on_failure,
    "EDGE_HEALTH_STATUS_HOST": lambda s: s.status_host,
    "EDGE_HEALTH_LOOP_TIMEOUT_SECONDS": lambda s: s.loop_timeout_s,
}


def _typed_default(spec: KeySpec):
    if spec.type == "bool":
        return parse_bool(spec.default, False)
    if spec.type in {"int", "port"} or spec.match == "int":
        return int(spec.default)
    if spec.type == "float":
        return float(spec.default)
    return spec.default


def test_getters_cover_every_defaulted_key_of_config_and_health_settings() -> None:
    read = _constants([SRC / "edge" / "config.py", SRC / "edge" / "runtime" / "health_settings.py"])
    defaulted = {n for n, s in KEYS.items() if n in read and s.default is not None and s.category not in {"G", "H"}}

    assert defaulted == set(CONFIG_GETTERS) | set(HEALTH_GETTERS)


def test_defaults_match_config_and_health_settings(monkeypatch) -> None:
    from edge.config import load_config
    from edge.runtime.health_settings import HealthSettings

    for name in all_keys():
        monkeypatch.delenv(name, raising=False)
    config = load_config()
    settings = HealthSettings.from_env({})

    actual = {n: g(config) for n, g in CONFIG_GETTERS.items()} | {n: g(settings) for n, g in HEALTH_GETTERS.items()}
    expected = {n: _typed_default(KEYS[n]) for n in actual}

    assert actual == expected
