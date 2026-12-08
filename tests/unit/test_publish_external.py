"""發布節點與事件送出對象的外部節點（見 docs/HEALTH.md「外部節點」）。"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from smart_workflow import HealthRuntime, TaskContext

from edge.messaging import EDGE_EVENTS_ROUTE, MESSAGING_CLIENT_RESOURCE
from edge.pipeline.tasks.publish.engine import BasePublishEngine, PublishOutcome
from edge.pipeline.tasks.publish.task import PublishResultTask
from edge.runtime.health_settings import HealthSettings
from edge.runtime.health_topology import build_health_monitor
from edge.schema import FrameMeta

from edge_health_testkit import Monitor, streaming_config

OK = PublishOutcome(1, 200)
FAILED = PublishOutcome(1, None, result="failed", reason="publish_failed")


class FakeRecorder:
    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[tuple] = []
        self.fail = fail

    def __getattr__(self, name):
        def _record(*args):
            self.calls.append((name, *args))
            if self.fail:
                raise RuntimeError("recorder broken")

        return _record

    def named(self, *names: str) -> list[tuple]:
        return [call for call in self.calls if call[0] in names]

    def metrics(self) -> dict:
        return {call[1]: call[2] for call in self.calls if call[0] == "set_metric"}


class FakeMonitor:
    def __init__(self, externals: tuple[str, ...]) -> None:
        self.recorders: dict[str, FakeRecorder] = {}
        self.externals = {external_id: FakeRecorder() for external_id in externals}

    def recorder(self, node_id: str) -> FakeRecorder:
        return self.recorders.setdefault(node_id, FakeRecorder())

    def external(self, external_id: str) -> FakeRecorder:
        return self.externals[external_id]


class Client:
    """is_connected 依序回傳 values 的值（最後一個值重複使用）。"""

    def __init__(self, *values) -> None:
        self.values = list(values)
        self.routes: list[str] = []

    def is_connected(self, route_key: str):
        self.routes.append(route_key)
        value = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        if isinstance(value, Exception):
            raise value
        return value


class ScriptedEngine(BasePublishEngine):
    def __init__(self, context=None, outcome: PublishOutcome = OK) -> None:
        self.outcome = outcome
        self.calls = 0

    def publish(self, detections, *, models_run=None, models_reuse=None, frame_meta=None):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _config(backend: str, *, engine_class: str | None = None, publish: bool = True) -> SimpleNamespace:
    config = streaming_config()
    config.camera = SimpleNamespace(camera_id="cam07")
    config.poll_interval = 0.0
    config.publish = SimpleNamespace(enabled=publish)
    config.phase_messaging = SimpleNamespace(resource_name="edge_mode")
    config.edge_events = SimpleNamespace(backend=backend, channel="edge/events")
    config.publish_engine_class = engine_class
    config.integration = SimpleNamespace(api_base="http://localhost:9000", timeout_seconds=1)
    return config


class Clock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _context(config, monitor, *, clock=None) -> TaskContext:
    health = HealthRuntime(monitor, clock=clock or Clock())
    context = TaskContext(logger=logging.getLogger("test"), config=config, monitor=Monitor(), health=health)
    context.set_resource(MESSAGING_CLIENT_RESOURCE, Client(None))  # 預設 engine 使用共用的 client
    return context


def _task(context: TaskContext, outcome=OK) -> PublishResultTask:
    task = PublishResultTask(context)
    task._engine = ScriptedEngine(outcome=outcome)
    return task


def _stage(context: TaskContext, *, is_new: bool = True, seq: int = 1) -> None:
    context.set_resource("decoded_frame", np.zeros((4, 4, 3), dtype=np.uint8))
    context.set_resource(
        "frame_meta",
        FrameMeta(session_id="s", frame_seq=seq, capture_ts=datetime(2026, 1, 1, tzinfo=timezone.utc)),
    )
    context.set_resource("pipeline_frame_is_new", is_new)


def _mqtt(client: Client, outcome=OK):
    monitor = FakeMonitor(("mqtt",))
    context = _context(_config("mqtt"), monitor)
    context.set_resource(MESSAGING_CLIENT_RESOURCE, client)
    return _task(context, outcome), context, monitor


def _http(outcome=OK):
    monitor = FakeMonitor(("event-api",))
    context = _context(_config("http"), monitor)
    return _task(context, outcome), context, monitor


# ---------------------------------------------------------------- mqtt（連線型）


def test_mqtt_set_connected_only_on_change() -> None:
    client = Client(True, True, False, False, None, True, True)
    task, context, monitor = _mqtt(client)

    for seq in range(7):
        _stage(context, seq=seq)
        task.execute(context)

    assert monitor.externals["mqtt"].calls == [
        ("set_connected", True),
        ("set_connected", False, "disconnected"),
        ("set_connected", True),
    ]
    assert client.routes == [EDGE_EVENTS_ROUTE] * 7


def test_mqtt_none_does_not_update() -> None:
    task, context, monitor = _mqtt(Client(None))

    _stage(context)
    task.execute(context)

    assert monitor.externals["mqtt"].calls == []


def test_mqtt_updates_on_skipped_rounds() -> None:
    client = Client(True, False)
    task, context, monitor = _mqtt(client)

    _stage(context, is_new=True)
    task.execute(context)
    _stage(context, is_new=False)
    result = task.execute(context)

    assert (result.status, result.reason) == ("skipped", "stale_frame")
    assert monitor.externals["mqtt"].calls == [("set_connected", True), ("set_connected", False, "disconnected")]
    assert task._engine.calls == 1


@pytest.mark.parametrize("client", [Client(RuntimeError("boom")), None])
def test_mqtt_read_errors_do_not_propagate(client) -> None:
    monitor = FakeMonitor(("mqtt",))
    context = _context(_config("mqtt"), monitor)
    task = _task(context)
    context.set_resource(MESSAGING_CLIENT_RESOURCE, client)

    _stage(context)
    assert task.execute(context).status == "success"
    assert monitor.externals["mqtt"].calls == []


def test_mqtt_recorder_errors_do_not_propagate() -> None:
    task, context, monitor = _mqtt(Client(False))
    monitor.externals["mqtt"].fail = True

    _stage(context)
    assert task.execute(context).status == "success"


def test_mqtt_without_health_monitor_still_publishes() -> None:
    config = _config("mqtt")
    context = TaskContext(logger=logging.getLogger("test"), config=config, monitor=Monitor())
    context.set_resource(MESSAGING_CLIENT_RESOURCE, Client(False))
    task = _task(context, FAILED)
    assert context.health.monitor is None

    _stage(context)
    result = task.execute(context)

    assert (result.status, result.reason) == ("skipped", "publish_failed")


# ---------------------------------------------------------------- http（請求型）


def test_http_success_records_success_and_status() -> None:
    task, context, monitor = _http(PublishOutcome(1, 204))

    _stage(context)
    assert task.execute(context).status == "success"

    external = monitor.externals["event-api"]
    assert external.named("record_success", "record_failure") == [("record_success",)]
    assert external.metrics() == {"last_status": 204}


def test_http_failure_records_failure_and_status() -> None:
    task, context, monitor = _http(FAILED)

    _stage(context)
    task.execute(context)

    external = monitor.externals["event-api"]
    assert external.named("record_success", "record_failure") == [
        ("record_failure", "publish_failed", "事件送出失敗"),
    ]
    assert external.metrics() == {"last_status": "failed"}


def test_http_skipped_rounds_record_nothing() -> None:
    task, context, monitor = _http()

    _stage(context, is_new=False)
    task.execute(context)

    assert monitor.externals["event-api"].calls == []


def test_http_recorder_errors_do_not_propagate() -> None:
    task, context, monitor = _http(FAILED)
    monitor.externals["event-api"].fail = True

    _stage(context)
    assert task.execute(context).status == "skipped"


# ---------------------------------------------------------------- 發布節點怎麼記錄


@pytest.mark.parametrize(
    ("backend", "connected", "outcome", "expected"),
    [
        ("http", None, OK, ("success", None)),
        ("mqtt", True, OK, ("success", None)),
        ("http", None, FAILED, ("skipped", "publish_failed")),
        ("mqtt", False, FAILED, ("skipped", "publish_failed")),
        ("mqtt", True, FAILED, ("failed", "publish_failed")),
        ("mqtt", None, FAILED, ("failed", "publish_failed")),
    ],
)
def test_publish_node_result(backend, connected, outcome, expected) -> None:
    if backend == "mqtt":
        task, context, monitor = _mqtt(Client(connected), outcome)
    else:
        task, context, monitor = _http(outcome)

    _stage(context)
    result = task.execute(context)

    assert (result.status, result.reason) == expected
    node_calls = monitor.recorders["publish"].named("record_success", "record_skip", "record_error")
    assert node_calls == [{
        "success": ("record_success",),
        "skipped": ("record_skip",),
        "failed": ("record_error", "publish_failed", None),
    }[expected[0]]]


@pytest.mark.parametrize("backend", ["mqtt", "http"])
def test_engine_exception_leaves_external_unchanged(backend) -> None:
    if backend == "mqtt":
        task, context, monitor = _mqtt(Client(True), RuntimeError("engine broken"))
        expected_external = [("set_connected", True)]
    else:
        task, context, monitor = _http(RuntimeError("engine broken"))
        expected_external = []

    _stage(context)
    with pytest.raises(RuntimeError):
        task.execute(context)

    assert monitor.recorders["publish"].named("record_error") == [("record_error", "exception", "engine broken")]
    external_id = "mqtt" if backend == "mqtt" else "event-api"
    assert monitor.externals[external_id].calls == expected_external


def test_publish_disabled_is_unchanged() -> None:
    monitor = FakeMonitor(())
    context = _context(_config("mqtt", publish=False), monitor)
    context.set_resource(MESSAGING_CLIENT_RESOURCE, Client(True))
    task = PublishResultTask(context)

    _stage(context)
    result = task.execute(context)

    assert (result.status, result.reason) == ("skipped", "publish_disabled")


# ---------------------------------------------------------------- EDGE_EVENTS_BACKEND=none


def test_backend_none_skips_without_calling_engine(caplog) -> None:
    monitor = FakeMonitor(())
    context = _context(_config("none"), monitor)
    with caplog.at_level(logging.INFO):
        task = _task(context)
    assert any(
        r.levelno == logging.INFO and "EDGE_EVENTS_BACKEND=none" in r.getMessage() for r in caplog.records
    )
    caplog.clear()

    _stage(context)
    with caplog.at_level(logging.WARNING):
        result = task.execute(context)

    assert (result.status, result.reason) == ("skipped", "events_backend_none")
    assert result.payload["reason"] == "events_backend_none"
    assert context.get_resource("publish_skip_reason") == "events_backend_none"
    assert task._engine.calls == 0
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []
    assert monitor.recorders["publish"].named("record_success", "record_skip", "record_error") == [("record_skip",)]


def test_backend_none_with_custom_engine_calls_engine() -> None:
    monitor = FakeMonitor(())
    context = _context(_config("none", engine_class=f"{__name__}:ScriptedEngine"), monitor)
    task = PublishResultTask(context)
    assert isinstance(task._engine, ScriptedEngine)

    _stage(context)
    assert task.execute(context).status == "success"
    assert task._engine.calls == 1


# ---------------------------------------------------------------- 用 HealthMonitor 驗證畫面


def _real(backend: str, client: Client | None = None):
    clock = Clock(0.0)
    config = _config(backend)
    context = TaskContext(logger=logging.getLogger("test"), config=config, monitor=Monitor())
    monitor = build_health_monitor(context, HealthSettings(), clock=clock)
    context.health = HealthRuntime(monitor, clock=clock)
    context.set_resource(MESSAGING_CLIENT_RESOURCE, client or Client(None))
    monitor.start()
    monitor.stop()  # 由測試呼叫 evaluate_once()，不用評估執行緒
    monitor.mark_ready()
    task = _task(context)
    return task, context, monitor, clock


def _round(task, context, monitor, clock, seq: int) -> dict:
    clock.now += 1.0
    for node in ("ingest-worker", "ingest", "infer"):
        monitor.recorder(node).record_success()
    _stage(context, seq=seq)
    task.execute(context)
    monitor.evaluate_once()
    return monitor.status()


def _states(status: dict, external_id: str) -> tuple:
    ext = status["externals"][external_id]
    publish = status["nodes"]["publish"]
    return (ext["state"], ext["reason"]), (publish["state"], publish["reason"], publish["message"])


def test_status_mqtt_disconnect_and_recover() -> None:
    client = Client(True)
    task, context, monitor, clock = _real("mqtt", client)

    assert _states(_round(task, context, monitor, clock, 1), "mqtt") == (("ok", None), ("ok", None, None))

    client.values = [False]
    task._engine.outcome = FAILED
    seen = [_states(_round(task, context, monitor, clock, seq), "mqtt") for seq in range(2, 30)]
    assert set(seen) == {(("unavailable", "disconnected"), ("waiting", "external_unavailable", "外部 mqtt 無法使用"))}

    client.values = [True]
    task._engine.outcome = OK
    assert _states(_round(task, context, monitor, clock, 30), "mqtt") == (
        ("degraded", "disconnected"), ("ok", None, None)
    )
    clock.now += 31.0
    assert _states(_round(task, context, monitor, clock, 31), "mqtt") == (("ok", None), ("ok", None, None))


def test_status_http_failures_and_recover() -> None:
    task, context, monitor, clock = _real("http")
    assert _states(_round(task, context, monitor, clock, 1), "event-api") == (("ok", None), ("ok", None, None))

    task._engine.outcome = FAILED
    _round(task, context, monitor, clock, 2)
    _round(task, context, monitor, clock, 3)
    status = _round(task, context, monitor, clock, 4)
    assert _states(status, "event-api") == (
        ("unavailable", "publish_failed"), ("waiting", "external_unavailable", "外部 event-api 無法使用")
    )
    assert status["externals"]["event-api"]["metrics"]["last_status"] == "failed"

    task._engine.outcome = OK
    status = _round(task, context, monitor, clock, 5)
    assert _states(status, "event-api") == (("degraded", "publish_failed"), ("ok", None, None))
    assert status["externals"]["event-api"]["metrics"]["last_status"] == 200


def test_status_backend_none_shows_publish_disabled() -> None:
    task, context, monitor, clock = _real("none")

    status = _round(task, context, monitor, clock, 1)
    clock.now += 60.0
    status = _round(task, context, monitor, clock, 2)

    assert "externals" not in status
    assert (status["nodes"]["publish"]["state"], status["nodes"]["publish"]["reason"]) == ("disabled", "disabled")
