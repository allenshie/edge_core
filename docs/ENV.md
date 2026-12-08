# Edge 環境變數說明

本文件整理 edge_core 可用的環境變數、預設值與輸入格式。

`edge_core/env/` 另外提供三份模板檔：

- `env/.env.example`
- `env/.env.cam01.example`
- `env/.env.cam02.example`

這些檔案只作為模板與 CI 臨時複製來源；實際部署時請改用 runtime `env/.env.camXX`，不要直接把 example 當成長期輸入檔。

**布林值的寫法：** `1`、`true`、`yes`、`on` 為開啟，`0`、`false`、`no`、`off` 為關閉（不分大小寫，前後空白不影響）。未設定或空白時用預設值；其他值也用預設值，啟動時會記警告（見[啟動時的檢查](#啟動時的檢查)）。

## 基本資訊

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_CAMERA_ID` | `cam01` | 邊緣節點識別。 |
| `EDGE_LOG_LEVEL` | `INFO` | Log 等級。 |

## 取流設定

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_INGEST_MODE` | `rtsp` | `rtsp` / `file` / `camera`。 |
| `INGESTION_ENGINE_CLASS` | *(未設定)* | 自訂取流引擎 class path（`module:Class` 或 `module.Class`），必須繼承 `BaseIngestionEngine`。未設定時依 `EDGE_INGEST_MODE` 選擇。 |
| `EDGE_RTSP_URL` | `rtsp://localhost:554/stream` | RTSP 來源 URL。 |
| `EDGE_RTSP_DROP_FRAMES` | `2` | 每輪丟棄舊影格數。 |
| `EDGE_RTSP_RECONNECT` | `1` | RTSP 重連退避的起始秒數；連續失敗時每次加倍，上限為 `EDGE_INGESTION_RECONNECT_MAX_SECONDS`。 |
| `EDGE_RTSP_FPS` | `30` | RTSP 模式目標 FPS。 |
| `EDGE_RTSP_WIDTH` / `EDGE_RTSP_HEIGHT` | *(未設定)* | RTSP 解碼輸出解析度。`ffmpeg` decoder 會縮放到這個尺寸（兩者都要設定）；未設定時每次連線先以 ffprobe 取得來源尺寸。`opencv` decoder 對網路串流通常會忽略這個設定。 |
| `EDGE_RTSP_DECODER` | `ffmpeg` | `ffmpeg`：以 ffmpeg 子程序解碼，停止時可以直接 kill，不會留下卡住的 worker；`opencv`：使用 `cv2.VideoCapture`（備援，例如 image 內沒有 ffmpeg 時）。兩者解出的畫面逐位元相同。 |
| `EDGE_RTSP_TRANSPORT` | `tcp` | `tcp` 或 `udp`（僅 `ffmpeg` decoder）。 |
| `EDGE_RTSP_FFMPEG_BIN` | `ffmpeg` | ffmpeg 執行檔；ffprobe 取同一個目錄下的執行檔。啟動時找不到會直接報錯。 |
| `EDGE_RTSP_FFMPEG_THREADS` | `2` | ffmpeg 的解碼執行緒數（`-threads`），只用於 `ffmpeg` decoder；`0` 表示由 ffmpeg 自動決定。預設 2 的原因：自動決定時依核心數開十幾條執行緒，解碼的記憶體約加倍（32 執行緒的主機上約 1.2 GB，設 2 時約 600 MB），輸出也會延後約「執行緒數 − 1」張畫面。高解析度或高 fps 的來源跟不上時調高（例如 `4`），並確認 capture fps 等於攝影機 fps。不是 0 以上的整數時，啟動時直接報錯。 |
| `EDGE_RTSP_FFMPEG_INPUT_ARGS` | *(空)* | 額外的 ffmpeg 輸入參數，插在 `-i` 之前，例如硬體解碼參數。放在 `EDGE_RTSP_FFMPEG_THREADS` 之後，同一個參數以這裡為準。 |
| `EDGE_FILE_PATH` | *(未設定)* | `file` 模式影片路徑。 |
| `EDGE_FILE_LOOP` | `1` | 影片結束後是否重播。 |
| `EDGE_FILE_FPS` | *(未設定)* | `file` 模式目標 FPS。 |
| `EDGE_FILE_DROP_FRAMES` | *(沿用 RTSP)* | `file` 模式丟幀數。 |
| `EDGE_CAMERA_DEVICE` | `0` | `camera` 模式的本機攝影機 device index。 |
| `EDGE_CAMERA_FPS` | *(未設定)* | `camera` 模式希望設定的 FPS。 |
| `EDGE_CAMERA_WIDTH` / `EDGE_CAMERA_HEIGHT` | *(未設定)* | `camera` 模式解析度設定。 |
| `EDGE_CAMERA_DROP_FRAMES` | `0` | `camera` 模式每輪丟棄舊影格數。 |

### Capture worker（所有模式共用）

每次連線由一個 capture worker 負責（一條 thread 加上一個來源），由 engine 內的 supervisor 監看。超過 stall 時間沒有新畫面就停止並更換 worker，依退避時間重連。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_INGESTION_OPEN_TIMEOUT_SECONDS` | `10` | 開啟 URL 來源的逾時（OpenCV `CAP_PROP_OPEN_TIMEOUT_MSEC`）。 |
| `EDGE_INGESTION_READ_TIMEOUT_SECONDS` | `15` | 讀取 URL 來源的逾時（OpenCV `CAP_PROP_READ_TIMEOUT_MSEC`）。**必須大於攝影機的 GOP（I-frame 間隔）**：從 GOP 中間接上串流時，要等到下一個 I-frame 才會有第一張畫面，太短會一直重連。 |
| `EDGE_INGESTION_STALL_SECONDS` | `20` | stall 判定的時間視窗：最近這段時間內的畫面少於 `EDGE_INGESTION_STALL_MIN_FRAMES` 張，就更換 worker。開啟階段的寬限為 open timeout 加上這個值。應大於 read timeout。 |
| `EDGE_INGESTION_STALL_MIN_FRAMES` | `5` | 時間視窗內最少需要的畫面數。上游凍結但 TCP 連線還在時，每次 read timeout 仍會放出一張舊畫面，只看「最後一張畫面的時間」會一直被重置，所以改看視窗內的張數。設為 `1` 等於只看最後一張畫面。來源 fps 必須高於 `MIN_FRAMES / STALL_SECONDS`（預設 0.25 fps），否則會被誤判。 |
| `EDGE_INGESTION_RECONNECT_MAX_SECONDS` | `30` | 重連退避的上限秒數。 |
| `EDGE_INGESTION_WORKER_STOP_TIMEOUT_SECONDS` | `2` | 要求 worker 停止後等待的秒數；逾時仍未結束就列為卡住的 worker。 |
| `EDGE_INGESTION_MAX_STUCK_WORKERS` | `3` | 卡住的 worker 達到這個數量時，ingestion 標記為 fatal，判斷為無法恢復（見 [HEALTH.md](HEALTH.md#ingestion-fatal)）。 |

## 推理與排程

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `INFERENCE_ENGINE_CLASS` | *(未設定)* | 自訂推理引擎 class path。 |
| `EDGE_MODEL_NAME` | `yolo11n` | 單模型模式名稱。 |
| `EDGE_MODEL_PATH` | `./A6_PN001_20250806_yolov12s-dec_v1.pt` | 單模型權重。 |
| `EDGE_CONF_THRESHOLD` | `0.5` | 信心門檻。 |
| `EDGE_MODEL_DEVICE` | *(未設定)* | `cpu` / `cuda:0` 等。 |
| `EDGE_MODEL_DEVICE_FALLBACK` | `cpu` | 指定 `cuda` 但無法使用時（沒有 torch、沒有 GPU、index 超出範圍）的處理：`cpu` 改用 CPU 並記 WARNING；`none` 直接拋 `ValueError`；其他值記 WARNING 後不指定 device，交給模型自行決定。 |
| `EDGE_TRACKER_CONFIG` | `trackers/bytetrack.yaml` | Ultralytics tracker 設定。 |
| `EDGE_SCHEDULE_PATH` | *(EDGE_RESOURCE_ROOT 下的 schedule.json)* | phase 排程檔。 |
| `EDGE_MODELS_CONFIG` | `configs/models.yaml` | 模型共用設定檔路徑；`YoloDetectionModel` / `YoloPoseModel` 預設從此載入設定。 |
| `EDGE_RESOURCE_ROOT` | *(執行目錄)* | 相對路徑解析根目錄。 |

### 堆高機活動判斷（ScheduledInferenceEngine）

排程模式 `interval_when_idle` 的任務只在堆高機閒置時執行。閒置與否依 `EDGE_FORKLIFT_SOURCE_TASKS` 任務的偵測結果判斷。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_FORKLIFT_SOURCE_TASKS` | `detect_and_track` | 用來判斷堆高機活動的任務名稱，逗號分隔。 |
| `EDGE_FORKLIFT_CLASS_NAMES` | `forklift` | 視為堆高機的類別名稱，逗號分隔。 |
| `EDGE_FORKLIFT_MIN_SCORE` | `0.4` | 偵測分數達到這個值才算看到堆高機。 |
| `EDGE_FORKLIFT_ACTIVE_HOLD_SECONDS` | `10` | 最後一次看到堆高機後，這段時間內仍視為活動中。 |
| `EDGE_FORKLIFT_IDLE_SECONDS` | *(同 `EDGE_FORKLIFT_ACTIVE_HOLD_SECONDS`)* | 最後一次看到堆高機後，超過這個秒數視為閒置。 |

## 串流輸出（StreamingTask）

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `STREAMING_ENGINE_CLASS` | *(未設定)* | 自訂串流引擎 class path。例如使用優化版：`edge.pipeline.tasks.streaming.engine:ShmStreamingEngine`。 |
| `EDGE_STREAMING_ENABLED` | `0` | 是否啟用串流輸出。 |
| `EDGE_STREAMING_URL` | *(空字串)* | 推流目標 URL（通常 RTMP）。 |
| `EDGE_STREAMING_STRATEGY` | `cpu` | `cpu` (`libx264`) 或 `gpu` (`h264_nvenc`)。 |
| `EDGE_STREAMING_FPS` | *(未設定)* | 推流輸出 FPS，與取流節奏獨立。 |
| `EDGE_STREAMING_OUT_WIDTH` | *(未設定：不縮放)* | 串流輸出縮放寬；需與 `EDGE_STREAMING_OUT_HEIGHT` 同時設定才會生效。 |
| `EDGE_STREAMING_OUT_HEIGHT` | *(未設定：不縮放)* | 串流輸出縮放高；在 `_draw_detections()` 後先縮放，再送入 ffmpeg 編碼。 |
| `EDGE_STREAMING_QUEUE_SIZE` | `30` | streaming queue 長度。 |
| `EDGE_STREAMING_IDLE_TIMEOUT` | `3` | 無幀超時秒數；超時會停流並關 ffmpeg。 |
| `EDGE_STREAMING_RESTART_BACKOFF` | `1` | ffmpeg 重啟最小間隔秒數。 |
| `EDGE_STREAMING_SHM_MB` | `30` | `ShmStreamingEngine` 專用：共享記憶體大小（MB）。4K 建議 30，1080p 建議 10。 |


## Phase 與流程控制

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_MODE_DEFAULT` | `working_stage_1` | 初始 phase。 |
| `EDGE_MODE_STRATEGY` | `external` | `external` 由整合端更新 mode，搭配 `EDGE_PHASE_*` route 使用。 |
| `EDGE_POLL_INTERVAL` | `5` | workflow loop 間隔，也是 pipeline scheduler 的等待節拍；設為 `0` 時不額外 sleep，loop 以處理速度為準。 |
| `EDGE_RETRY_BACKOFF` | `5` | 任務失敗重試間隔。 |

## 健康

edge_core 對外提供兩種健康資訊，對象不同，各自設定：

| | k8s probe | smart_health 回報 |
| --- | --- | --- |
| 端點 | `/startupz`、`/healthz`、`/readyz` | `/status`、`/topology` |
| 給誰看 | kubelet | Health App、維運人員 |
| 內容 | 200／503 | 各節點的燈號、原因、metrics |
| 提供者 | smart-workflow `HealthServer` | smart-health-record `StatusServer` |
| 設定 | `EDGE_HEALTH_SERVER_*`，預設關閉 | `EDGE_HEALTH_STATUS_*`，設定 port 才啟動 |
| 場域 | k8s、docker | Orin、k8s |

兩者的關係在 `/healthz`：`EDGE_HEALTH_ENABLED=1` 且不是觀察模式（`EDGE_HEALTH_EXIT_ON_FAILURE=1`）時，`/healthz` 改用回報執行緒的「無法恢復」判斷，四個條件都成立才回 200：已啟動、未停止、判斷正常，而且判斷在 5 秒內更新過。觀察模式或 `EDGE_HEALTH_ENABLED=0` 時，`/healthz` 依主迴圈心跳與 `EDGE_HEALTH_LIVENESS_TIMEOUT_SECONDS` 判斷。`/startupz`、`/readyz` 在兩種情況下的判斷相同。端點合約、probe 範例與判讀方式見 [HEALTH.md](HEALTH.md)。

**兩個開關各自獨立，可以任意組合：** `EDGE_HEALTH_ENABLED`（預設 `1`）管健康回報、暖機、systemd 通知與 StatusServer；`EDGE_HEALTH_SERVER_ENABLED`（預設 `0`）只管 probe server。例如 Orin 上通常只開健康回報，k8s 上兩者都開。

### k8s probe

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_HEALTH_SERVER_ENABLED` | `0` | 啟用內建健康檢查 HTTP server。 |
| `EDGE_HEALTH_SERVER_HOST` | `0.0.0.0` | 健康檢查 server 綁定 host。 |
| `EDGE_HEALTH_SERVER_PORT` | `8081` | 健康檢查 server port。 |
| `EDGE_HEALTH_LIVENESS_TIMEOUT_SECONDS` | `30` | `/healthz` loop 心跳逾時門檻。只在觀察模式或停用健康回報時使用。 |
| `EDGE_HEALTH_READINESS_TIMEOUT_SECONDS` | `30` | `/readyz` 最近進度逾時門檻。 |
| `EDGE_HEALTH_STARTUP_GRACE_SECONDS` | `10` | startup 完成後首次 loop/progress 寬限秒數。 |

### smart_health 回報

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_HEALTH_ENABLED` | `1` | 總開關。`0` 時不建立 HealthMonitor、不啟動 StatusServer、不暖機、不送 systemd 通知，行為和導入前相同（systemd 需要搭配 `health-disabled.conf`，見 [DEPLOY_ORIN.md](DEPLOY_ORIN.md)）。 |
| `EDGE_HEALTH_EXIT_ON_FAILURE` | `1` | `0` 為觀察模式：照常判斷並寫 CRITICAL log，但不結束程式。 |
| `EDGE_HEALTH_REPORT_INTERVAL_SEC` | `5` | 健康回報定期摘要 log 的間隔秒數，也是 publish 的 `capture_age_ms_max` 的統計區間（見 [HEALTH.md](HEALTH.md#log)）。全部節點正常時摘要改用 `EDGE_HEALTH_SUMMARY_INTERVAL_SEC`。 |
| `EDGE_HEALTH_SUMMARY_INTERVAL_SEC` | `60` | 全部節點正常（`ok` 或 `disabled`）時定期摘要 log 的間隔秒數；有節點異常時改用 `EDGE_HEALTH_REPORT_INTERVAL_SEC`。設為 `0` 或不大於 `EDGE_HEALTH_REPORT_INTERVAL_SEC` 時，一律每 `EDGE_HEALTH_REPORT_INTERVAL_SEC` 秒一行。 |
| `EDGE_HEALTH_STATUS_HOST` | `127.0.0.1` | StatusServer 綁定位址；Orin 設 `0.0.0.0`，只開放內網。 |
| `EDGE_HEALTH_STATUS_PORT` | *(未設定)* | 設定時啟動 StatusServer（`GET /status`）。cam01～cam06 用 18081～18086。綁定失敗時記 ERROR，程式繼續執行。 |
| `EDGE_HEALTH_STALE_AFTER_SECONDS` | *(未設定)* | 覆寫主迴圈節點的 stale 門檻；未設定時為 `max(5, 3 × EDGE_POLL_INTERVAL, 11)`（11 為 `infer` 的 stuck 門檻 10 秒加 1），`EDGE_POLL_INTERVAL=0` 以 1 秒計算。 |
| `EDGE_HEALTH_LOOP_TIMEOUT_SECONDS` | `30` | 主迴圈超過這個秒數沒有跑完一輪就判斷為無法恢復。必須大於 `EDGE_POLL_INTERVAL + EDGE_RETRY_BACKOFF`，否則啟動時拋 `ValueError`。 |

## MQTT 協議參數

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_MQTT_HOST` | `localhost` | broker host。 |
| `EDGE_MQTT_PORT` | `1883` | broker port。 |
| `EDGE_MQTT_QOS` | `0` | MQTT QoS，同時套用到 publish 與 subscribe。原因見下方說明。 |
| `EDGE_MQTT_KEEPALIVE` | `15` | MQTT keepalive 秒數，傳給 `smart_messaging_core` 的 `MqttConfig.keepalive`。原本固定 60 秒；改短是為了更快發現斷線，需要舊行為時設為 `60`。 |
| `EDGE_MQTT_CLIENT_ID` | *(未設定)* | MQTT client id。 |
| `EDGE_MQTT_AUTH_ENABLED` | `0` | 是否啟用 MQTT 帳密驗證。 |
| `EDGE_MQTT_USERNAME` | *(未設定)* | MQTT 使用者名稱（`EDGE_MQTT_AUTH_ENABLED=1` 時必填）。 |
| `EDGE_MQTT_PASSWORD` | *(未設定)* | MQTT 密碼（建議透過 Secret 或 env 注入）。 |
| `EDGE_MQTT_LOG_THROTTLE_SECONDS` | `60` | `smart_messaging_core` MQTT 警告的節流時間窗：同一種警告在窗口內只輸出第一筆，下一筆會附上略過的筆數。設為 `0` 關閉節流。 |

**QoS 0 的取捨：** QoS 1 的訊息會留在 paho client 的佇列中等待 PUBACK，`smart_messaging_core` 0.1.3 起已設定 `max_queued_messages=1000`，佇列不會無限增加，但 broker 斷線或回應慢時仍會累積到上限、占用記憶體。QoS 0 在斷線時直接丟棄訊息（publish 回傳失敗），不會排隊。正式環境的舊版 edge 在 QoS 1 下一週內記憶體從 1.2GB 升到 1.8GB，改成 QoS 0 後維持 1.2GB。訂閱端的影響很小：paho 預設 `clean_session=True`，broker 本來就不會替離線的 client 保留訊息，QoS 1 只多保護連線中斷當下正在傳送的訊息。phase 這類狀態訊息建議由 App 端以 retain 發布，重連後就能拿到最新值。

## Messaging Routes

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_APP_INBOUND_BACKEND` | `mqtt` | 供 app 端訂閱的共用 backend；`phase` 與 `matching result` 都會共用這個設定。 |
| `EDGE_PHASE_ENABLED` | `1` | 是否訂閱 phase 更新。關閉時 `ScheduledInferenceEngine` 會維持本地預設 mode。 |
| `EDGE_PHASE_CHANNEL` | `integration/phase` | phase 更新 route channel；會依 `EDGE_APP_INBOUND_BACKEND` 正規化。 |
| `EDGE_PHASE_RESOURCE_NAME` | `edge_mode` | phase/mode 寫入 `TaskContext` 的 resource key。 |
| `EDGE_EVENTS_BACKEND` | `http` | edge 推理事件 route backend；可設 `http` / `mqtt` / `none`。也決定健康回報的外部節點（`mqtt` 或 `event-api`）；`none` 且沒有設定 `PUBLISH_ENGINE_CLASS` 時不送出事件，`publish` 每輪跳過、顯示為停用。見 [HEALTH.md 的「外部節點」](HEALTH.md#外部節點)。 |
| `EDGE_EVENTS_CHANNEL` | `/edge/events`（backend=`http`）或 `edge/events`（backend=`mqtt`） | edge 推理事件 route channel。 |
| `EDGE_MATCHING_RESULT_ENABLED` | `0` | 是否訂閱 matching broadcast；啟用後 `StreamingTask` 會改用研究模式 label（`g:x, l:y`）。 |
| `EDGE_MATCHING_RESULT_LOG_ENABLED` | `0` | 收到 matching result 時是否每筆都記一行 INFO。`0` 時只有第一筆記 INFO，之後的更新記為 DEBUG；`1` 時每筆一行 INFO，matching 每秒更新一次的場域約每秒一行。 |
| `EDGE_MATCHING_RESULT_CHANNEL` | `integration/matching` | matching result route channel；會依 `EDGE_APP_INBOUND_BACKEND` 正規化。 |
| `EDGE_MATCHING_RESULT_RESOURCE_NAME` | `matching_result_snapshot` | matching snapshot 寫入 `TaskContext` 的 resource key。 |
| `EDGE_HTTP_LISTEN_HOST` | `0.0.0.0` | 當 route backend=`http` 且需要接收 webhook subscribe 時，本地 HTTP listen host。 |
| `EDGE_HTTP_LISTEN_PORT` | `9000` | 當 route backend=`http` 且需要接收 webhook subscribe 時，本地 HTTP listen port。 |

> `EDGE_APP_INBOUND_BACKEND` 只決定 app inbound route 共用的 backend；`EDGE_PHASE_ENABLED` 與 `EDGE_MATCHING_RESULT_ENABLED` 各自控制是否註冊訂閱。當所有 inbound route 都關閉時，`start_messaging_subscriber` 會直接跳過，不會額外啟動訂閱工作。

## 發布與整合

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_PUBLISH_ENABLED` | `1` | 是否啟用結果發布至外部整合端。 |
| `PUBLISH_ENGINE_CLASS` | *(未設定)* | 自訂發布引擎 class path。預設使用 `MessagingPublishEngine`（依 `EDGE_EVENTS_BACKEND` 送出）。`DefaultPublishEngine` 一律 HTTP POST 到 `INTEGRATION_API_BASE` 加上 `/edge/events`，使用時 `EDGE_EVENTS_BACKEND` 請設為 `http`。 |
| `INTEGRATION_API_BASE` | `http://localhost:9000` | 整合端 API base URL。 |
| `INTEGRATION_API_TIMEOUT` | `5` | API timeout 秒數。 |

## 疊圖（OverlayConfig / StreamingTask）

視覺輸出已由 `StreamingTask` 負責，這裡只保留疊圖樣式參數。
環境變數名稱仍沿用 `EDGE_VISUAL_*`，但語意已縮為 overlay styling。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_VISUAL_SHOW_TRACK_INFO` | `0` | 是否在 label 顯示 `track_id`。僅在 `track_id` 不為 `None` 時附加。 |
| `EDGE_VISUAL_SHOW_SCORE_INFO` | `0` | 是否在 state label 顯示 `score`。 |
| `EDGE_VISUAL_DETECTION_COLOR` | `0,255,0` | 偵測框與 label 背景色，格式為 `B,G,R`，符合 OpenCV 色彩順序。 |

## 錄影（StreamingTask）

錄影會沿用 streaming 的最終輸出畫面，因此 `fps` / `image_size` 不另外重複設定。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `EDGE_STREAMING_RECORD_ENABLED` | `0` | 是否將最終 streaming 畫面另外錄成 mp4。 |
| `EDGE_STREAMING_RECORD_OUTPUT_DIR` | `./recordings` | 錄影輸出目錄，會自動建立。 |
| `EDGE_STREAMING_RECORD_FILENAME_TEMPLATE` | `{camera_id}_{phase}_{start_dt:%Y%m%d_%H%M%S}.mp4` | 錄影檔名樣板，可用 `camera_id`、`phase`、`start_dt` 等欄位。 |

## 執行緒（程式不讀）

edge_core 不讀這兩個鍵，由函式庫讀取。外層專案的 systemd unit 與映像預設設為 `1`；列在這裡是為了讓啟動時的檢查認得它們。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `OPENBLAS_NUM_THREADS` | *(未設定)* | numpy 的 OpenBLAS 執行緒數。未設定時依核心數建立執行緒池，可能在每幀之間空轉、佔用數個核心。 |
| `OMP_NUM_THREADS` | *(未設定)* | OpenMP 的執行緒數。 |

## 舊名

仍然讀取，但啟動時會記警告，請改用新名稱。新名稱有值時以新名稱為準；同一組的舊名都有值時，以表格中排在前面的為準。

| 舊名 | 新名稱 |
| --- | --- |
| `LOG_LEVEL` | `EDGE_LOG_LEVEL` |
| `EDGE_DEMO_DEFAULT` | `EDGE_MODE_DEFAULT` |
| `EDGE_DEMO_DEFAULT_PHASE` | `EDGE_MODE_DEFAULT` |
| `EDGE_DEMO_SCHEDULE_PATH` | `EDGE_SCHEDULE_PATH` |

## 已移除

程式不再讀取，設定了也沒有作用；啟動時會記警告，可以從 env 檔、ConfigMap 刪除。

| 變數 | 原因 |
| --- | --- |
| `EDGE_MODE_SERVER_ENABLED` | 內建的 mode server 已移除（`c50bc0e`）；mode 改由整合端經 `EDGE_PHASE_*` route 更新。 |
| `EDGE_MODE_SERVER_PORT` | 同上。 |
| `EDGE_HEALTH_STALE_THRESHOLD_SEC` | 只給舊的健康摘要使用，隨健康摘要移除；主迴圈節點的 stale 門檻改用 `EDGE_HEALTH_STALE_AFTER_SECONDS`。 |
| `EDGE_MQTT_ENABLED` | 沒有任何程式讀取這個設定；是否使用 MQTT 由 `EDGE_EVENTS_BACKEND`、`EDGE_APP_INBOUND_BACKEND` 決定。`MqttConfig.enabled` 欄位一併移除。 |
| `SMART_WAREHOUSE_ROOT` | 只有 `edge/camera_registry.py` 讀取，這個模組沒有被使用，已刪除。 |
| `MONITOR_ENDPOINT` | 健康狀態改由 smart_health 回報（見 [smart_health 回報](#smart_health-回報)），舊的 monitoring client 已淘汰。 |
| `EDGE_MONITOR_SERVICE_NAME` | 同上。 |
| `MONITOR_SERVICE_NAME` | 同上（`EDGE_MONITOR_SERVICE_NAME` 的舊名）。 |

## 啟動時的檢查

edge 啟動時（`setup_logging()` 之後、讀取設定之前）依鍵清單 `edge/env_rules/` 檢查環境變數，結果寫在 logger `edge.env`：

- 沒有問題時一行 INFO（檢查了幾個鍵）。
- 有問題時一行 WARNING 摘要（項數），接著每項一行 WARNING，格式為 `鍵: 說明`。
- **只警告，不擋啟動**，也不影響 `/status`、`/healthz` 與 `EDGE_HEALTH_EXIT_ON_FAILURE`。原本就會讓啟動失敗的值（例如數字轉換失敗、不支援的 backend）照舊失敗，檢查的警告會先出現在 log 裡。

| 規則 | 內容 |
| --- | --- |
| 型別 | 整數、小數、port（1～65535）轉換失敗或超出範圍；布林值無法辨識；列舉不在可選值（`EDGE_INGEST_MODE`、`EDGE_RTSP_DECODER`、`EDGE_RTSP_TRANSPORT`、`EDGE_EVENTS_BACKEND`、`EDGE_APP_INBOUND_BACKEND`、`EDGE_STREAMING_STRATEGY`、`EDGE_LOG_LEVEL`、`EDGE_MQTT_QOS`）。空白視為未設定，不警告。 |
| 條件必填 | `EDGE_INGEST_MODE` 為 `rtsp`（含未設定）時要有 `EDGE_RTSP_URL`，為 `file` 時要有 `EDGE_FILE_PATH`；`EDGE_EVENTS_BACKEND` 為 `mqtt`，或 `EDGE_APP_INBOUND_BACKEND` 為 `mqtt` 且 `EDGE_PHASE_ENABLED`、`EDGE_MATCHING_RESULT_ENABLED` 至少一個開啟時，要有 `EDGE_MQTT_HOST`；`EDGE_EVENTS_BACKEND=mqtt` 時要有 `EDGE_EVENTS_CHANNEL`；`EDGE_MQTT_AUTH_ENABLED` 開啟時要有帳密；`EDGE_STREAMING_ENABLED` 開啟時要有 `EDGE_STREAMING_URL`。 |
| 靜默預設 | `EDGE_CAMERA_ID` 未設定或空白（未設定時程式會用 `cam01`）。 |
| 佔位字串 | 值含範本的佔位寫法 `<大寫字母、數字、底線>`，例如 `<CAMERA_IP>`。 |
| 未知鍵 | `EDGE_` 開頭但不在清單的鍵；只差一兩個字時附上最相近的現行鍵名。k8s 依 Service 名稱自動加入的連結變數（`*_SERVICE_HOST`、`*_SERVICE_PORT*`、`*_PORT_<數字>_TCP*` 等，以及值為 `tcp://…` 的 `*_PORT`）不算。其他前綴的鍵不檢查。 |
| 舊名 | 見[舊名](#舊名)。 |
| 已移除 | 見[已移除](#已移除)。 |

**訊息不印值：** 只有整數、小數、布林、port、列舉型別的鍵會印出收到的值（方便看出打錯什麼）；佔位字串只印 `<…>` 本身。其他鍵（路徑、URL、帳密等）一律不印值，因為 URL 或密碼的其他部分可能是真的帳密。

launcher 等外部程式自己讀的鍵，由它在呼叫 `edge.main.main()` 之前以 `edge.env_rules.register()` 補進清單，就不會被當成未知鍵。

## schedule.json 新格式

推薦 phase 定義：

```json
{
  "working": {
    "streaming": { "enabled": true },
    "tasks": [
      {"name": "detect_and_track", "mode": "every_frame", "model_class": "edge.pipeline.tasks.inference.models:YoloDetectionModel"}
    ]
  },
  "non_working": {
    "streaming": { "enabled": false },
    "tasks": [
      {"name": "cargo_pose", "mode": "replay_last", "source_task": "cargo_pose", "interval_seconds": 180, "model_class": "models.cargo_pose:CargoPoseModel"}
    ]
  }
}
```

相容舊格式：`{"working": [ ... ]}` 仍可讀。

## 串流啟動與 MediaMTX

串流輸出相關的環境變數、MediaMTX 啟動指令與本地驗證方式，請參考 [STREAMING.md](STREAMING.md)。
