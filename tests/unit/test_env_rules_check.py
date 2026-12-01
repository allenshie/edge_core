"""check_env 的規則：每條規則各有會警告與不會警告的案例，以及訊息不印 str／secret 的值。"""
from __future__ import annotations

import pytest

from edge.env_rules import BLANK, INVALID, VALID, check_env, classify_bool, parse_bool

# 不會有任何警告的最小 env：rtsp 取流、app inbound 預設走 mqtt。
BASE = {
    "EDGE_CAMERA_ID": "cam07",
    "EDGE_RTSP_URL": "rtsp://example.invalid/stream",
    "EDGE_MQTT_HOST": "broker.invalid",
}
SECRET = "hunter2-Secret"


def _issues(**extra: str) -> list[tuple[str, str]]:
    return [(i.key, i.rule) for i in check_env({**BASE, **extra})]


def _messages(env: dict[str, str]) -> list[str]:
    return [str(i) for i in check_env(env)]


def test_base_env_has_no_issues() -> None:
    assert check_env(BASE) == []


# --- 型別 ---

@pytest.mark.parametrize(("key", "value"), [
    ("EDGE_POLL_INTERVAL", "fast"),
    ("EDGE_RTSP_DROP_FRAMES", "1.5"),
    ("EDGE_MQTT_PORT", "0"),
    ("EDGE_HEALTH_STATUS_PORT", "70000"),
    ("EDGE_HTTP_LISTEN_PORT", "http"),
    ("EDGE_STREAMING_ENABLED", "ture"),
    ("EDGE_INGEST_MODE", "rtps"),
    ("EDGE_RTSP_TRANSPORT", "quic"),
    ("EDGE_EVENTS_BACKEND", "kafka"),
    ("EDGE_LOG_LEVEL", "VERBOSE"),
    ("EDGE_MQTT_QOS", "3"),
    ("OPENBLAS_NUM_THREADS", "one"),
])
def test_type_errors_warn_and_show_value(key: str, value: str) -> None:
    issues = [i for i in check_env({**BASE, key: value}) if i.rule == "type"]

    assert [i.key for i in issues] == [key]
    assert repr(value) in issues[0].message


@pytest.mark.parametrize(("key", "value"), [
    ("EDGE_POLL_INTERVAL", "0.5"),
    ("EDGE_RTSP_DROP_FRAMES", " 0"),
    ("EDGE_MQTT_PORT", "1883"),
    ("EDGE_HEALTH_STATUS_PORT", ""),  # 空白是合法的「不啟動」
    ("EDGE_STREAMING_ENABLED", " OFF "),
    ("EDGE_INGEST_MODE", " File "),
    ("EDGE_RTSP_DECODER", "OpenCV"),
    ("EDGE_EVENTS_BACKEND", "none"),
    ("EDGE_LOG_LEVEL", "debug"),
    ("EDGE_MQTT_QOS", " 1"),
    ("EDGE_MODE_STRATEGY", "anything"),  # 程式只區分是不是 external，不當列舉檢查
])
def test_valid_or_blank_values_do_not_warn(key: str, value: str) -> None:
    env = {**BASE, key: value}
    if key == "EDGE_INGEST_MODE":
        env["EDGE_FILE_PATH"] = "./sample.mp4"

    assert check_env(env) == []


def test_log_level_with_surrounding_spaces_warns_like_the_program() -> None:
    # 程式以 getattr(logging, value.upper(), INFO) 取得等級，不去空白。
    assert _issues(EDGE_LOG_LEVEL=" DEBUG") == [("EDGE_LOG_LEVEL", "type")]


# --- 條件必填 ---

@pytest.mark.parametrize(("extra", "missing"), [
    ({"EDGE_RTSP_URL": ""}, "EDGE_RTSP_URL"),
    ({"EDGE_INGEST_MODE": "file"}, "EDGE_FILE_PATH"),
    ({"EDGE_MQTT_HOST": " "}, "EDGE_MQTT_HOST"),
    ({"EDGE_EVENTS_BACKEND": "mqtt"}, "EDGE_EVENTS_CHANNEL"),
    ({"EDGE_MQTT_AUTH_ENABLED": "yes", "EDGE_MQTT_USERNAME": "u"}, "EDGE_MQTT_PASSWORD"),
    ({"EDGE_STREAMING_ENABLED": "1"}, "EDGE_STREAMING_URL"),
])
def test_conditionally_required_keys_warn(extra: dict[str, str], missing: str) -> None:
    assert (missing, "required") in _issues(**extra)


def test_required_rules_follow_switches_and_modes() -> None:
    env = {"EDGE_CAMERA_ID": "cam07", "EDGE_INGEST_MODE": "camera", "EDGE_APP_INBOUND_BACKEND": "http",
           "EDGE_MQTT_AUTH_ENABLED": "off", "EDGE_STREAMING_ENABLED": "ture"}

    assert [(i.key, i.rule) for i in check_env(env)] == [("EDGE_STREAMING_ENABLED", "type")]


def test_mqtt_host_lists_every_reason() -> None:
    env = {**BASE, "EDGE_MQTT_HOST": "", "EDGE_EVENTS_BACKEND": "mqtt", "EDGE_EVENTS_CHANNEL": "edge/events"}
    message = next(i.message for i in check_env(env) if i.key == "EDGE_MQTT_HOST")

    assert message == ("未設定或空白（EDGE_EVENTS_BACKEND=mqtt 時，或 EDGE_APP_INBOUND_BACKEND=mqtt 且 "
                       "EDGE_PHASE_ENABLED 開啟時需要）")


@pytest.mark.parametrize(("key", "message"), [
    ("EDGE_RTSP_URL", "未設定或空白（EDGE_INGEST_MODE=rtsp 時需要）"),
    ("EDGE_MQTT_PASSWORD", "未設定或空白（EDGE_MQTT_AUTH_ENABLED 開啟時需要）"),
    ("EDGE_STREAMING_URL", "未設定或空白（EDGE_STREAMING_ENABLED 開啟時需要）"),
])
def test_required_messages(key: str, message: str) -> None:
    env = {**BASE, "EDGE_RTSP_URL": "", "EDGE_MQTT_AUTH_ENABLED": "1", "EDGE_MQTT_USERNAME": "u",
           "EDGE_STREAMING_ENABLED": "1"}

    assert next(i.message for i in check_env(env) if i.key == key) == message


# app inbound 的 mqtt 只在有啟用的 inbound route（phase 預設開、matching result 預設關）時需要 broker。
NO_MQTT = {"EDGE_CAMERA_ID": "cam07", "EDGE_RTSP_URL": "rtsp://example.invalid/stream", "EDGE_EVENTS_BACKEND": "http"}


@pytest.mark.parametrize("extra", [
    {"EDGE_PHASE_ENABLED": "0"},
    {"EDGE_PHASE_ENABLED": "off", "EDGE_MATCHING_RESULT_ENABLED": "0"},
    {"EDGE_PHASE_ENABLED": "0", "EDGE_APP_INBOUND_BACKEND": "mqtt"},
    {"EDGE_APP_INBOUND_BACKEND": "http"},
])
def test_mqtt_host_not_needed_without_enabled_mqtt_inbound_route(extra: dict[str, str]) -> None:
    assert check_env({**NO_MQTT, **extra}) == []


@pytest.mark.parametrize(("extra", "reason"), [
    ({}, "EDGE_PHASE_ENABLED 開啟"),  # 未設定時 phase 預設開啟、backend 預設 mqtt
    ({"EDGE_PHASE_ENABLED": ""}, "EDGE_PHASE_ENABLED 開啟"),
    ({"EDGE_PHASE_ENABLED": "0", "EDGE_MATCHING_RESULT_ENABLED": "1"}, "EDGE_MATCHING_RESULT_ENABLED 開啟"),
])
def test_mqtt_host_needed_for_enabled_mqtt_inbound_route(extra: dict[str, str], reason: str) -> None:
    issues = check_env({**NO_MQTT, **extra})

    assert [(i.key, i.rule) for i in issues] == [("EDGE_MQTT_HOST", "required")]
    assert f"EDGE_APP_INBOUND_BACKEND=mqtt 且 {reason}時" in issues[0].message


def test_events_backend_mqtt_needs_host_even_without_inbound_routes() -> None:
    env = {**NO_MQTT, "EDGE_PHASE_ENABLED": "0", "EDGE_EVENTS_BACKEND": "mqtt", "EDGE_EVENTS_CHANNEL": "edge/events"}

    assert [(i.key, i.message) for i in check_env(env)] == [
        ("EDGE_MQTT_HOST", "未設定或空白（EDGE_EVENTS_BACKEND=mqtt 時需要）")]


# --- 靜默預設 ---

@pytest.mark.parametrize("value", [None, "", "  "])
def test_missing_camera_id_warns(value: str | None) -> None:
    env = {k: v for k, v in BASE.items() if k != "EDGE_CAMERA_ID"}
    if value is not None:
        env["EDGE_CAMERA_ID"] = value

    assert [(i.key, i.rule) for i in check_env(env)] == [("EDGE_CAMERA_ID", "silent_default")]


# --- 佔位字串 ---

def test_placeholder_warns_and_shows_only_the_placeholder() -> None:
    env = {**BASE, "EDGE_RTSP_URL": f"rtsp://admin:{SECRET}@<CAMERA_IP>/stream", "EDGE_MQTT_PORT": "<PORT>"}
    messages = _messages(env)

    assert [(i.key, i.rule) for i in check_env(env)] == [("EDGE_MQTT_PORT", "placeholder"),
                                                         ("EDGE_RTSP_URL", "placeholder")]
    assert "<CAMERA_IP>" in messages[1] and SECRET not in "".join(messages) and "admin" not in "".join(messages)


def test_angle_brackets_that_are_not_placeholders_do_not_warn() -> None:
    assert check_env({**BASE, "EDGE_MQTT_PASSWORD": "a<b>c<Lower>"}) == []


# --- 未知鍵 ---

def test_unknown_edge_key_warns_with_closest_name_and_no_value() -> None:
    issues = check_env({**BASE, "EDGE_MQTT_PASWORD": SECRET})

    assert [(i.key, i.rule) for i in issues] == [("EDGE_MQTT_PASWORD", "unknown")]
    assert "EDGE_MQTT_PASSWORD" in issues[0].message and SECRET not in str(issues[0])


@pytest.mark.parametrize(("key", "closest"), [
    ("EDGE_RTSP_URLL", "EDGE_RTSP_URL"),
    ("EDGE_MQTT_HOTS", "EDGE_MQTT_HOST"),
    ("EDGE_LOGLEVEL", "EDGE_LOG_LEVEL"),
    ("EDGE_POLL_INTERVALS", "EDGE_POLL_INTERVAL"),
])
def test_small_typos_get_the_closest_name(key: str, closest: str) -> None:
    issues = check_env({**BASE, key: "1"})

    assert [i.rule for i in issues] == ["unknown"]
    assert issues[0].message.endswith(f"最相近的是 {closest}")


@pytest.mark.parametrize("key", ["EDGE_ZZZZZZZZZZZZZZ", "EDGE_TYPO_KEY", "EDGE_FOO"])
def test_unrelated_unknown_key_has_no_hint(key: str) -> None:
    issues = check_env({**BASE, key: "1"})

    assert [i.rule for i in issues] == ["unknown"] and "最相近" not in issues[0].message


def test_hint_never_suggests_removed_or_legacy_keys() -> None:
    # 和已移除的 EDGE_HEALTH_STALE_THRESHOLD_SEC 一樣相近，但只建議現行的鍵。
    message = check_env({**BASE, "EDGE_HEALTH_STALE_SEC": "5"})[0].message

    assert message.endswith("最相近的是 EDGE_HEALTH_STALE_AFTER_SECONDS")


@pytest.mark.parametrize(("key", "value"), [
    ("EDGE_HEALTH_SERVICE_HOST", "192.0.2.1"),
    ("EDGE_HEALTH_SERVICE_PORT", "8081"),
    ("EDGE_HEALTH_SERVICE_PORT_HTTP", "8081"),
    ("EDGE_HEALTH_PORT", "tcp://192.0.2.1:8081"),
    ("EDGE_HEALTH_PORT_8081_TCP", "tcp://192.0.2.1:8081"),
    ("EDGE_HEALTH_PORT_8081_TCP_PROTO", "tcp"),
    ("EDGE_HEALTH_PORT_8081_TCP_PORT", "8081"),
    ("EDGE_HEALTH_PORT_8081_TCP_ADDR", "192.0.2.1"),
    ("EDGE_STREAM_PORT", "udp://192.0.2.2:1935"),
    ("EDGE_STREAM_PORT_9_SCTP", "sctp://192.0.2.2:9"),
    ("PATH", "/usr/bin"),  # 不是 EDGE_ 開頭又不在清單：不檢查
])
def test_k8s_link_variables_and_other_prefixes_do_not_warn(key: str, value: str) -> None:
    assert check_env({**BASE, key: value}) == []


def test_edge_port_with_plain_value_is_unknown() -> None:
    assert _issues(EDGE_HEALTH_PORT="8081") == [("EDGE_HEALTH_PORT", "unknown")]


# --- 舊名 ---

def test_legacy_name_warns() -> None:
    issues = check_env({**BASE, "LOG_LEVEL": "DEBUG"})

    assert [(i.key, i.rule) for i in issues] == [("LOG_LEVEL", "legacy")]
    assert "EDGE_LOG_LEVEL" in issues[0].message and "目前以 LOG_LEVEL 為準" in issues[0].message


def test_legacy_name_says_which_one_wins() -> None:
    issues = check_env({**BASE, "EDGE_SCHEDULE_PATH": "a.json", "EDGE_DEMO_SCHEDULE_PATH": "b.json",
                        "EDGE_DEMO_DEFAULT": "x", "EDGE_DEMO_DEFAULT_PHASE": "y"})
    by_key = {i.key: i.message for i in issues}

    assert "以 EDGE_SCHEDULE_PATH 為準" in by_key["EDGE_DEMO_SCHEDULE_PATH"]
    assert "目前以 EDGE_DEMO_DEFAULT 為準" in by_key["EDGE_DEMO_DEFAULT"]
    assert "以 EDGE_DEMO_DEFAULT 為準" in by_key["EDGE_DEMO_DEFAULT_PHASE"]


def test_new_name_alone_does_not_warn() -> None:
    assert check_env({**BASE, "EDGE_LOG_LEVEL": "DEBUG", "EDGE_SCHEDULE_PATH": "a.json"}) == []


# --- 殘留 ---

@pytest.mark.parametrize("key", ["EDGE_MODE_SERVER_ENABLED", "EDGE_MODE_SERVER_PORT",
                                 "EDGE_HEALTH_STALE_THRESHOLD_SEC", "EDGE_MQTT_ENABLED", "SMART_WAREHOUSE_ROOT",
                                 "MONITOR_ENDPOINT", "EDGE_MONITOR_SERVICE_NAME", "MONITOR_SERVICE_NAME"])
def test_removed_keys_warn(key: str) -> None:
    issues = check_env({**BASE, key: "1"})

    assert [(i.key, i.rule) for i in issues] == [(key, "removed")]
    assert "程式不再讀取" in issues[0].message


def test_monitor_keys_each_warn_once_as_removed() -> None:
    issues = check_env({**BASE, "MONITOR_ENDPOINT": "http://monitor.invalid:9400",
                        "EDGE_MONITOR_SERVICE_NAME": "edge-x", "MONITOR_SERVICE_NAME": "edge-y"})

    assert sorted((i.key, i.rule) for i in issues) == [
        ("EDGE_MONITOR_SERVICE_NAME", "removed"),
        ("MONITOR_ENDPOINT", "removed"),
        ("MONITOR_SERVICE_NAME", "removed"),
    ]


# --- 不洩漏 ---

@pytest.mark.parametrize("key", ["EDGE_MQTT_PASSWORD", "EDGE_MQTT_USERNAME", "EDGE_RTSP_URL", "EDGE_MQTT_HOST"])
def test_str_and_secret_values_are_never_printed(key: str) -> None:
    env = {**BASE, key: f"<TOKEN>{SECRET}", f"{key}S": SECRET, "EDGE_MQTT_AUTH_ENABLED": "1"}
    text = "\n".join(_messages(env))

    assert "<TOKEN>" in text and f"{key}S" in text
    assert SECRET not in text


# --- 布林的解析 ---

@pytest.mark.parametrize(("value", "state", "parsed"), [
    (None, BLANK, None), ("", BLANK, None), ("  ", BLANK, None),
    ("1", VALID, True), (" TRUE ", VALID, True), ("yes", VALID, True), ("On", VALID, True),
    ("0", VALID, False), ("false", VALID, False), (" no", VALID, False), ("OFF", VALID, False),
    ("ture", INVALID, None), ("enable", INVALID, None), ("2", INVALID, None),
])
def test_classify_bool(value: str | None, state: str, parsed: bool | None) -> None:
    assert classify_bool(value) == (state, parsed)


@pytest.mark.parametrize("default", [True, False])
def test_parse_bool_uses_default_for_blank_and_unrecognized(default: bool) -> None:
    assert [parse_bool(v, default) for v in (None, "", "ture", "1", "off")] == [default, default, default, True, False]
