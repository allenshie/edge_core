"""環境變數的檢查：純函式，只回傳問題清單，不讀 os.environ、不輸出，也不改變啟動結果。

訊息不印值，例外是 int、float、bool、port、enum 型別收到的值（不是機密，印出才看得出打錯什麼）；
佔位字串只印 <...> 本身。str、secret 型別的值一律不印：URL 或密碼的其他部分可能是真的帳密。
"""
from __future__ import annotations

import difflib
import re
from collections.abc import Mapping
from dataclasses import dataclass

from edge.env_rules.keys import LOG_LEVELS, KeySpec, all_keys

TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})
BOOL_HINT = "1/0、true/false、yes/no、on/off"

BLANK, VALID, INVALID = "blank", "valid", "invalid"

# 範本的佔位寫法：< + 大寫字母開頭、只含大寫字母、數字、底線 + >。
# 不比對任意 <...>：密碼或 URL 可能真的含有 < 與 >。
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]*>")

# k8s 依 Service 名稱自動加入的連結變數（Service 名稱以 edge 開頭時會出現 EDGE_ 開頭的鍵）。
K8S_LINK_RE = re.compile(
    r"^[A-Z0-9_]+_(SERVICE_HOST|SERVICE_PORT(_[A-Z0-9_]+)?|PORT_[0-9]+_(TCP|UDP|SCTP)(_PROTO|_PORT|_ADDR)?)$"
)
K8S_LINK_VALUE_RE = re.compile(r"^(tcp|udp|sctp)://")

CHECKED_PREFIX = "EDGE_"
# 未知鍵附上相近鍵名的門檻：一兩個字的拼錯（約 0.85 以上）有提示，不相干的鍵名（約 0.6～0.75）沒有。
CLOSE_MATCH_CUTOFF = 0.8
_PRINTABLE_TYPES = frozenset({"int", "float", "bool", "port", "enum"})


@dataclass(frozen=True)
class Issue:
    key: str
    rule: str  # type、required、silent_default、placeholder、unknown、legacy、removed
    message: str

    def __str__(self) -> str:
        return f"{self.key}: {self.message}"


def classify_bool(value: str | None) -> tuple[str, bool | None]:
    """回傳 (狀態, 值)：未設定或空白為 (BLANK, None)，可辨識為 (VALID, True/False)，其他為 (INVALID, None)。"""
    text = (value or "").strip().lower()
    if not text:
        return BLANK, None
    if text in TRUE_VALUES:
        return VALID, True
    if text in FALSE_VALUES:
        return VALID, False
    return INVALID, None


def parse_bool(value: str | None, default: bool) -> bool:
    """去空白、不分大小寫；未設定、空白或無法辨識時用預設值（無法辨識的值由 check_env 警告）。"""
    state, parsed = classify_bool(value)
    return parsed if state == VALID else default


def is_k8s_link(key: str, value: str) -> bool:
    if K8S_LINK_RE.match(key):
        return True
    return key.endswith("_PORT") and bool(K8S_LINK_VALUE_RE.match(value))


def checked_keys(env: Mapping[str, str]) -> list[str]:
    """會檢查的鍵：清單內的鍵，以及 EDGE_ 開頭但不是 k8s 連結變數的鍵。"""
    specs = all_keys()
    return sorted(
        key for key, value in env.items()
        if key in specs or (key.startswith(CHECKED_PREFIX) and not is_k8s_link(key, value))
    )


def _shown(spec: KeySpec, value: str) -> str:
    return f"（收到 {value!r}）" if spec.type in _PRINTABLE_TYPES else ""


def _default_text(spec: KeySpec) -> str:
    return "開啟" if parse_bool(spec.default, False) else "關閉"


def _normalize(spec: KeySpec, value: str) -> str | None:
    if spec.match == "upper":
        return value.upper()
    if spec.match == "int":
        try:
            return str(int(value))
        except ValueError:
            return None
    return value.strip().lower()


def _type_message(spec: KeySpec, value: str) -> str | None:
    if not value.strip():
        return None  # 空白視為未設定
    if spec.type == "bool":
        if classify_bool(value)[0] == INVALID:
            return f"無法辨識的布林值{_shown(spec, value)}，改用預設值（{_default_text(spec)}）；可用 {BOOL_HINT}"
        return None
    if spec.type == "enum":
        if _normalize(spec, value) not in spec.choices:
            fallback = "，程式會改用 INFO" if spec.choices == LOG_LEVELS else ""
            return f"不是可選的值{_shown(spec, value)}，可選 {'、'.join(spec.choices)}{fallback}"
        return None
    converter = float if spec.type == "float" else int if spec.type in {"int", "port"} else None
    if converter is None:
        return None
    try:
        number = converter(value)
    except ValueError:
        kind = "數字" if spec.type == "float" else "整數"
        return f"不是{kind}{_shown(spec, value)}"
    if spec.type == "port" and not 1 <= number <= 65535:
        return f"port 必須在 1～65535{_shown(spec, value)}"
    return None


def _legacy_message(spec: KeySpec, env: Mapping[str, str], specs: Mapping[str, KeySpec]) -> str:
    new = spec.replaced_by
    # 程式以 `新名稱 or 舊名 or ...` 讀取：有值（非空字串）的第一個鍵生效。
    chain = [new] + [s.name for s in specs.values() if s.replaced_by == new]
    effective = next((name for name in chain if env.get(name)), None)
    text = f"是舊名，請改用 {new}"
    if effective == spec.name:
        return f"{text}（目前以 {spec.name} 為準）"
    if effective is not None:
        return f"{text}；{effective} 也有設定，以 {effective} 為準，{spec.name} 沒有作用"
    return text


def _key_issues(key: str, value: str, env: Mapping[str, str], specs: Mapping[str, KeySpec]) -> list[Issue]:
    found = list(dict.fromkeys(PLACEHOLDER_RE.findall(value)))
    issues = []
    if found:
        issues.append(Issue(key, "placeholder", f"還是範本的佔位字串 {'、'.join(found)}，請換成實際值"))
    spec = specs.get(key)
    if spec is None:
        # 只建議現行的鍵：舊名與已移除的鍵改了也還是會被警告。
        current = [name for name, s in specs.items() if s.category not in {"G", "H"}]
        match = difflib.get_close_matches(key, current, n=1, cutoff=CLOSE_MATCH_CUTOFF)
        hint = f"，最相近的是 {match[0]}" if match else ""
        return issues + [Issue(key, "unknown", f"不是程式認得的鍵（拼錯或已不使用）{hint}")]
    if spec.category == "H":
        return issues + [Issue(key, "removed", "程式不再讀取，可以刪除")]
    if spec.category == "G":
        issues.append(Issue(key, "legacy", _legacy_message(spec, env, specs)))
    message = None if found else _type_message(spec, value)
    if message:
        issues.append(Issue(key, "type", message))
    return issues


def _blank(env: Mapping[str, str], key: str) -> bool:
    return not (env.get(key) or "").strip()


def _enum_value(env: Mapping[str, str], specs: Mapping[str, KeySpec], key: str) -> str:
    raw = env.get(key) or ""
    return _normalize(specs[key], raw) if raw.strip() else specs[key].default


def _flag(env: Mapping[str, str], specs: Mapping[str, KeySpec], key: str) -> bool:
    return parse_bool(env.get(key), parse_bool(specs[key].default, False))


def _required_issues(env: Mapping[str, str], specs: Mapping[str, KeySpec]) -> list[Issue]:
    needed: dict[str, list[str]] = {}

    def need(key: str, reason: str) -> None:
        if _blank(env, key):
            needed.setdefault(key, []).append(reason)

    mode = _enum_value(env, specs, "EDGE_INGEST_MODE")
    if mode == "rtsp":
        need("EDGE_RTSP_URL", "EDGE_INGEST_MODE=rtsp 時")
    elif mode == "file":
        need("EDGE_FILE_PATH", "EDGE_INGEST_MODE=file 時")
    if _enum_value(env, specs, "EDGE_EVENTS_BACKEND") == "mqtt":
        need("EDGE_MQTT_HOST", "EDGE_EVENTS_BACKEND=mqtt 時")
        need("EDGE_EVENTS_CHANNEL", "EDGE_EVENTS_BACKEND=mqtt 時")
    # app inbound 的 backend 只用在有啟用的 route（phase、matching result），和 messaging_runtime 相同。
    inbound = [key for key in ("EDGE_PHASE_ENABLED", "EDGE_MATCHING_RESULT_ENABLED") if _flag(env, specs, key)]
    if inbound and _enum_value(env, specs, "EDGE_APP_INBOUND_BACKEND") == "mqtt":
        need("EDGE_MQTT_HOST", f"EDGE_APP_INBOUND_BACKEND=mqtt 且 {'、'.join(inbound)} 開啟時")
    if _flag(env, specs, "EDGE_MQTT_AUTH_ENABLED"):
        need("EDGE_MQTT_USERNAME", "EDGE_MQTT_AUTH_ENABLED 開啟時")
        need("EDGE_MQTT_PASSWORD", "EDGE_MQTT_AUTH_ENABLED 開啟時")
    if _flag(env, specs, "EDGE_STREAMING_ENABLED"):
        need("EDGE_STREAMING_URL", "EDGE_STREAMING_ENABLED 開啟時")
    return [
        Issue(key, "required", f"未設定或空白（{'，或 '.join(reasons)}需要）")
        for key, reasons in needed.items()
    ]


def check_env(env: Mapping[str, str]) -> list[Issue]:
    """依鍵清單檢查一組環境變數，回傳所有警告（沒有問題時為空清單）。"""
    specs = all_keys()
    issues: list[Issue] = []
    for key in checked_keys(env):
        issues.extend(_key_issues(key, env[key], env, specs))
    issues.extend(_required_issues(env, specs))
    if _blank(env, "EDGE_CAMERA_ID"):
        issues.append(Issue("EDGE_CAMERA_ID", "silent_default", "未設定或空白；未設定時程式會用 cam01"))
    return issues


__all__ = [
    "BLANK",
    "INVALID",
    "Issue",
    "PLACEHOLDER_RE",
    "VALID",
    "check_env",
    "checked_keys",
    "classify_bool",
    "is_k8s_link",
    "parse_bool",
]
