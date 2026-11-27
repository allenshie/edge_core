"""程式會讀的環境變數鍵清單（單一來源），說明見 docs/ENV.md。

只用標準函式庫：edge 啟動時的檢查與外部工具都直接 import 這個模組，不會載入 edge.config 等。
預設值仍由讀取的程式決定；這裡的 default 是文件用的字串，測試會比對兩邊一致。
"""
from __future__ import annotations

from dataclasses import dataclass

# 型別：str、int、float、bool、port（1～65535）、enum、secret（帳密，含帳密的 RTSP URL 也算）。
TYPES = ("str", "int", "float", "bool", "port", "enum", "secret")
# 分類：A 每台相機、B 機密、C 場域、D 專案、E 平台、F 調校、G 舊名、H 已移除。
CATEGORIES = {
    "A": "每台相機",
    "B": "機密",
    "C": "場域",
    "D": "專案",
    "E": "平台",
    "F": "調校",
    "G": "舊名",
    "H": "已移除",
}
# 列舉比對前的正規化，和讀取的程式相同：lower 為去空白後轉小寫，upper 只轉大寫（logging 等級），
# int 為轉成整數後比對。
MATCH_MODES = ("lower", "upper", "int")

# logging 認得的等級名稱（程式以 getattr(logging, value.upper(), INFO) 取得，不認得時靜默改用 INFO）。
LOG_LEVELS = ("CRITICAL", "FATAL", "ERROR", "WARN", "WARNING", "INFO", "DEBUG", "NOTSET")


@dataclass(frozen=True)
class KeySpec:
    name: str
    type: str
    category: str
    default: str | None = None  # None：未設定時不使用，或由程式推算
    choices: tuple[str, ...] = ()  # 只有 enum 才有
    replaced_by: str | None = None  # 只有 G 類（舊名）才有
    match: str = "lower"  # enum 的比對方式，見 MATCH_MODES

    def __post_init__(self) -> None:
        if self.type not in TYPES:
            raise ValueError(f"{self.name}: unknown type {self.type!r}")
        if self.category not in CATEGORIES:
            raise ValueError(f"{self.name}: unknown category {self.category!r}")
        if (self.type == "enum") != bool(self.choices):
            raise ValueError(f"{self.name}: choices are required for enum and only for enum")
        if (self.category == "G") != bool(self.replaced_by):
            raise ValueError(f"{self.name}: replaced_by is required for category G and only for G")
        if self.match not in MATCH_MODES:
            raise ValueError(f"{self.name}: unknown match mode {self.match!r}")


def _k(name: str, type_: str, category: str, default: str | None = None, **kwargs) -> KeySpec:
    return KeySpec(name, type_, category, default, **kwargs)


_BACKENDS = ("http", "mqtt")

_SPECS = (
    # A 每台相機
    _k("EDGE_CAMERA_ID", "str", "A", "cam01"),
    _k("EDGE_EVENTS_CHANNEL", "str", "A"),  # 依 EDGE_EVENTS_BACKEND 推算
    _k("EDGE_HEALTH_STATUS_PORT", "port", "A"),  # 未設定時不啟動 StatusServer
    _k("EDGE_MODE_DEFAULT", "str", "A", "working_stage_1"),
    _k("EDGE_MQTT_CLIENT_ID", "str", "A"),
    _k("EDGE_RTSP_URL", "secret", "A", "rtsp://localhost:554/stream"),
    # B 機密
    _k("EDGE_MQTT_PASSWORD", "secret", "B"),
    _k("EDGE_MQTT_USERNAME", "secret", "B"),
    # C 場域
    _k("EDGE_APP_INBOUND_BACKEND", "enum", "C", "mqtt", choices=_BACKENDS),
    _k("EDGE_EVENTS_BACKEND", "enum", "C", "http", choices=(*_BACKENDS, "none")),
    _k("EDGE_HEALTH_ENABLED", "bool", "C", "1"),
    _k("EDGE_HEALTH_EXIT_ON_FAILURE", "bool", "C", "1"),
    _k("EDGE_HEALTH_LOOP_TIMEOUT_SECONDS", "float", "C", "30"),
    _k("EDGE_HEALTH_STATUS_HOST", "str", "C", "127.0.0.1"),
    _k("EDGE_HTTP_LISTEN_HOST", "str", "C", "0.0.0.0"),
    _k("EDGE_HTTP_LISTEN_PORT", "port", "C", "9000"),
    _k("EDGE_MATCHING_RESULT_CHANNEL", "str", "C", "integration/matching"),
    _k("EDGE_MATCHING_RESULT_ENABLED", "bool", "C", "0"),
    _k("EDGE_MATCHING_RESULT_RESOURCE_NAME", "str", "C", "matching_result_snapshot"),
    _k("EDGE_MODE_STRATEGY", "str", "C", "external"),  # 程式只區分是不是 external
    _k("EDGE_MQTT_AUTH_ENABLED", "bool", "C", "0"),
    _k("EDGE_MQTT_HOST", "str", "C", "localhost"),
    _k("EDGE_MQTT_KEEPALIVE", "int", "C", "15"),
    _k("EDGE_MQTT_PORT", "port", "C", "1883"),
    _k("EDGE_MQTT_QOS", "enum", "C", "0", choices=("0", "1", "2"), match="int"),
    _k("EDGE_PHASE_CHANNEL", "str", "C", "integration/phase"),
    _k("EDGE_PHASE_ENABLED", "bool", "C", "1"),
    _k("EDGE_PHASE_RESOURCE_NAME", "str", "C", "edge_mode"),
    _k("EDGE_PUBLISH_ENABLED", "bool", "C", "1"),
    _k("EDGE_RTSP_DROP_FRAMES", "int", "C", "2"),
    _k("EDGE_STREAMING_ENABLED", "bool", "C", "0"),
    _k("EDGE_STREAMING_URL", "str", "C", ""),
    _k("INTEGRATION_API_BASE", "str", "C", "http://localhost:9000"),
    _k("INTEGRATION_API_TIMEOUT", "int", "C", "5"),
    # D 專案
    _k("EDGE_FILE_PATH", "str", "D"),
    _k("EDGE_INGEST_MODE", "enum", "D", "rtsp", choices=("rtsp", "file", "camera")),
    _k("EDGE_LOG_LEVEL", "enum", "D", "INFO", choices=LOG_LEVELS, match="upper"),
    _k("EDGE_MODELS_CONFIG", "str", "D", "configs/models.yaml"),
    _k("EDGE_POLL_INTERVAL", "float", "D", "5"),
    _k("EDGE_RESOURCE_ROOT", "str", "D"),
    _k("EDGE_RETRY_BACKOFF", "float", "D", "5"),
    _k("EDGE_SCHEDULE_PATH", "str", "D"),
    _k("INFERENCE_ENGINE_CLASS", "str", "D"),
    _k("INGESTION_ENGINE_CLASS", "str", "D"),
    _k("PUBLISH_ENGINE_CLASS", "str", "D"),
    _k("STREAMING_ENGINE_CLASS", "str", "D"),
    # E 平台
    _k("EDGE_HEALTH_LIVENESS_TIMEOUT_SECONDS", "float", "E", "30"),
    _k("EDGE_HEALTH_READINESS_TIMEOUT_SECONDS", "float", "E", "30"),
    _k("EDGE_HEALTH_REPORT_INTERVAL_SEC", "float", "E", "5"),
    _k("EDGE_HEALTH_SERVER_ENABLED", "bool", "E", "0"),
    _k("EDGE_HEALTH_SERVER_HOST", "str", "E", "0.0.0.0"),
    _k("EDGE_HEALTH_SERVER_PORT", "port", "E", "8081"),
    _k("EDGE_HEALTH_STARTUP_GRACE_SECONDS", "float", "E", "10"),
    _k("EDGE_MONITOR_SERVICE_NAME", "str", "E"),  # 未設定時為 edge-{EDGE_CAMERA_ID}
    _k("MONITOR_ENDPOINT", "str", "E"),
    _k("OMP_NUM_THREADS", "int", "E"),  # 程式不讀，由 systemd unit 或映像設定
    _k("OPENBLAS_NUM_THREADS", "int", "E"),  # 同上
    # F 調校
    _k("EDGE_CAMERA_DEVICE", "int", "F", "0"),
    _k("EDGE_CAMERA_DROP_FRAMES", "int", "F", "0"),
    _k("EDGE_CAMERA_FPS", "float", "F"),
    _k("EDGE_CAMERA_HEIGHT", "int", "F"),
    _k("EDGE_CAMERA_WIDTH", "int", "F"),
    _k("EDGE_CONF_THRESHOLD", "float", "F", "0.5"),
    _k("EDGE_FILE_DROP_FRAMES", "int", "F"),  # 未設定時沿用 EDGE_RTSP_DROP_FRAMES
    _k("EDGE_FILE_FPS", "float", "F"),
    _k("EDGE_FILE_LOOP", "bool", "F", "1"),
    _k("EDGE_FORKLIFT_ACTIVE_HOLD_SECONDS", "float", "F", "10"),
    _k("EDGE_FORKLIFT_CLASS_NAMES", "str", "F", "forklift"),
    _k("EDGE_FORKLIFT_IDLE_SECONDS", "float", "F"),  # 未設定時等於 ACTIVE_HOLD_SECONDS
    _k("EDGE_FORKLIFT_MIN_SCORE", "float", "F", "0.4"),
    _k("EDGE_FORKLIFT_SOURCE_TASKS", "str", "F", "detect_and_track"),
    _k("EDGE_HEALTH_STALE_AFTER_SECONDS", "float", "F"),  # 未設定時由 EDGE_POLL_INTERVAL 推算
    _k("EDGE_HEALTH_SUMMARY_INTERVAL_SEC", "float", "F", "60"),
    _k("EDGE_INGESTION_MAX_STUCK_WORKERS", "int", "F", "3"),
    _k("EDGE_INGESTION_OPEN_TIMEOUT_SECONDS", "float", "F", "10"),
    _k("EDGE_INGESTION_READ_TIMEOUT_SECONDS", "float", "F", "15"),
    _k("EDGE_INGESTION_RECONNECT_MAX_SECONDS", "float", "F", "30"),
    _k("EDGE_INGESTION_STALL_MIN_FRAMES", "int", "F", "5"),
    _k("EDGE_INGESTION_STALL_SECONDS", "float", "F", "20"),
    _k("EDGE_INGESTION_WORKER_STOP_TIMEOUT_SECONDS", "float", "F", "2"),
    _k("EDGE_MATCHING_RESULT_LOG_ENABLED", "bool", "F", "0"),
    _k("EDGE_MODEL_DEVICE", "str", "F"),
    _k("EDGE_MODEL_DEVICE_FALLBACK", "str", "F", "cpu"),
    _k("EDGE_MODEL_NAME", "str", "F", "yolo11n"),
    _k("EDGE_MODEL_PATH", "str", "F", "./A6_PN001_20250806_yolov12s-dec_v1.pt"),
    _k("EDGE_MQTT_LOG_THROTTLE_SECONDS", "float", "F", "60"),
    _k("EDGE_RTSP_DECODER", "enum", "F", "ffmpeg", choices=("ffmpeg", "opencv")),
    _k("EDGE_RTSP_FFMPEG_BIN", "str", "F", "ffmpeg"),
    _k("EDGE_RTSP_FFMPEG_INPUT_ARGS", "str", "F", ""),
    _k("EDGE_RTSP_FFMPEG_THREADS", "int", "F", "2"),
    _k("EDGE_RTSP_FPS", "float", "F", "30"),
    _k("EDGE_RTSP_HEIGHT", "int", "F"),
    _k("EDGE_RTSP_RECONNECT", "float", "F", "1"),
    _k("EDGE_RTSP_TRANSPORT", "enum", "F", "tcp", choices=("tcp", "udp")),
    _k("EDGE_RTSP_WIDTH", "int", "F"),
    _k("EDGE_STREAMING_FPS", "float", "F"),
    _k("EDGE_STREAMING_IDLE_TIMEOUT", "float", "F", "3"),
    _k("EDGE_STREAMING_OUT_HEIGHT", "int", "F"),
    _k("EDGE_STREAMING_OUT_WIDTH", "int", "F"),
    _k("EDGE_STREAMING_QUEUE_SIZE", "int", "F", "30"),
    _k("EDGE_STREAMING_RECORD_ENABLED", "bool", "F", "0"),
    _k("EDGE_STREAMING_RECORD_FILENAME_TEMPLATE", "str", "F", "{camera_id}_{phase}_{start_dt:%Y%m%d_%H%M%S}.mp4"),
    _k("EDGE_STREAMING_RECORD_OUTPUT_DIR", "str", "F", "./recordings"),
    _k("EDGE_STREAMING_RESTART_BACKOFF", "float", "F", "1"),
    _k("EDGE_STREAMING_SHM_MB", "int", "F", "30"),
    _k("EDGE_STREAMING_STRATEGY", "enum", "F", "cpu", choices=("cpu", "gpu")),
    _k("EDGE_TRACKER_CONFIG", "str", "F", "trackers/bytetrack.yaml"),
    _k("EDGE_VISUAL_DETECTION_COLOR", "str", "F"),  # 格式 B,G,R，未設定時為 0,255,0
    _k("EDGE_VISUAL_SHOW_SCORE_INFO", "bool", "F", "0"),
    _k("EDGE_VISUAL_SHOW_TRACK_INFO", "bool", "F", "0"),
    # G 舊名：仍然讀取，同一組裡排在前面的優先（新名稱永遠最優先）
    _k("EDGE_DEMO_DEFAULT", "str", "G", replaced_by="EDGE_MODE_DEFAULT"),
    _k("EDGE_DEMO_DEFAULT_PHASE", "str", "G", "working_stage_1", replaced_by="EDGE_MODE_DEFAULT"),
    _k("EDGE_DEMO_SCHEDULE_PATH", "str", "G", replaced_by="EDGE_SCHEDULE_PATH"),
    _k("LOG_LEVEL", "enum", "G", "INFO", choices=LOG_LEVELS, match="upper", replaced_by="EDGE_LOG_LEVEL"),
    _k("MONITOR_SERVICE_NAME", "str", "G", replaced_by="EDGE_MONITOR_SERVICE_NAME"),
    # H 已移除：程式不再讀取
    _k("EDGE_HEALTH_STALE_THRESHOLD_SEC", "str", "H"),
    _k("EDGE_MODE_SERVER_ENABLED", "str", "H"),
    _k("EDGE_MODE_SERVER_PORT", "str", "H"),
    _k("EDGE_MQTT_ENABLED", "bool", "H", "0"),
    _k("SMART_WAREHOUSE_ROOT", "str", "H"),
)

KEYS: dict[str, KeySpec] = {spec.name: spec for spec in _SPECS}
if len(KEYS) != len(_SPECS):  # pragma: no cover - 清單寫錯時 import 就失敗
    raise ValueError("duplicate key in env key list")

# launcher 等外部程式以 register() 補上自己讀的鍵。
_REGISTERED: dict[str, KeySpec] = {}


def register(*specs: KeySpec) -> None:
    """補上外部程式讀的鍵。同名同內容重複註冊沒有作用；同名但內容不同時拋 ValueError。"""
    for spec in specs:
        existing = KEYS.get(spec.name) or _REGISTERED.get(spec.name)
        if existing is None:
            _REGISTERED[spec.name] = spec
        elif existing != spec:
            raise ValueError(f"{spec.name} is already registered with a different spec")


def all_keys() -> dict[str, KeySpec]:
    """edge_core 的清單加上 register() 補上的鍵。"""
    return {**KEYS, **_REGISTERED}


__all__ = ["CATEGORIES", "KEYS", "KeySpec", "LOG_LEVELS", "TYPES", "all_keys", "register"]
