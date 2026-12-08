"""把事件送出對象的狀態記到外部節點（見 docs/HEALTH.md「外部節點」）。

- mqtt（連線型）：每輪讀一次 ``MessagingClient.is_connected(EDGE_EVENTS_ROUTE)``，結果改變時才呼叫
  ``set_connected()``；讀到 None（無法判斷）時不更新。
- http（請求型）：依 ``PublishOutcome.status`` 記錄成功或失敗，並設定 ``last_status``。

讀取與記錄都不會讓例外進入主迴圈。沒有 HealthMonitor（``EDGE_HEALTH_ENABLED=0``）時只讀取、不記錄。
"""
from __future__ import annotations

import logging
from typing import Any

from smart_workflow import TaskContext

from edge.messaging import EDGE_EVENTS_ROUTE, MESSAGING_CLIENT_RESOURCE
from edge.runtime.health_topology import ExternalDefinition

LOGGER = logging.getLogger(__name__)

PUBLISH_FAILED_MESSAGE = "事件送出失敗"


class EventsExternalReporter:
    def __init__(self, definition: ExternalDefinition | None) -> None:
        self._definition = definition
        self._recorder: Any = None
        self._last_connected: bool | None = None

    @property
    def mode(self) -> str | None:
        return self._definition.mode if self._definition is not None else None

    def poll_connection(self, context: TaskContext) -> bool | None:
        """連線型：讀一次連線狀態並在改變時記錄；回傳這一輪讀到的值（無法判斷或不是連線型時為 None）。"""
        if self.mode != "connection":
            return None
        try:
            client = context.get_resource(MESSAGING_CLIENT_RESOURCE)
            value = client.is_connected(EDGE_EVENTS_ROUTE) if client is not None else None
        except Exception:  # noqa: BLE001 - 讀取失敗視為無法判斷
            LOGGER.debug("events connection check failed", exc_info=True)
            return None
        if not isinstance(value, bool):
            return None
        if value != self._last_connected:
            recorder = self._resolve(context)
            if recorder is not None:
                self._call(recorder.set_connected, *((True,) if value else (False, "disconnected")))
                self._last_connected = value
        return value

    def record_outcome(self, context: TaskContext, outcome: Any) -> None:
        """請求型：status 不是 None 為成功，否則為失敗（engine 分不出逾時、4xx、5xx）。"""
        if self.mode != "request":
            return
        recorder = self._resolve(context)
        if recorder is None:
            return
        status = getattr(outcome, "status", None)
        if status is not None:
            self._call(recorder.record_success)
            self._call(recorder.set_metric, "last_status", status)
        else:
            self._call(recorder.record_failure, "publish_failed", PUBLISH_FAILED_MESSAGE)
            self._call(recorder.set_metric, "last_status", "failed")

    def blames_external(self, connected: bool | None) -> bool:
        """發布失敗時，是否算是對方的問題（publish 記為 skipped，由外部節點呈現）。"""
        if self.mode == "request":
            return True
        return self.mode == "connection" and connected is False

    def _resolve(self, context: TaskContext) -> Any:
        if self._recorder is not None or self._definition is None:
            return self._recorder
        monitor = getattr(getattr(context, "health", None), "monitor", None)
        if monitor is None:
            return None
        try:
            self._recorder = monitor.external(self._definition.external_id)
        except Exception:  # noqa: BLE001 - 沒有註冊這個外部節點時不記錄
            LOGGER.debug("events external not registered", exc_info=True)
            return None
        return self._recorder

    @staticmethod
    def _call(fn: Any, *args: Any) -> None:
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 - 記錄失敗不影響發布
            LOGGER.debug("events external record failed", exc_info=True)
