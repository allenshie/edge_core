## Edge 設定參考

環境變數完整說明請見 [`ENV.md`](ENV.md)。
若目前專案採用 `ScheduledInferenceEngine`，請優先參考 [`SCHEDULED_INFERENCE.md`](SCHEDULED_INFERENCE.md)；
本文件保留多實例啟動示例與操作注意事項。

### 多相機 runtime 範例

```bash
cp env/.env.cam02.example env/.env.cam02
set -a; source env/.env.cam02; set +a
python main.py
```

Messaging route 建議最少設定：

```env
EDGE_APP_INBOUND_BACKEND=mqtt
EDGE_PHASE_ENABLED=1
EDGE_PHASE_CHANNEL=integration/phase
EDGE_PHASE_RESOURCE_NAME=edge_mode
EDGE_EVENTS_BACKEND=http
EDGE_EVENTS_CHANNEL=/edge/events
EDGE_MATCHING_RESULT_ENABLED=1
EDGE_MATCHING_RESULT_CHANNEL=integration/matching
EDGE_MATCHING_RESULT_RESOURCE_NAME=matching_result_snapshot
```

- `EDGE_APP_INBOUND_BACKEND` 是 `phase` / `matching result` 共用的 inbound backend。
- `EDGE_PHASE_*` 控制 phase 更新來源與 `TaskContext` resource 名稱。
- `EDGE_MATCHING_RESULT_*` 控制 matching 結果訂閱與對應 resource 名稱。
- `EDGE_EVENTS_*` 控制 publish 目的地。
- 若 `EDGE_EVENTS_BACKEND=http`，channel 建議寫 `/edge/events`。
- 若 `EDGE_EVENTS_BACKEND=mqtt`，channel 建議寫 `edge/events`。

### 常用參數

若使用 `ScheduledInferenceEngine`，常用核心參數實際上是：

| 變數 | 說明 |
|------|------|
| `EDGE_RESOURCE_ROOT` | 相對路徑根目錄。 |
| `EDGE_SCHEDULE_PATH` | 指向 `schedule.json`。 |
| `INFERENCE_ENGINE_CLASS` | 設為 `edge.pipeline.tasks.inference.scheduled:ScheduledInferenceEngine`。 |
| `EDGE_CAMERA_ID` | 提供 camera-specific config 選擇。 |

其餘模型層設定建議改放到 `configs/models.yaml`，不要全部塞在 `.env`。
下列 `EDGE_VISUAL_*` 名稱保留為相容性，對應 `OverlayConfig` 的 streaming overlay 樣式設定。

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `EDGE_CAMERA_ID` | `cam01` | 邊緣節點對應的相機識別（整合端映射用）。|
| `EDGE_MODEL_NAME` | `yolo11n` | 推理模型名稱（用於 log）。|
| `EDGE_MODEL_PATH` | `./A6_PN001_20250806_yolov12s-dec_v1.pt` | Ultralytics YOLO 權重路徑；實際部署請設成自己的權重路徑，並把對應的 `.pt` 放到可讀位置。|
| `EDGE_MODEL_DEVICE` | *(自動)* | 指定 `cpu`、`cuda:0` 等裝置，留空由 Ultralytics 自動判斷。|
| `EDGE_TRACKER_CONFIG` | `trackers/bytetrack.yaml` | Ultralytics tracker 設定檔，填 `botsort.yaml`/`bytetrack.yaml` 使用官方 cfg，或改成相對/絕對路徑指向自訂 YAML。|
| `INFERENCE_ENGINE_CLASS` | *(未設定)* | 指定自訂推理引擎類別（`package.module:Class`），需繼承 `BaseInferenceEngine`。|
| `PUBLISH_ENGINE_CLASS` | *(未設定)* | 指定 `BasePublishEngine` 子類處理推論輸出。|
| `EDGE_MODE_DEFAULT` | `working_stage_1` | 未被整合端更新時的初始 mode。|
| `EDGE_APP_INBOUND_BACKEND` | `mqtt` | `phase` / `matching` 共享的 inbound backend。|
| `EDGE_PHASE_ENABLED` / `EDGE_PHASE_CHANNEL` / `EDGE_PHASE_RESOURCE_NAME` | `1` / `integration/phase` / `edge_mode` | phase 更新 route 與 resource 設定。|
| `EDGE_EVENTS_BACKEND` / `EDGE_EVENTS_CHANNEL` | `http` / `/edge/events` | edge 事件 publish route 設定。|
| `EDGE_MATCHING_RESULT_ENABLED` / `EDGE_MATCHING_RESULT_CHANNEL` / `EDGE_MATCHING_RESULT_RESOURCE_NAME` | `0` / `integration/matching` / `matching_result_snapshot` | matching result 訂閱與研究模式 label 設定；啟用後 `StreamingTask` 會以 `g:x, l:y` 呈現。|
| `EDGE_MATCHING_RESULT_LOG_ENABLED` | `0` | 收到 matching result 時是否每筆都記一行 INFO；`0` 時只有第一筆記 INFO，之後記為 DEBUG。|
| `EDGE_PUBLISH_ENABLED` | `1` | 是否啟用結果發布至外部整合端。|
| `EDGE_STREAMING_FPS` | *(不設定)* | 串流輸出 FPS，與 ingestion 節奏分離。|
| `EDGE_STREAMING_OUT_WIDTH` / `EDGE_STREAMING_OUT_HEIGHT` | *(未設定：不縮放)* | 串流輸出前縮放尺寸，兩者必須同時設定才會生效。|
| `EDGE_STREAMING_RECORD_ENABLED` | `0` | 是否將最終 streaming 畫面另外錄成 mp4。|
| `EDGE_STREAMING_RECORD_OUTPUT_DIR` | `./recordings` | 錄影輸出目錄，會自動建立。|
| `EDGE_STREAMING_RECORD_FILENAME_TEMPLATE` | `{camera_id}_{phase}_{start_dt:%Y%m%d_%H%M%S}.mp4` | 錄影檔名樣板，可用 `camera_id`、`phase`、`start_dt` 等欄位。|
| `EDGE_HEALTH_REPORT_INTERVAL_SEC` | `5` | 有節點異常或還在 `waiting` 時，健康回報定期摘要 log 的間隔；也是 publish 的 `capture_age_ms_max` 的統計區間（見 [HEALTH.md](HEALTH.md#log)）。|
| `EDGE_HEALTH_SUMMARY_INTERVAL_SEC` | `60` | 全部節點正常（`ok` 或 `disabled`）時定期摘要 log 的間隔；設為 `0` 或不大於 `EDGE_HEALTH_REPORT_INTERVAL_SEC` 時，一律沿用 `EDGE_HEALTH_REPORT_INTERVAL_SEC`。|
| `EDGE_VISUAL_SHOW_TRACK_INFO` | `0` | 控制 label 是否附加 `track_id`。|
| `EDGE_VISUAL_SHOW_SCORE_INFO` | `0` | 控制 state label 是否附加 `score`。|
| `EDGE_VISUAL_DETECTION_COLOR` | `0,255,0` | 偵測框與 label 背景顏色，格式為 `B,G,R`。 |
| `EDGE_INGEST_MODE` | `rtsp` | 取流模式：`rtsp`、`file` 或 `camera`。|
| `EDGE_FILE_PATH` | *(不設定)* | `file` 模式時必填，指向影片路徑。|
| `EDGE_FILE_LOOP` | `1` | 影片結束後是否自動從頭播放。|
| `EDGE_FILE_FPS` | *(不設定)* | `file` 模式下覆寫 workflow 節奏的 FPS。|
| `EDGE_FILE_DROP_FRAMES` | *(沿用 `EDGE_RTSP_DROP_FRAMES` 預設)* | 影片模式下每圈捨棄的影格數。|
| `EDGE_CAMERA_DEVICE` | `0` | `camera` 模式時使用的 device index。|
| `EDGE_CAMERA_FPS` | *(不設定)* | `camera` 模式目標 FPS。|
| `EDGE_CAMERA_WIDTH` / `EDGE_CAMERA_HEIGHT` | *(不設定)* | `camera` 模式解析度。|
| `EDGE_CAMERA_DROP_FRAMES` | `0` | `camera` 模式每圈捨棄的影格數。|
| `EDGE_RTSP_URL` | `rtsp://localhost:554/stream` | RTSP 模式的串流來源 URL。|
| `EDGE_RTSP_DROP_FRAMES` | `2` | 每圈讀取時丟棄的舊影格數。|
| `EDGE_RTSP_FPS` | `30` | 目標串流 FPS，決定取流節奏；設 `0` 表示不節流。|
| `EDGE_RTSP_WIDTH` / `EDGE_RTSP_HEIGHT` | *(不設定)* | 指定 RTSP 解碼後影格解析度。|
| `EDGE_RTSP_RECONNECT` | `1` 秒 | RTSP 連線失敗後重新連線等待秒數。|
| `EDGE_POLL_INTERVAL` | `5` 秒 | Workflow 迴圈等待秒數，也是 pipeline scheduler 的節拍控制。|
| `INTEGRATION_API_BASE` | `http://localhost:9000` | 模擬整合端 API 伺服器。|
| `MONITOR_ENDPOINT` | *(未設定)* | monitoring sidecar base URL。**已淘汰**：設定時啟動會記一次 WARNING（smart-workflow 0.2.0 的 `MonitoringClient`），請改用健康回報（見 [ENV.md 的「smart_health 回報」](ENV.md#smart_health-回報)）。|
| `EDGE_MONITOR_SERVICE_NAME` | `edge-{EDGE_CAMERA_ID}` | 上報到 monitoring server 的服務名稱。只和已淘汰的 `MONITOR_ENDPOINT` 一起使用。|
| `EDGE_LOG_LEVEL` | `INFO` | logging level，亦可透過 `LOG_LEVEL` 覆寫。|

### 設定注意事項

- `PipelineScheduler` 不再依 `EDGE_FILE_FPS`、`EDGE_CAMERA_FPS` 或 `EDGE_RTSP_FPS` 控制節奏；若設為 0，loop 以處理速度為準，否則使用 `EDGE_POLL_INTERVAL` 作為等待節拍。
- `edge/trackers/` 內已附 `bytetrack.yaml`/`botsort.yaml` 範本；若填寫相對路徑，會以 `edge` 專案根目錄解析。
- `EDGE_MQTT_*` 僅負責 broker 連線參數；`phase` / `matching` 的 backend 與 channel 請改由 `EDGE_APP_INBOUND_BACKEND`、`EDGE_PHASE_*`、`EDGE_MATCHING_RESULT_*` 設定。
- EdgeDetection 欄位定義與擴充方式請見 `edge/docs/DETECTIONS.md`。
- `EDGE_PHASE_ENABLED` 與 `EDGE_MATCHING_RESULT_ENABLED` 是獨立開關；當兩者都關閉時，`start_messaging_subscriber` 會直接跳過，不會建立任何 inbound 訂閱。
