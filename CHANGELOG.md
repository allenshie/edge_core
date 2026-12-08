# Changelog

## 未發布（事件送出對象的外部節點，smart-health-record 0.2.0）

### 依賴

- smart-workflow 改為 `aed9c8df0e7b09566628b4dfa6e2ef9bf073a916`（tag `v0.2.2`，只把依賴改成 `smart-health-record>=0.2.0`，程式不變）；smart-health-record 0.1.1 → 0.2.0。其他套件不變。

### 新增

- **外部節點：** `/status` 多了 `externals`，代表事件送往的對象，依 `EDGE_EVENTS_BACKEND` 決定：`mqtt` 時為 `mqtt`（`MQTT broker`，連線型），`http` 時為 `event-api`（`Event API`，請求型），`none` 或 `EDGE_PUBLISH_ENABLED=0` 時不建立。`publish` 以 `externals` 宣告用到它。需要 Health App 0.4.0 以上才看得到；舊版 Health App 會忽略，不會出錯。見 `docs/HEALTH.md`「外部節點」。
  - mqtt：`publish` 每一輪（包括跳過的輪次）讀一次連線狀態，改變時才記錄。
  - http：每次發布記成功或失敗（reason `publish_failed`），metric `last_status` 為狀態碼或 `"failed"`。

### 行為改變

- **事件送出對象無法使用時，`publish` 不再轉紅：** 原本 broker 斷線時 `publish` 依 `messaging` 依賴轉紅（`dependency_unavailable`）。現在由外部節點轉紅，`publish` 顯示灰色 `waiting`（`external_unavailable`，`外部 mqtt 無法使用`）。`publish` 的 `messaging` 依賴移除。
- **對方造成的發布失敗記為 skipped：** http 發布失敗，或 mqtt 發布失敗且這一輪讀到斷線時，`publish` 記為 skipped，失敗記在外部節點。mqtt 連線正常（或無法判斷）卻發布失敗時，照舊記為 failed（`publish_failed`）。
- **`EDGE_EVENTS_BACKEND=none`：** 沒有設定 `PUBLISH_ENGINE_CLASS` 時，`publish` 不再呼叫 engine，每一輪記為 skipped（`events_backend_none`），`/status` 顯示為 `disabled`，啟動時寫一行 INFO。原本每一輪都有 `Unknown route` WARNING，`publish` 一直是 failed。有設定 `PUBLISH_ENGINE_CLASS` 時照常呼叫 engine。
- 健康摘要 log 只列節點，不列外部節點（smart-workflow 0.2.2 照舊）。

### 文件

- `docs/HEALTH.md`：新增「外部節點」，改寫節點表、`/status` 範例、Metrics、「從 `/status` 與 log 判斷」與 MQTT broker 斷線的實測時間（broker 沒有回應但連線未關閉時約 15～30 秒，原本寫約 19 秒）。
- `docs/ENV.md`、`docs/EXTENDING.md`：`DefaultPublishEngine` 一律 HTTP POST 到 `INTEGRATION_API_BASE` 加上 `/edge/events`，使用時 `EDGE_EVENTS_BACKEND` 請設為 `http`；修正自訂 publish engine 的方法簽名。

## 未發布（減少 log 噪音，smart-workflow 0.2.1）

### 依賴

- smart-workflow 改為 `3d211114c594b55b4f919c6a772cdddf0d98761a`（tag `v0.2.1`）。其他套件不變。

### 新增

- `EDGE_MATCHING_RESULT_LOG_ENABLED`（預設 `0`）：收到 matching result 時是否每筆都記 INFO，見 `docs/ENV.md`「Messaging Routes」。
- `EDGE_HEALTH_SUMMARY_INTERVAL_SEC`（預設 `60`）：全部節點正常時定期健康摘要的間隔，傳給 smart-workflow 的 `HealthRuntime(summary_ok_interval_s=...)`。`0` 或不大於 `EDGE_HEALTH_REPORT_INTERVAL_SEC` 時沿用 `EDGE_HEALTH_REPORT_INTERVAL_SEC`。見 `docs/ENV.md`「smart_health 回報」。

### 行為改變

- **matching result 的 log 預設只記第一筆：** 原本每收到一筆就記一行 INFO（matching 每秒更新時約每秒一行）。現在第一筆記 INFO，訊息後面附上「之後的更新記為 DEBUG」的說明，之後的更新記為 DEBUG；設 `EDGE_MATCHING_RESULT_LOG_ENABLED=1` 恢復每筆 INFO（不附說明）。訊息內容（camera、matches、version）與解析失敗、訂閱失敗的 WARNING 不變。
- **健康摘要的格式與間隔（smart-workflow 0.2.1）：** 各段改以 ` | ` 分隔，開頭是 `M/N ok` 的總覽，列出異常的節點與 `等待 N`；`rate_per_s` 寫成 `12.0/s`，`duration_ms` 寫成 `45ms/輪`，其他 `_ms` metric 寫成 `名稱=數值ms`。全部節點正常時每 `EDGE_HEALTH_SUMMARY_INTERVAL_SEC` 秒（預設 60）一行，有節點異常或 `waiting` 時照舊每 `EDGE_HEALTH_REPORT_INTERVAL_SEC` 秒（預設 5）一行。範例見 `docs/HEALTH.md`「Log」。以 `健康摘要：` 比對 log 的工具要改成新格式（開頭仍是 `健康摘要`）。
- `EDGE_HEALTH_REPORT_INTERVAL_SEC` 的其他用途（`capture_age_ms_max` 的統計區間、推流的 debug log 間隔、觀察模式 CRITICAL 的重複間隔）不變；`/status` 與 metrics 不變。

### 修正

- **TensorRT engine 搭配 TrackTrack 每輪出錯：** `YoloDetectionModel` 載入模型後註冊 `on_predict_postprocess_end` callback，清掉 Ultralytics 保留的 NMS 前原始輸出，TrackTrack 不再用寬鬆 NMS 找回被丟掉的框（Ultralytics 8.4.86 在這段有 CPU／GPU 不一致的錯誤）。yolo26 的 `.pt`（end2end）原本就不執行這段，輸出不變；`weights_path` 指向 `.engine` 時追蹤行為和 `.pt` 相同。

### 移除

- **`MONITOR_ENDPOINT`、`EDGE_MONITOR_SERVICE_NAME`、舊名 `MONITOR_SERVICE_NAME`：** 程式不再讀取。健康狀態已改由 smart_health 回報，舊的 monitoring client 已淘汰；`build_context()` 建立的 `MonitoringClient` 不帶 endpoint（`TaskContext` 仍需要 monitor），不送任何資料，也不會發出淘汰警告。這三個鍵仍設定時，啟動檢查會警告「程式不再讀取，可以刪除」，不影響執行（見 `docs/ENV.md`「已移除」）。請從 env 檔與 ConfigMap 刪除。
- `EdgeConfig.monitor_endpoint`、`EdgeConfig.monitor_service_name` 欄位，以及未設定時推算 `edge-{EDGE_CAMERA_ID}` 的邏輯。
- `env/*.example` 刪除 `MONITOR_ENDPOINT`、`EDGE_MONITOR_SERVICE_NAME`；`docs/ENV.md` 的「基本資訊與監控」改名為「基本資訊」。
- `docs/diagrams/` 的架構圖仍畫有 monitoring endpoint，這部分已不使用；架構圖之後重畫時一併更新。

### 文件

- 修正 `docs/ENV.md`、`docs/CONFIG.md`、`docs/STREAMING.md` 中和程式不一致的預設值（程式的預設值不變）：`EDGE_STREAMING_OUT_WIDTH`／`EDGE_STREAMING_OUT_HEIGHT`（未設定，不縮放）、`MONITOR_ENDPOINT`（未設定）、`EDGE_SCHEDULE_PATH`（`EDGE_RESOURCE_ROOT` 下的 `schedule.json`）、`EDGE_MODE_DEFAULT`（`working_stage_1`）、`EDGE_MODEL_PATH`、`EDGE_TRACKER_CONFIG`（`trackers/bytetrack.yaml`）、`EDGE_STREAMING_ENABLED`（`0`）。新增測試 `tests/unit/test_env_docs_defaults.py`，檢查 `docs/` 中「變數｜預設」表格的預設值和鍵清單一致。

### 測試

- 故障注入類別（`tests/fault_injection/`）放旗標檔的目錄改由 `FAULT_INJECTION_DIR` 指定（預設 `/tmp/edge-faults`），舊名 `D1_FAULT_DIR` 不再讀取；例外與 log 訊息改為 `injected fault`。用法與各旗標的預期結果見 `docs/TESTING.md`「故障注入（手動驗證健康回報）」。

## 未發布（環境變數的鍵清單與啟動時檢查）

### 新增

- `edge/env_rules/`：程式會讀的環境變數鍵清單（型別、分類、預設、可選值、舊名對應、已移除的鍵）與檢查函式 `check_env()`、布林解析 `parse_bool()`、外部程式補鍵用的 `register()`。只用標準函式庫，`import edge.env_rules` 不會載入 `edge.config`、numpy、smart_workflow。
- 啟動時的檢查：`main()` 在 `setup_logging()` 之後、`load_config()` 之前檢查環境變數，結果寫在 logger `edge.env`。有問題時一行 WARNING 摘要加每項一行，沒有問題時一行 INFO。**只警告，不改變啟動結果**；原本就會失敗的值照舊失敗。規則見 `docs/ENV.md`「啟動時的檢查」。
- `docs/ENV.md`：補上 `EDGE_FORKLIFT_*`、`EDGE_MODEL_DEVICE_FALLBACK`、`OPENBLAS_NUM_THREADS`、`OMP_NUM_THREADS`，新增「舊名」「已移除」「啟動時的檢查」三節。

### 布林值的行為改變（升級前請確認）

`config.py` 的 9 個布林鍵、`EDGE_HEALTH_ENABLED`、`EDGE_HEALTH_EXIT_ON_FAILURE`、`EDGE_HEALTH_SERVER_ENABLED` 改用同一套規則：`1`／`true`／`yes`／`on` 為開啟，`0`／`false`／`no`／`off` 為關閉（去空白、不分大小寫）；未設定、空白與無法辨識的值用預設值，無法辨識時啟動檢查會警告。

| 值 | 原本（`config.py` 的鍵） | 原本（`EDGE_HEALTH_SERVER_ENABLED`） | 現在 |
|---|---|---|---|
| `off`、`OFF` | 開啟 | 關閉 | 關閉 |
| 空白（`KEY=`） | 開啟 | 開啟 | 預設值 |
| 前後有空白（例如 ` 0`） | 開啟 | 關閉 | 依內容 |
| 無法辨識（例如 `ture`、`enable`） | 開啟 | 開啟 | 預設值，並警告 |

`EDGE_HEALTH_ENABLED`、`EDGE_HEALTH_EXIT_ON_FAILURE` 原本就是空白用預設、認得 `off`、去空白，只差無法辨識時原本是開啟；兩者預設都是開啟，所以結果不變。

**要注意的情況：** 預設關閉的鍵寫成空白或無法辨識的值時，原本是開啟、現在是關閉。例如 `EDGE_HEALTH_SERVER_ENABLED=`（空白）原本會啟動 probe server，現在不會，k8s 的 probe 會失敗。升級前請確認布林鍵都寫成明確的 `0` 或 `1`。

### 移除

- `MqttConfig.enabled`（env `EDGE_MQTT_ENABLED`）：沒有任何程式讀取。是否使用 MQTT 由 `EDGE_EVENTS_BACKEND`、`EDGE_APP_INBOUND_BACKEND` 決定。
- `edge/camera_registry.py`（env `SMART_WAREHOUSE_ROOT`）：沒有被任何模組 import。
- `env/*.example` 刪除程式不再讀取的 `EDGE_MQTT_ENABLED`、`EDGE_HEALTH_STALE_THRESHOLD_SEC`。
- `EDGE_MQTT_ENABLED`、`SMART_WAREHOUSE_ROOT`、`EDGE_HEALTH_STALE_THRESHOLD_SEC`、`EDGE_MODE_SERVER_ENABLED`、`EDGE_MODE_SERVER_PORT` 仍設定時，啟動檢查會警告「程式不再讀取，可以刪除」，不影響執行（見 `docs/ENV.md`「已移除」）。

## 未發布（健康回報，smart-workflow 0.2.0）

導入 [smart-health-record](https://pypi.org/project/smart-health-record/)：各節點回報健康狀態，判斷為無法恢復時結束程式，交給 systemd 或 k8s 重啟。舊的健康程式碼（`TaskHealthReporter`、健康摘要 log、`MonitoringClient` 呼叫）已移除，改用 smart_health 的燈號與 metric。

### 依賴

- smart-workflow 改為 `903e561b7304764b6af985435fea38f5bac48884`（tag `v0.2.0`），並由它帶入 `smart-health-record==0.1.1`（PyPI）。

### 新增

- 健康架構 `edge/runtime/health_topology.py`：`ingest-worker`、`ingest`、`infer`、`stream`、`stream-output`、`publish` 六個節點，見 `docs/HEALTH.md`。
- 新的 env：`EDGE_HEALTH_ENABLED`、`EDGE_HEALTH_EXIT_ON_FAILURE`、`EDGE_HEALTH_STATUS_HOST`、`EDGE_HEALTH_STATUS_PORT`、`EDGE_HEALTH_STALE_AFTER_SECONDS`、`EDGE_HEALTH_LOOP_TIMEOUT_SECONDS`、`EDGE_MQTT_KEEPALIVE`，見 `docs/ENV.md`。
- `INGESTION_ENGINE_CLASS`：替換 ingestion Engine，寫法同其他 `*_ENGINE_CLASS`，類別必須繼承 `BaseIngestionEngine`。未設定時照舊依 `EDGE_INGEST_MODE` 選擇。
- Engine 結果：`InferenceOutcome`、`StreamingStatus`、`PublishOutcome` 繼承 smart-workflow 的 `EngineResult`，多了 `result`、`reason`、`message`。既有欄位、位置參數與 `to_dict()` 都不變，`PublishOutcome(published=8, status=200)` 照常可用。
- `BaseIngestionEngine.status()`、`BaseStreamingEngine.status()`、`BaseStreamingEngine.sink_connected()`；`CaptureWorker` 新增可選參數 `on_read_begin`、`on_read_end`。
- `FrameMeta.capture_monotonic`（不送給 App、不參與比較，`to_dict()` 不變）；ingestion `fetch()` 的 dict 多一個 `capture_monotonic` 鍵。
- 模型暖機：`BaseInferenceEngine.warmup()`（預設不做事）、`ScheduledInferenceEngine.warmup()`、`DefaultInferenceEngine.warmup()`、`BaseInferenceModel.warmup()`（預設呼叫 `run()`）、`BaseYoloModel.warmup()`（用 `predict`，不經過 tracker）。
- 查詢介面：`BaseInferenceEngine.has_work_for(phase)`、`BaseStreamingEngine.wants_stream_for(phase)`、`EdgePipeline.find_node()`。
- 舊機制的計數器改成 metric：`ingest.reconnects`、`ingest.read_failures`、`publish.published`、`stream.ffmpeg_restarts`、`stream.write_failures`；Engine 新增 `BaseIngestionEngine.reconnect_count`、`read_failure_count`，`BaseStreamingEngine.ffmpeg_restarts`、`write_failures`。

### 移除

- `TaskHealthReporter`（`edge/runtime/task_health.py`）、`edge/runtime/stage_logging.py`、`edge/runtime/pipeline_summary.py`、`edge/runtime/health_contract.py`（`HealthSummaryRow`、`HealthSummaryMetrics`、`HealthSnapshotProvider`）、`edge/pipeline/tasks/ingestion/health.py`、`edge.schema.StageStats`。
- 各 NodeTask 的 `snapshot_health()`／`health_snapshot()`、`EdgePipeline.health_rows()`、`PipelineScheduler` 的 pipeline 摘要 log 與 `MonitoringClient.heartbeat` 呼叫、ingestion 的 `report_event` 呼叫。Engine 的 `health_snapshot()` 保留。
- `EdgeHealthState.mark_fatal()`、`fatal_reason`：移除前，ingestion fatal 後會停止更新 loop tick，讓 `/healthz` 失敗、由 k8s 重啟；現在 ingestion fatal 不再讓 `/healthz` 失敗。正常模式由 smart-workflow 以代碼 70 結束程式；**觀察模式與 `EDGE_HEALTH_ENABLED=0` 時只有 `/readyz` 變 503，k8s 不會自動重啟**，k8s 上不建議長期使用這兩種模式。systemd 不看 `/healthz`，ingestion fatal 後是否重啟只取決於程式是否結束，所以三種模式在 systemd 上的行為和移除前相同。見 `docs/HEALTH.md` 的「Ingestion fatal」。
- Engine 的 `capture_rate_meter`、`write_rate_meter`、`unique_write_rate_meter`（只供舊健康摘要使用）。`RateMeter`、`DurationMeter` 模組保留。
- env `EDGE_HEALTH_STALE_THRESHOLD_SEC`（只給舊的健康摘要使用）：設定了也不會生效；主迴圈節點的 stale 門檻改用 `EDGE_HEALTH_STALE_AFTER_SECONDS`。
- 舊健康摘要的欄位改用 smart_health 的 metric：各階段 fps 與 pipeline `bottleneck` 改看各節點的 `rate_per_s`、`duration_ms`；publish 的 `capture_age_s` 改為 `capture_age_ms`（另有 `capture_age_ms_max`）。`session_id`、各階段的 `frame_seq`、warn／err 累計次數已移除，改看錯誤視窗與燈號。
- `smart_warehouse_edge` 更新 submodule 時，`tests/unit/test_pipeline_summary.py` 與 `tests/unit/test_stage_latency_metrics.py` 中使用 `build_pipeline_summary`、`snapshot_health()`、`_infer_rate` 等的測試需要刪除或修改。

### 預設行為的改變（升級前請確認）

`smart_warehouse_edge` 更新 submodule 時也會套用以下改變：

| 改變 | 原因 | 如何退回 |
|---|---|---|
| 判斷為無法恢復時以代碼 70 結束程式 | 交給 systemd 或 k8s 重啟 | `EDGE_HEALTH_EXIT_ON_FAILURE=0`（觀察模式） |
| 推理錯誤含 `illegal memory access`、`unspecified launch failure`、`device-side assert triggered` 時拋出 `FatalTaskError(cuda_unrecoverable)` | CUDA context 損壞後無法自行恢復；改版前這些錯誤和其他推理錯誤一樣只中斷這一輪並退避，之後每一輪都會失敗 | 觀察模式下不結束，照舊中斷這一輪並退避重試 |
| 啟動時暖機，啟動時間變長；檔案來源時，暖機會改變第一次推理拿到的畫面（導入前因第一次推理較慢而略過的畫面不再略過） | 避免第一次推理被誤判為卡住 | `EDGE_HEALTH_ENABLED=0` 時不暖機，畫面和導入前相同 |
| `EDGE_MQTT_KEEPALIVE` 預設 15 秒，原本固定 60 秒 | 更快發現 messaging 斷線 | 設為 `60` |
| runner 的 log 完整顯示錯誤原因 | smart-workflow 從 `b5ef4c4` 升級時帶入 `3913438`，只改 4 行 log 的格式 | 無需退回 |

其他注意事項：

- **`ValueError`：** 啟用健康回報時，`EDGE_POLL_INTERVAL + EDGE_RETRY_BACKOFF` 必須小於 `EDGE_HEALTH_LOOP_TIMEOUT_SECONDS`（預設 30），否則啟動時拋 `ValueError`。範本的 5 + 5 沒有問題。
- **`MONITOR_ENDPOINT`：** 已淘汰。設定時啟動會記一次 WARNING 並發出 `DeprecationWarning`，行為不變。
- **systemd：** `EDGE_HEALTH_ENABLED=0` 時不會送 `READY=1`／`WATCHDOG=1`，`Type=notify` 的 unit 要加 `health-disabled.conf` drop-in，見 `docs/DEPLOY_ORIN.md`。
- **k8s：** 暖機讓啟動變慢，startupProbe 的總時限建議 300 秒（`failureThreshold: 150`、`periodSeconds: 2`）。
- 停用健康回報（`EDGE_HEALTH_ENABLED=0`）時，Edge 的業務行為和導入前相同；Engine 的狀態照常更新，但沒有人讀取。例外：舊的健康摘要 log 已移除，ingestion fatal 也不再讓 `/healthz` 失敗（見上方「移除」）。

### 修正

- ingestion 的健康結果只有新畫面才算成功；沒有新畫面時為 skipped。
- publish 依發布結果記錄健康狀態；發布失敗為 failed（不中斷這一輪，和以前一樣）。
