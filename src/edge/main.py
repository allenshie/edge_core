from __future__ import annotations

import logging
import os
import sys

from smart_workflow import (
    MonitoringClient,
    TaskContext,
    WorkflowRunner,
)

from edge.config import EdgeConfig, load_config
from edge.env_rules import check_env, checked_keys
from edge.pipeline import build_edge_workflow
from edge.runtime.health_bootstrap import start_health_reporting
from edge.runtime.health_runtime import start_health_server, stop_health_server
from edge.runtime.health_settings import HealthSettings
from edge.runtime.log_throttle import install_mqtt_log_throttle
from edge.runtime.messaging_runtime import (
    close_messaging_client,
    init_messaging_client,
    start_messaging_subscriber,
)
from edge.runtime.shutdown_summary import (
    append_shutdown_records,
    emit_shutdown_summary,
    get_shutdown_records,
    normalize_cleanup_records,
)


def setup_logging() -> None:
    level_name = os.environ.get("EDGE_LOG_LEVEL") or os.environ.get("LOG_LEVEL") or "INFO"
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )
    install_mqtt_log_throttle()


def log_env_check(environ=None) -> None:
    """依鍵清單檢查環境變數，只記錄 log，不改變啟動結果（規則見 docs/ENV.md「啟動時的檢查」）。"""
    env = os.environ if environ is None else environ
    logger = logging.getLogger("edge.env")
    try:
        issues = check_env(env)
    except Exception:  # noqa: BLE001 - 檢查本身出錯也不能擋啟動
        logger.exception("環境變數檢查失敗，略過")
        return
    if not issues:
        logger.info("環境變數檢查：%d 個鍵，沒有問題", len(checked_keys(env)))
        return
    logger.warning("環境變數檢查：%d 項警告（不影響啟動；各鍵說明見 docs/ENV.md）", len(issues))
    for issue in issues:
        logger.warning("%s", issue)


def build_context(config: EdgeConfig) -> TaskContext:
    logger = logging.getLogger("edge")
    # TaskContext 一定要有 monitor；健康狀態改由 smart_health 回報，不給 endpoint 時 client 不送任何資料，
    # 也不會發出淘汰警告。
    monitor = MonitoringClient(None)
    context = TaskContext(
        logger=logger,
        config=config,
        monitor=monitor,
    )
    default_mode = os.environ.get("EDGE_MODE_DEFAULT")
    context.set_resource(config.phase_messaging.resource_name, default_mode)
    return context


def run_daemon(config: EdgeConfig, health_settings: HealthSettings | None = None) -> None:
    settings = health_settings or HealthSettings.from_env()
    context = build_context(config)
    logger = context.logger

    init_messaging_client(context, logger)

    start_messaging_subscriber(context)

    # EDGE_HEALTH_ENABLED=1 時建立 HealthMonitor、StatusServer 與 HealthRuntime（context.health）。
    health_bootstrap = start_health_reporting(context, settings)

    workflow = build_edge_workflow()
    health_server, health_state = start_health_server(context, logger)

    try:
        runner = WorkflowRunner(
            context=context,
            workflow=workflow,
            loop_interval=config.poll_interval,
            retry_backoff=config.retry_backoff,
            health_state=health_state,
        )
        runner.run()
    finally:
        logger.info("shutting down")
        shutdown_records: list[dict[str, object]] = []
        pipeline = context.get_resource("edge_pipeline")
        if pipeline is not None:
            close_fn = getattr(pipeline, "close", None)
            if callable(close_fn):
                shutdown_records.extend(normalize_cleanup_records(close_fn(context), fallback_type="task"))

        shutdown_records.extend(append_shutdown_records(context, close_messaging_client(context)))
        shutdown_records.extend(append_shutdown_records(context, stop_health_server(health_server)))
        shutdown_records.extend(append_shutdown_records(context, health_bootstrap.stop()))

        context_records = get_shutdown_records(context)
        if context_records:
            shutdown_records.extend(
                record for record in context_records if record not in shutdown_records
            )
        emit_shutdown_summary(logger, shutdown_records)


def main() -> None:
    setup_logging()
    log_env_check()
    config = load_config()
    run_daemon(config)


if __name__ == "__main__":
    main()
