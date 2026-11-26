# 常見故障排查

這份文件收集 `edge_core` 的第一線排查清單。若已確認設定無誤但問題仍然存在，先從這裡開始看。

## 先做的檢查

1. 確認目前載入的是哪個 `.env` 檔。
2. 確認每個 edge instance 都有獨立的 `EDGE_CAMERA_ID`。
3. 確認 `EDGE_STREAMING_URL`、`EDGE_HTTP_LISTEN_PORT` 沒有跟其他 instance 衝突。
4. 確認 RTSP / MP4 / camera source 可以直接讀取。
5. 確認 MediaMTX、MQTT、integration API 等外部依賴都可連線。
6. 確認權重、config、schedule 路徑在目前工作目錄下可讀。

## 常見症狀

| 症狀 | 優先檢查 |
| --- | --- |
| `python main.py` 很快結束 | `.env` 是否存在、語法是否正確、必要變數是否缺失 |
| log 出現 `edge.env` 的 WARNING | 啟動時的環境變數檢查，只警告、不影響啟動。每行是 `鍵: 說明`：拼錯的鍵依「最相近的是」改名；已移除的鍵直接刪除；舊名改用新名稱；布林值改成 `0`／`1`（無法辨識的值會用預設值）。規則見 [ENV.md](ENV.md#啟動時的檢查) |
| 找不到影格 / EOF 循環 | `EDGE_INGEST_MODE`、`EDGE_FILE_PATH`、`EDGE_RTSP_URL`、camera 權限 |
| RTSP 一直重連 | source 是否穩定、網路是否可達；log 中 `IngestionWorker-N 結束（原因：錯誤）` 的原因（`open_failed` / `read_failed` / `stalled`，stall 會寫明視窗內收到幾張）；低 fps 來源是否低於 `EDGE_INGESTION_STALL_MIN_FRAMES / EDGE_INGESTION_STALL_SECONDS`；`/status` 的 `ingest-worker` 燈號與 `ingest` 的 `reconnects`、`read_failures` |
| RTSP 啟動時報「找不到 ffmpeg 執行檔」 | image 內是否安裝 ffmpeg / ffprobe；暫時可設定 `EDGE_RTSP_DECODER=opencv` |
| log 出現 `ffprobe 無法取得畫面尺寸` | 來源是否可連線；或直接設定 `EDGE_RTSP_WIDTH` / `EDGE_RTSP_HEIGHT` 省略探測 |
| `ffmpeg` decoder 的 CPU 比 `opencv` 高 | 解碼執行緒數由 `EDGE_RTSP_FFMPEG_THREADS` 決定（預設 `2`，`0` 為 ffmpeg 依核心數自動決定）；設成 `0` 或較大的值時，多核心機器上的同步成本較高，可調回 `2`，並確認 capture fps 不下降 |
| capture fps（`/status` 中 `ingest-worker` 的 `rate_per_s`）低於攝影機 fps | 高解析度或高 fps 的來源用 2 條解碼執行緒可能跟不上；調高 `EDGE_RTSP_FFMPEG_THREADS`（例如 `4`）後重啟，再確認 capture fps 等於攝影機 fps |
| log 出現「無法停止，列為卡住的 worker」或 `ingestion fatal` | 解碼函式庫卡住且 timeout 沒有生效；卡住的 worker 達到 `EDGE_INGESTION_MAX_STUCK_WORKERS` 後判斷為 `ingest_workers_stuck`：正常模式結束程式（代碼 70）由 systemd／k8s 重啟；**觀察模式與關閉模式不會結束，`/healthz` 維持 200、只有 `/readyz` 變 503，需要手動重啟**（見 [HEALTH.md](HEALTH.md#ingestion-fatal)）。可用 `py-spy dump --pid <pid>` 查看卡在哪個呼叫 |
| 串流沒有輸出 | `EDGE_STREAMING_ENABLED`、`EDGE_STREAMING_URL`、MediaMTX 是否啟動、`EDGE_STREAMING_STRATEGY` 是否為 `cpu` |
| `readyz` 變成 false 但 `healthz` 正常 | 核心 runtime 是否完成啟動、近期是否仍有工作進度、是否 stopping 或 runtime backoff |
| `Pod` 以 exit code 137 重啟 | 先看 `healthz` 是否已失效，再檢查容器 memory limit / OOM 訊號；`non-working` 本身不會讓 readiness 失敗 |
| 切回 `working` 後串流沒恢復 | 看最近一次 FFmpeg 寫入、write failed / stderr backpressure log 與 `/status` 的 `stream-output`；這不應影響 `readyz` |
| `/status` 某節點紅燈或灰燈 | 依 [HEALTH.md](HEALTH.md#從-status-與-log-判斷) 的對照表判斷是卡住、斷線還是 fatal；灰燈 `upstream_not_ready`／`lane_blocked` 先看上游或同 lane 的紅燈節點 |
| 程式以代碼 70 結束 | 健康回報判斷為無法恢復；看結束前的 `smart_workflow.health` CRITICAL log 的 `reason` 與節點 |
| MQTT / webhook 沒收到訊息 | `EDGE_APP_INBOUND_BACKEND`、`EDGE_PHASE_*`、`EDGE_EVENTS_*`、broker / HTTP endpoint |
| 多實例互相干擾 | 每份 env 是否都有不同的 camera id、service name、streaming URL、listen port |

## 健康檢查與 phase 切換

- `working` 與 `non-working` 都是合法狀態；只要核心 runtime 健康，`readyz` 都應維持 true。
- `streaming.enabled=false`、尚未成功寫出第一筆可視化幀、FFmpeg 背景回收或串流 backoff 都不是 readiness gate。
- 如果 `healthz` 正常但 `readyz` 為 false，請優先檢查核心 runtime 的 startup、progress、stopping 與 runtime backoff，而不是串流輸出。
- 如果 `healthz` 也失敗，優先檢查 scheduler / control loop 是否卡住或 runtime 是否正在停止。
- 看到 `streaming deactivated: ... cleanup=background` 或 `ffmpeg async stop scheduled` 時，先把它視為正常回收訊號，再判斷是否真的有故障。
- 若要確認 probe 合約與 `startupz` / `healthz` / `readyz` 的語意，請先看 [HEALTH.md](HEALTH.md)。

## 多實例問題

如果你是透過外部啟動腳本操作，先確認以下兩點：

- 你的啟動腳本是否把每個名稱正確對應到 `env/.env.<name>`。
- `edge_core/scripts/run_all.sh` 會掃描 `edge_core/env/.env.cam??` runtime 檔，`*.example` 只作模板。

當多個 instance 同時跑時，通常需要額外檢查：

- `EDGE_HTTP_LISTEN_PORT`
- `EDGE_STREAMING_URL`
- `EDGE_PHASE_CHANNEL`
- `EDGE_MATCHING_RESULT_CHANNEL`

## 排查順序

1. 先排除路徑錯誤與權限問題。
2. 再確認 source 是否穩定。
3. 接著檢查 messaging / streaming 外部依賴。
4. 最後再看多實例是否有資源衝突。

如果你正在驗證安裝或測試流程，請回到 [TESTING.md](TESTING.md)。
