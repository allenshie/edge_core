"""手動驗證健康回報用的故障注入類別。

只透過 `*_ENGINE_CLASS`／`INGESTION_ENGINE_CLASS` 替換類別使用，正式程式碼沒有任何測試開關。
旗標檔放在 `FAULT_INJECTION_DIR`（預設 `/tmp/edge-faults`），檔案存在時才製造故障。
執行時要把 `edge_core/tests` 加進 `PYTHONPATH`，類別路徑寫成 `fault_injection.<模組>:<類別>`。
用法與各旗標的預期結果見 `docs/TESTING.md`「故障注入（手動驗證健康回報）」。
"""
