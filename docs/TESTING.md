# 測試與品質保證指南

此文件說明 edge 模組在不同階段應執行的測試與品質檢查。專案不附帶影片/伺服器模擬資源，請依照 runtime env 設定提供 RTSP 或 MP4 來源進行驗證。

## 測試準備

1. 複製 `env/.env.cam01.example` 為新的 `env/.env.cam01`，或在你的整合專案內建立專案自己的 runtime `.env`。
2. 若要同時測多台相機，再額外複製 `env/.env.cam02.example` 為 `env/.env.cam02`。
3. 依測試場景選擇取流模式：
   - `EDGE_INGEST_MODE=file`：設定 `EDGE_FILE_PATH=/path/to/your/video.mp4`，必要時調整 `EDGE_FILE_FPS`、`EDGE_FILE_LOOP`。
   - `EDGE_INGEST_MODE=rtsp`：設定 `EDGE_RTSP_URL` 指向可用的 RTSP source，並確認測試環境可連線。
   - `EDGE_INGEST_MODE=camera`：設定 `EDGE_CAMERA_DEVICE=0`（或其他 device index），可選擇調整 `EDGE_CAMERA_FPS`、`EDGE_CAMERA_WIDTH`、`EDGE_CAMERA_HEIGHT`。
4. 以 `uv pip install -e ".[vision]"` 或專案實際安裝方式安裝執行依賴；若要跑測試/靜態分析，可額外建立 dev 依賴安裝 `pytest`、`ruff`、`mypy` 等工具。
5. 若測 messaging，請優先使用新變數：
   - `EDGE_APP_INBOUND_BACKEND`
   - `EDGE_PHASE_ENABLED` / `EDGE_PHASE_CHANNEL` / `EDGE_PHASE_RESOURCE_NAME`
   - `EDGE_MATCHING_RESULT_ENABLED` / `EDGE_MATCHING_RESULT_CHANNEL` / `EDGE_MATCHING_RESULT_RESOURCE_NAME`
   - `EDGE_EVENTS_BACKEND` / `EDGE_EVENTS_CHANNEL`

## 測試分層

### 單元測試
- Ingestion sources（`test_ingestion_sources.py`）：OpenCV 來源的開啟參數與 timeout、開啟失敗、讀取失敗與 EOF、影片 loop。需要真實影片的案例在找不到 `test_data/videos/` 時會略過。
- Ingestion supervisor（`test_ingestion_supervisor.py`）：以假來源驗證 source 只在 worker thread 關閉、沒有新畫面時更換 worker、舊世代畫面被丟棄、退避加倍、卡住的 worker 達上限時 fatal、影片播完不重連。
- Ingestion task（`test_ingestion_task.py`）：Task 不再重啟 engine、file 模式端到端讀取、找不到或無法開啟影片時的錯誤訊息。
- `InferenceTask` 與 `PublishResultTask`：使用 mock 模型與 mock integration client，確認輸入/輸出與 TaskContext 資源更新正確。

執行方式：

```bash
pytest tests -q
```

### Mock 整合測試
- 以假 `TaskContext`、假 `MonitoringClient`、假 `MessagingClient` 驗證 bootstrap / subscriber wiring 可在沒有 GPU、沒有權重、沒有 RTSP source 的情況下完成。
- 驗證 `EdgeConfig` 讀入 `env/.env.camXX.example` 後，`build_context()`、`init_messaging_client()` 與 `start_messaging_subscriber()` 的最小協作流程可正常運作。
- 透過 stub inference / publish 任務，檢查 payload 與 resource 更新是否進入預期 state。

範例指令：

```bash
pytest tests/integration
```

### E2E smoke test
- 在 `.env` 指向實際 RTSP 或 MP4 檔案後，直接執行 `python main.py` 或專案自己的 entrypoint，觀察 log 中的 ingestion/inference/publish 階段。
- 若暫時沒有 RTSP source，可使用 `EDGE_INGEST_MODE=camera` 以本機 webcam/USB camera 做 live source 驗證。
- 可選：搭配簡單的 mock integration server（例如以 `uvicorn scripts.mock_integration:app --reload` 啟動）驗證 HTTP 交握。
- 若 phase 與 matching 走 MQTT、events 走 HTTP，建議至少驗證一次：
  - `EDGE_APP_INBOUND_BACKEND=mqtt`
  - `EDGE_PHASE_ENABLED=1`
  - `EDGE_MATCHING_RESULT_ENABLED=1`
  - `EDGE_EVENTS_BACKEND=http`
  以確認 route-based messaging 配置正確。

### 故障注入（手動驗證健康回報）

`tests/fault_injection/` 提供替換用的 Engine 類別，旗標檔存在時製造故障，用來在實機或本機手動確認健康回報的燈號、無法恢復時以代碼 70 結束等行為（見 [HEALTH.md](HEALTH.md) 的「無法恢復時」）。旗標檔不存在時，行為和父類別相同。

**只用於測試：** 正式程式碼沒有任何測試開關，只有用 `*_ENGINE_CLASS` 換成這些類別時才會製造故障。`tests/fault_injection/test_fault_injection.py` 隨 `pytest tests` 一起執行，只檢查這些類別本身，不會製造實際的故障。

用法：

1. 把 `edge_core/tests` 加進 `PYTHONPATH`。這些類別會 import `edge`，所以 `edge_core/src` 也要能 import（和平常執行相同）。
2. 用環境變數換成要測的類別，只換要測的那一個即可：

   | 環境變數 | 值 | 父類別 |
   |---|---|---|
   | `INGESTION_ENGINE_CLASS` | `fault_injection.ingestion:FaultRtspIngestionEngine` | `RtspIngestionEngine`（RTSP 取流，讀 `EDGE_RTSP_*`） |
   | `INFERENCE_ENGINE_CLASS` | `fault_injection.inference:FaultInferenceEngine` | `ScheduledInferenceEngine`（排程推理） |
   | `STREAMING_ENGINE_CLASS` | `fault_injection.streaming:FaultStreamingEngine` | `ShmStreamingEngine` |

3. 設定 `FAULT_INJECTION_DIR`（預設 `/tmp/edge-faults`）並建立這個目錄。它不是 `EDGE_` 開頭，也不在鍵清單內，啟動時的檢查不會警告。
4. 用 `touch` 建立旗標開始故障，用 `rm` 刪掉旗標解除。會阻塞的故障在開始與解除時，logger `fault_injection` 各記一行 WARNING（`injected fault <旗標>：開始阻塞`、`injected fault <旗標>：旗標已刪除，解除阻塞`）；拋出的例外訊息含 `injected fault`。

```bash
export PYTHONPATH="/path/to/edge_core/tests:${PYTHONPATH}"
export INFERENCE_ENGINE_CLASS=fault_injection.inference:FaultInferenceEngine
export FAULT_INJECTION_DIR=/tmp/edge-faults
mkdir -p "$FAULT_INJECTION_DIR"
# 啟動 edge 之後
touch "$FAULT_INJECTION_DIR/infer_stuck"   # 開始故障
rm "$FAULT_INJECTION_DIR/infer_stuck"      # 解除故障
```

旗標（預期結果以預設的正常模式為準：`EDGE_HEALTH_ENABLED=1`、`EDGE_HEALTH_EXIT_ON_FAILURE=1`）：

| 旗標 | 類別 | 模擬什麼 | 預期的健康結果 |
|---|---|---|---|
| `startup_stuck` | `FaultInferenceEngine` | 啟動時暖機卡住，不會送出 `READY=1`。只在暖機時檢查，旗標要在啟動前建立；`EDGE_HEALTH_ENABLED=0` 時不暖機，不會生效。 | 啟動停在暖機，主迴圈不會開始；有啟用 probe server 時 `/startupz` 維持 503。啟動期間只判斷 fatal，程式不會自己結束，由 systemd 的 `TimeoutStartSec` 或 k8s 的 startupProbe 處理。刪除旗標後繼續啟動。 |
| `infer_stuck` | `FaultInferenceEngine` | 推理卡住，`process()` 不返回。 | `infer` 10 秒後顯示 `stuck`，其他主迴圈節點顯示 `lane_blocked`；超過 `EDGE_HEALTH_LOOP_TIMEOUT_SECONDS` 判斷為 `main_loop_stalled`，以代碼 70 結束。在那之前刪除旗標，就繼續執行。 |
| `infer_error` | `FaultInferenceEngine` | 一般的推理錯誤（`RuntimeError`，不是 CUDA 錯誤）。 | `infer` 記錄錯誤（`exception`），這一輪中斷，主迴圈退避後繼續。不判斷為無法恢復，不結束程式。刪除旗標後恢復。 |
| `infer_cuda` | `FaultInferenceEngine` | CUDA context 損壞（訊息含 `illegal memory access`）。 | `infer` 記錄 fatal（`cuda_unrecoverable`），以代碼 70 結束。 |
| `ingest_read_stuck` | `FaultRtspIngestionEngine` | 讀取卡在來源內，不理會 abort（例如解碼函式庫卡住、timeout 沒有生效）。 | supervisor 判斷沒有新畫面後換 worker，舊 worker 停不掉，列為卡住的 worker；新的 worker 也會卡住。累積到 `EDGE_INGESTION_MAX_STUCK_WORKERS` 個時 ingestion fatal，`ingest-worker` 記錄 fatal（`ingest_workers_stuck`），以代碼 70 結束。 |
| `supervisor_crash` | `FaultRtspIngestionEngine` | supervisor 執行緒內非預期的例外（建立來源時拋出）。 | supervisor 結束，`ingest-worker` 判斷為 `background_dead`，以代碼 70 結束。只在 supervisor 建立來源時檢查（第一次取流、換 worker、重新連線）：取流正常時才建立旗標，要等到下一次建立來源才會發生。 |
| `stream_write_stuck` | `FaultStreamingEngine` | 寫入推流輸出卡住。 | `stream-output` 10 秒後顯示 `stuck`；寫入超過 30 秒判斷為 `background_stuck`，以代碼 70 結束。主迴圈不受影響。在那之前刪除旗標，就繼續推流。 |
| `stream_thread_crash` | `FaultStreamingEngine` | 推流輸出執行緒因未處理的例外結束。 | `stream-output` 判斷為 `background_dead`，以代碼 70 結束。 |

注意：

- 推流的兩個旗標需要推流已啟用（`EDGE_STREAMING_ENABLED=1`），而且目前時段要推流；不推流的時段不會寫入，輸出執行緒也不會結束。
- 表中的秒數是判斷門檻，實際時間會再加上回報執行緒的判斷間隔。
- 觀察模式（`EDGE_HEALTH_EXIT_ON_FAILURE=0`）只寫 CRITICAL log，不結束程式；`infer_cuda` 的 fatal 會保留到程式重啟，刪除旗標也不會恢復。`EDGE_HEALTH_ENABLED=0` 時沒有 smart_health 回報。見 [HEALTH.md](HEALTH.md) 的「無法恢復時」。

## CI 範圍

CI 只保留可無 GPU / 無真實場域資源就能執行的檢查：

- `ruff`
- `pytest tests/`
- `pytest edge_core/tests/`
- `docker compose config`

CI 不包含：

- 完整推理流
- 真實權重檔
- 真實 RTSP / camera source
- GPU 推理或編碼
- Docker image push / GitOps 更新

## 品質檢查

- **程式碼格式 / Lint**：建議使用 `ruff` 或 `flake8`。示例：`ruff check edge/src edge/tests`。
- **型別檢查**：以 `mypy edge/src` 確保 type hints 正確。
- **依賴鎖定**：於發佈前執行 `uv pip compile`（或 pip-tools）生成鎖檔，並在 CI 驗證可安裝。
- **CI/CD**：建立 GitHub Actions (或其他 CI) workflow，於 PR 時執行 `ruff`, `mypy`, `pytest`，必要時再加 Docker build。

## 常見排查

- 需要 sample 影片或 RTSP server 時，請使用自行產生的測試資料或公開授權的媒體，不要假設 repo 內會附測資。
- 多相機測試請先參考 [TROUBLESHOOTING.md](TROUBLESHOOTING.md) 的多實例檢查清單，再依 [OPERATIONS.md](OPERATIONS.md) 啟動各自的 `.env.camXX`。

如需更多測試準備與常見問題，請先看 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)，再回到 `README.md`、`SCHEDULED_INFERENCE.md` 與 `ENV.md`。
