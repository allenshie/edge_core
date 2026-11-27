"""Edge 模組設定讀取。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from edge.env_rules import parse_bool


def _get_env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value is not None:
            return value
    return default


def _normalize_backend(value: str | None, default: str) -> str:
    return (value or default).strip().lower()


def _normalize_channel(backend: str, value: str | None, default: str) -> str:
    channel = (value or default).strip() or default
    if backend == "http":
        return channel if channel.startswith("/") else f"/{channel}"
    return channel[1:] if channel.startswith("/") else channel


def _normalize_resource_name(value: str | None, default: str) -> str:
    resource_name = (value or default).strip()
    return resource_name or default


def _parse_bgr_triplet(value: str | None, default: tuple[int, int, int]) -> tuple[int, int, int]:
    raw = (value or "").strip()
    if not raw:
        return default

    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != 3:
        raise ValueError("color must be formatted as 'b,g,r'")

    try:
        b = max(0, min(255, int(parts[0])))
        g = max(0, min(255, int(parts[1])))
        r = max(0, min(255, int(parts[2])))
    except ValueError as exc:
        raise ValueError("color channels must be integers") from exc

    return (b, g, r)


def _parse_optional_positive_int(value: str | None) -> int | None:
    raw = (value or "").strip()
    if not raw:
        return None
    parsed = int(raw)
    return parsed if parsed > 0 else None


@dataclass
class CameraConfig:
    camera_id: str = field(default_factory=lambda: os.environ.get("EDGE_CAMERA_ID", "cam01"))


@dataclass
class ModelConfig:
    name: str = field(default_factory=lambda: os.environ.get("EDGE_MODEL_NAME", "yolo11n"))
    weights_path: str = field(
        default_factory=lambda: os.environ.get("EDGE_MODEL_PATH", "./A6_PN001_20250806_yolov12s-dec_v1.pt")
    )
    confidence_threshold: float = field(default_factory=lambda: float(os.environ.get("EDGE_CONF_THRESHOLD", "0.5")))
    device: str | None = field(default_factory=lambda: os.environ.get("EDGE_MODEL_DEVICE"))
    tracker_config: str | None = field(
        default_factory=lambda: os.environ.get("EDGE_TRACKER_CONFIG", "trackers/bytetrack.yaml")
    )

    def resolve_tracker_config(self, project_root: Path | None = None) -> str | None:
        cfg = (self.tracker_config or "").strip()
        if not cfg:
            return None
        cfg_path = Path(cfg)
        if cfg_path.is_absolute():
            return str(cfg_path)
        search_root = project_root or Path(__file__).resolve().parents[2]
        candidate = (search_root / cfg_path).resolve()
        if candidate.exists():
            return str(candidate)
        return cfg


@dataclass
class OverlayConfig:
    show_track_info: bool = field(
        default_factory=lambda: parse_bool(os.environ.get("EDGE_VISUAL_SHOW_TRACK_INFO"), False)
    )
    show_score_info: bool = field(
        default_factory=lambda: parse_bool(os.environ.get("EDGE_VISUAL_SHOW_SCORE_INFO"), False)
    )
    detection_color_bgr: tuple[int, int, int] = field(
        default_factory=lambda: _parse_bgr_triplet(os.environ.get("EDGE_VISUAL_DETECTION_COLOR"), (0, 255, 0))
    )


# Backwards-compatible alias for external code that still imports the old name.
VisualizationConfig = OverlayConfig


@dataclass
class RtspConfig:
    url: str = field(default_factory=lambda: os.environ.get("EDGE_RTSP_URL", "rtsp://localhost:554/stream"))
    drop_frames: int = field(default_factory=lambda: int(os.environ.get("EDGE_RTSP_DROP_FRAMES", "2")))
    reconnect_seconds: float = field(default_factory=lambda: float(os.environ.get("EDGE_RTSP_RECONNECT", "1")))
    fps: float = field(default_factory=lambda: float(os.environ.get("EDGE_RTSP_FPS", "30")))
    frame_width: int | None = field(
        default_factory=lambda: int(os.environ.get("EDGE_RTSP_WIDTH")) if os.environ.get("EDGE_RTSP_WIDTH") else None
    )
    frame_height: int | None = field(
        default_factory=lambda: int(os.environ.get("EDGE_RTSP_HEIGHT")) if os.environ.get("EDGE_RTSP_HEIGHT") else None
    )
    decoder: str = field(default_factory=lambda: (os.environ.get("EDGE_RTSP_DECODER", "ffmpeg") or "ffmpeg").strip().lower())
    transport: str = field(default_factory=lambda: (os.environ.get("EDGE_RTSP_TRANSPORT", "tcp") or "tcp").strip().lower())
    ffmpeg_bin: str = field(default_factory=lambda: os.environ.get("EDGE_RTSP_FFMPEG_BIN", "ffmpeg") or "ffmpeg")
    # 保留字串，由 RTSP engine 在 decoder 為 ffmpeg 時檢查（0 表示由 ffmpeg 自動決定）。
    ffmpeg_threads: str = field(default_factory=lambda: (os.environ.get("EDGE_RTSP_FFMPEG_THREADS") or "").strip() or "2")
    ffmpeg_input_args: str = field(default_factory=lambda: os.environ.get("EDGE_RTSP_FFMPEG_INPUT_ARGS", ""))


@dataclass
class IntegrationConfig:
    api_base: str = field(default_factory=lambda: os.environ.get("INTEGRATION_API_BASE", "http://localhost:9000"))
    timeout_seconds: int = field(default_factory=lambda: int(os.environ.get("INTEGRATION_API_TIMEOUT", "5")))


@dataclass
class PublishConfig:
    enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_PUBLISH_ENABLED"), True))


@dataclass
class AppInboundMessagingConfig:
    backend: str = field(default_factory=lambda: _normalize_backend(os.environ.get("EDGE_APP_INBOUND_BACKEND"), "mqtt"))

    def __post_init__(self) -> None:
        if self.backend not in {"http", "mqtt"}:
            raise ValueError(f"unsupported app inbound backend: {self.backend}; allowed=http,mqtt")


@dataclass
class MqttConfig:
    host: str = field(default_factory=lambda: os.environ.get("EDGE_MQTT_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.environ.get("EDGE_MQTT_PORT", "1883")))
    qos: int = field(default_factory=lambda: int(os.environ.get("EDGE_MQTT_QOS", "0")))
    client_id: str | None = field(default_factory=lambda: os.environ.get("EDGE_MQTT_CLIENT_ID"))
    keepalive: int = field(default_factory=lambda: int(os.environ.get("EDGE_MQTT_KEEPALIVE", "15")))
    auth_enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_MQTT_AUTH_ENABLED"), False))
    username: str | None = field(default_factory=lambda: os.environ.get("EDGE_MQTT_USERNAME"))
    password: str | None = field(default_factory=lambda: os.environ.get("EDGE_MQTT_PASSWORD"))


@dataclass
class HttpMessagingConfig:
    listen_host: str = field(default_factory=lambda: os.environ.get("EDGE_HTTP_LISTEN_HOST", "0.0.0.0"))
    listen_port: int = field(default_factory=lambda: int(os.environ.get("EDGE_HTTP_LISTEN_PORT", "9000")))


@dataclass
class PhaseMessagingConfig:
    enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_PHASE_ENABLED"), True))
    channel: str = field(default_factory=lambda: os.environ.get("EDGE_PHASE_CHANNEL", "integration/phase"))
    resource_name: str = field(default_factory=lambda: os.environ.get("EDGE_PHASE_RESOURCE_NAME", "edge_mode"))


@dataclass
class EdgeEventMessagingConfig:
    backend: str = field(
        default_factory=lambda: _normalize_backend(os.environ.get("EDGE_EVENTS_BACKEND"), "http")
    )
    channel: str = field(default_factory=lambda: os.environ.get("EDGE_EVENTS_CHANNEL", ""))

    def __post_init__(self) -> None:
        default_channel = "/edge/events" if self.backend == "http" else "edge/events"
        self.channel = _normalize_channel(self.backend, self.channel, default_channel)


@dataclass
class MatchingResultConfig:
    enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_MATCHING_RESULT_ENABLED"), False))
    channel: str = field(default_factory=lambda: os.environ.get("EDGE_MATCHING_RESULT_CHANNEL", "integration/matching"))
    resource_name: str = field(
        default_factory=lambda: os.environ.get("EDGE_MATCHING_RESULT_RESOURCE_NAME", "matching_result_snapshot")
    )
    # 關閉時只有第一筆 matching result 記 INFO，之後記 DEBUG；開啟時每筆都記 INFO。
    log_enabled: bool = field(
        default_factory=lambda: parse_bool(os.environ.get("EDGE_MATCHING_RESULT_LOG_ENABLED"), False)
    )


@dataclass
class FileSourceConfig:
    path: str | None = field(default_factory=lambda: os.environ.get("EDGE_FILE_PATH"))
    loop: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_FILE_LOOP"), True))
    drop_frames: int = field(
        default_factory=lambda: int(
            os.environ.get("EDGE_FILE_DROP_FRAMES", os.environ.get("EDGE_RTSP_DROP_FRAMES", "0"))
        )
    )
    fps: float | None = field(
        default_factory=lambda: float(os.environ["EDGE_FILE_FPS"]) if os.environ.get("EDGE_FILE_FPS") else None
    )


@dataclass
class CameraSourceConfig:
    device: int = field(default_factory=lambda: int(os.environ.get("EDGE_CAMERA_DEVICE", "0")))
    drop_frames: int = field(default_factory=lambda: int(os.environ.get("EDGE_CAMERA_DROP_FRAMES", "0")))
    fps: float | None = field(
        default_factory=lambda: float(os.environ["EDGE_CAMERA_FPS"]) if os.environ.get("EDGE_CAMERA_FPS") else None
    )
    frame_width: int | None = field(
        default_factory=lambda: int(os.environ.get("EDGE_CAMERA_WIDTH"))
        if os.environ.get("EDGE_CAMERA_WIDTH")
        else None
    )
    frame_height: int | None = field(
        default_factory=lambda: int(os.environ.get("EDGE_CAMERA_HEIGHT"))
        if os.environ.get("EDGE_CAMERA_HEIGHT")
        else None
    )


@dataclass
class IngestionWorkerConfig:
    """Capture worker 的逾時、重連與卡住判定設定，所有 ingestion mode 共用。

    read timeout 與 stall 必須大於攝影機的 GOP（I-frame 間隔）：從 GOP 中間接上串流時，
    要等到下一個 I-frame 才解得出第一張畫面。
    """

    open_timeout_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_INGESTION_OPEN_TIMEOUT_SECONDS", "10"))
    )
    read_timeout_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_INGESTION_READ_TIMEOUT_SECONDS", "15"))
    )
    stall_seconds: float = field(default_factory=lambda: float(os.environ.get("EDGE_INGESTION_STALL_SECONDS", "20")))
    # 最近 stall_seconds 內少於這個張數就視為 stall；上游凍結但連線還在時，每次 read timeout 仍會放出一張舊畫面。
    stall_min_frames: int = field(default_factory=lambda: int(os.environ.get("EDGE_INGESTION_STALL_MIN_FRAMES", "5")))
    reconnect_max_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_INGESTION_RECONNECT_MAX_SECONDS", "30"))
    )
    worker_stop_timeout_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_INGESTION_WORKER_STOP_TIMEOUT_SECONDS", "2"))
    )
    max_stuck_workers: int = field(default_factory=lambda: int(os.environ.get("EDGE_INGESTION_MAX_STUCK_WORKERS", "3")))


@dataclass
class IngestionConfig:
    mode: str = field(default_factory=lambda: (os.environ.get("EDGE_INGEST_MODE", "rtsp") or "rtsp").strip().lower())
    rtsp: RtspConfig = field(default_factory=RtspConfig)
    file: FileSourceConfig = field(default_factory=FileSourceConfig)
    camera: CameraSourceConfig = field(default_factory=CameraSourceConfig)
    worker: IngestionWorkerConfig = field(default_factory=IngestionWorkerConfig)


@dataclass
class StreamingConfig:
    enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_STREAMING_ENABLED"), False))
    strategy: str = field(default_factory=lambda: os.environ.get("EDGE_STREAMING_STRATEGY", "cpu").strip().lower())
    url: str = field(default_factory=lambda: os.environ.get("EDGE_STREAMING_URL", "").strip())
    fps: float | None = field(
        default_factory=lambda: float(os.environ["EDGE_STREAMING_FPS"]) if os.environ.get("EDGE_STREAMING_FPS") else None
    )
    output_width: int | None = field(
        default_factory=lambda: _parse_optional_positive_int(os.environ.get("EDGE_STREAMING_OUT_WIDTH"))
    )
    output_height: int | None = field(
        default_factory=lambda: _parse_optional_positive_int(os.environ.get("EDGE_STREAMING_OUT_HEIGHT"))
    )
    queue_size: int = field(default_factory=lambda: int(os.environ.get("EDGE_STREAMING_QUEUE_SIZE", "30")))
    idle_timeout_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_STREAMING_IDLE_TIMEOUT", "3"))
    )
    restart_backoff_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_STREAMING_RESTART_BACKOFF", "1"))
    )
    recording: "RecordingConfig" = field(default_factory=lambda: RecordingConfig())


@dataclass
class RecordingConfig:
    enabled: bool = field(default_factory=lambda: parse_bool(os.environ.get("EDGE_STREAMING_RECORD_ENABLED"), False))
    output_dir: str = field(
        default_factory=lambda: (os.environ.get("EDGE_STREAMING_RECORD_OUTPUT_DIR", "./recordings") or "./recordings").strip()
        or "./recordings"
    )
    filename_template: str = field(
        default_factory=lambda: os.environ.get(
            "EDGE_STREAMING_RECORD_FILENAME_TEMPLATE",
            "{camera_id}_{phase}_{start_dt:%Y%m%d_%H%M%S}.mp4",
        ).strip()
        or "{camera_id}_{phase}_{start_dt:%Y%m%d_%H%M%S}.mp4"
    )


@dataclass
class EdgeConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    overlay: OverlayConfig = field(default_factory=OverlayConfig)
    ingestion: IngestionConfig = field(default_factory=IngestionConfig)
    streaming: StreamingConfig = field(default_factory=StreamingConfig)
    publish: PublishConfig = field(default_factory=PublishConfig)
    integration: IntegrationConfig = field(default_factory=IntegrationConfig)
    app_inbound: AppInboundMessagingConfig = field(default_factory=AppInboundMessagingConfig)
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    http_messaging: HttpMessagingConfig = field(default_factory=HttpMessagingConfig)
    phase_messaging: PhaseMessagingConfig = field(default_factory=PhaseMessagingConfig)
    edge_events: EdgeEventMessagingConfig = field(default_factory=EdgeEventMessagingConfig)
    matching_result: MatchingResultConfig = field(default_factory=MatchingResultConfig)
    ingestion_engine_class: str | None = field(default_factory=lambda: os.environ.get("INGESTION_ENGINE_CLASS"))
    inference_engine_class: str | None = field(default_factory=lambda: os.environ.get("INFERENCE_ENGINE_CLASS"))
    publish_engine_class: str | None = field(default_factory=lambda: os.environ.get("PUBLISH_ENGINE_CLASS"))
    streaming_engine_class: str | None = field(default_factory=lambda: os.environ.get("STREAMING_ENGINE_CLASS"))
    poll_interval: float = field(default_factory=lambda: float(os.environ.get("EDGE_POLL_INTERVAL", "5")))
    retry_backoff: float = field(default_factory=lambda: float(os.environ.get("EDGE_RETRY_BACKOFF", "5")))
    health_report_interval_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_HEALTH_REPORT_INTERVAL_SEC", "5"))
    )
    # 全部節點正常時健康摘要的間隔；0 或不大於 health_report_interval_seconds 時沿用後者。
    health_summary_interval_seconds: float = field(
        default_factory=lambda: float(os.environ.get("EDGE_HEALTH_SUMMARY_INTERVAL_SEC", "60"))
    )
    monitor_endpoint: str | None = field(default_factory=lambda: os.environ.get("MONITOR_ENDPOINT"))
    monitor_service_name: str | None = field(
        default_factory=lambda: os.environ.get("EDGE_MONITOR_SERVICE_NAME") or os.environ.get("MONITOR_SERVICE_NAME")
    )

    def __post_init__(self) -> None:
        if not self.monitor_service_name:
            self.monitor_service_name = f"edge-{self.camera.camera_id}"
        self.phase_messaging.channel = _normalize_channel(
            self.app_inbound.backend,
            self.phase_messaging.channel,
            "integration/phase",
        )
        self.phase_messaging.resource_name = _normalize_resource_name(
            self.phase_messaging.resource_name,
            "edge_mode",
        )
        self.matching_result.channel = _normalize_channel(
            self.app_inbound.backend,
            self.matching_result.channel,
            "integration/matching",
        )
        self.matching_result.resource_name = _normalize_resource_name(
            self.matching_result.resource_name,
            "matching_result_snapshot",
        )

    @property
    def rtsp(self) -> RtspConfig:
        return self.ingestion.rtsp

    @property
    def visualization(self) -> OverlayConfig:
        return self.overlay

    @visualization.setter
    def visualization(self, value: OverlayConfig) -> None:
        self.overlay = value


def load_config() -> EdgeConfig:
    return EdgeConfig()
