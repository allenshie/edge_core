"""健康架構定義：節點、lane、上游、依賴與啟用條件。"""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from smart_health_record import HealthMonitor
from smart_workflow import TaskContext

from edge.pipeline.pipeline import EdgePipeline
from edge.pipeline.tasks.inference.task import InferenceTask
from edge.pipeline.tasks.streaming.engines.default import DefaultStreamingEngine
from edge.pipeline.tasks.streaming.task import StreamingTask
from edge.runtime.health_settings import HealthSettings
from edge.runtime.health_topology import (
    build_health_monitor,
    derive_stale_after,
    events_external,
    node_definitions,
)

from edge_health_testkit import FakeFfmpeg, Monitor, streaming_config


def _config(
    *,
    poll: float = 5.0,
    publish: bool = True,
    camera: str = "cam07",
    backend: str = "mqtt",
    engine_class: str | None = None,
) -> SimpleNamespace:
    config = streaming_config()
    config.camera = SimpleNamespace(camera_id=camera)
    config.poll_interval = poll
    config.publish = SimpleNamespace(enabled=publish)
    config.phase_messaging = SimpleNamespace(resource_name="edge_mode")
    config.edge_events = SimpleNamespace(backend=backend, channel="edge/events")
    config.publish_engine_class = engine_class
    return config


def _context(config=None) -> TaskContext:
    return TaskContext(logger=logging.getLogger("test"), config=config or _config(), monitor=Monitor())


@pytest.mark.parametrize(
    ("poll", "override", "expected"),
    [(5.0, None, 15.0), (1.0, None, 11.0), (0.0, None, 11.0), (2.5, None, 11.0), (0.0, 12.0, 12.0), (5.0, 3.0, 3.0)],
)
def test_derive_stale_after(poll: float, override: float | None, expected: float) -> None:
    assert derive_stale_after(poll, override) == expected


def test_node_definitions_follow_spec_table() -> None:
    nodes = {node.node_id: node for node in node_definitions(_context(), HealthSettings())}

    assert list(nodes) == ["ingest-worker", "ingest", "infer", "stream", "stream-output", "publish"]
    table = {
        node_id: (n.lane, n.upstream, tuple(n.dependencies), n.externals, n.stale_after_s, n.stuck_after_s,
                  n.stale_reason)
        for node_id, n in nodes.items()
    }
    assert table == {
        "ingest-worker": ("ingest-bg", (), (), (), 5.0, 20.0, "no_new_frame"),
        "ingest": ("main", ("ingest-worker",), (), (), 15.0, 20.0, "stale_success"),
        "infer": ("main", ("ingest",), (), (), 15.0, 10.0, "stale_success"),
        "stream": ("main", ("infer",), (), (), 15.0, 5.0, "stale_success"),
        "stream-output": ("stream-bg", ("stream",), ("stream_sink",), (), 5.0, 10.0, "stale_success"),
        "publish": ("main", ("infer",), (), ("mqtt",), 15.0, 10.0, "stale_success"),
    }
    assert all(n.startup_grace_s == 30.0 and n.error_window_s == 30.0 for n in nodes.values())


def test_override_replaces_only_derived_thresholds() -> None:
    nodes = {n.node_id: n for n in node_definitions(_context(), HealthSettings(stale_after_override=9.0))}

    assert [nodes[i].stale_after_s for i in ("ingest", "infer", "stream", "publish")] == [9.0] * 4
    assert nodes["ingest-worker"].stale_after_s == 5.0
    assert nodes["stream-output"].stale_after_s == 5.0


def test_monitor_topology() -> None:
    monitor = build_health_monitor(_context(), HealthSettings())
    monitor.evaluate_once()

    topology = monitor.topology()
    assert (topology["service"], topology["instance"]) == ("edge", "cam07")
    lanes = {lane["id"]: (lane["sequential"], lane["nodes"]) for lane in topology["lanes"]}
    assert lanes == {
        "main": (True, ["ingest", "infer", "stream", "publish"]),
        "ingest-bg": (False, ["ingest-worker"]),
        "stream-bg": (False, ["stream-output"]),
    }
    assert topology["externals"] == [{"id": "mqtt", "label": "MQTT broker", "kind": "mqtt"}]
    status = monitor.status()
    assert status["ready_at"] is None  # wait_for_ready=True：就緒之前不評估節點


@pytest.mark.parametrize(
    ("backend", "expected"),
    [
        ("mqtt", ("mqtt", "MQTT broker", "mqtt", "connection")),
        ("http", ("event-api", "Event API", "http", "request")),
        ("none", None),
    ],
)
def test_events_external_follows_events_backend(backend: str, expected) -> None:
    config = _config(backend=backend)
    external = events_external(config)

    if expected is None:
        assert external is None
    else:
        assert (external.external_id, external.label, external.kind, external.mode) == expected
    nodes = {n.node_id: n for n in node_definitions(_context(config), HealthSettings())}
    assert nodes["publish"].externals == (() if expected is None else (expected[0],))
    assert nodes["publish"].dependencies == {}


@pytest.mark.parametrize("backend", ["mqtt", "http"])
def test_no_external_when_publish_disabled(backend: str) -> None:
    config = _config(backend=backend, publish=False)

    assert events_external(config) is None
    monitor = build_health_monitor(_context(config), HealthSettings())
    monitor.evaluate_once()
    assert "externals" not in monitor.topology()
    assert {n.node_id: n for n in node_definitions(_context(config), HealthSettings())}["publish"].externals == ()


@pytest.mark.parametrize("backend", ["mqtt", "http"])
def test_monitor_registers_events_external_with_library_defaults(backend: str, monkeypatch) -> None:
    calls: list[tuple] = []
    original = HealthMonitor.add_external

    def spy(self, external_id, label, **kwargs):
        calls.append((external_id, label, kwargs))
        return original(self, external_id, label, **kwargs)

    monkeypatch.setattr(HealthMonitor, "add_external", spy)
    monitor = build_health_monitor(_context(_config(backend=backend)), HealthSettings())
    monitor.evaluate_once()

    if backend == "mqtt":
        assert calls == [("mqtt", "MQTT broker", {"kind": "mqtt", "mode": "connection"})]
    else:
        assert calls == [("event-api", "Event API", {"kind": "http", "mode": "request"})]
    publish = next(n for n in monitor.topology()["nodes"] if n["id"] == "publish")
    assert publish["externals"] == [calls[0][0]]


@pytest.mark.parametrize(
    ("backend", "engine_class", "enabled"),
    [
        ("none", None, False),  # 預設 engine 沒有地方送：顯示為停用
        ("none", "pkg.module:Engine", True),  # 自訂 engine 可能不依賴 route
        ("mqtt", None, True),
        ("http", None, True),
    ],
)
def test_publish_disabled_when_default_engine_has_no_events_route(backend, engine_class, enabled) -> None:
    config = _config(backend=backend, engine_class=engine_class)

    assert {n.node_id: n for n in node_definitions(_context(config), HealthSettings())}["publish"].enabled is enabled


def _callables(context: TaskContext) -> dict:
    nodes = {n.node_id: n for n in node_definitions(context, HealthSettings())}
    return {
        "infer": nodes["infer"].enabled,
        "stream": nodes["stream"].enabled,
        "stream-output": nodes["stream-output"].enabled,
        "stream_sink": nodes["stream-output"].dependencies["stream_sink"],
    }


def test_callables_before_engines_exist() -> None:
    calls = _callables(_context())

    assert calls["infer"]() is True
    assert calls["stream"]() is True
    assert calls["stream-output"]() is True
    assert calls["stream_sink"]() is None


def _publish_enabled(publish: bool):
    nodes = {n.node_id: n for n in node_definitions(_context(_config(publish=publish)), HealthSettings())}
    return nodes["publish"].enabled


def test_publish_enabled_follows_config() -> None:
    # EDGE_PUBLISH_ENABLED 啟動後不會改變，直接用 bool。
    assert _publish_enabled(False) is False
    assert _publish_enabled(True) is True


class _ScheduledEngine:
    def __init__(self, phases: set[str]) -> None:
        self.phases = phases

    def has_work_for(self, phase: str) -> bool:
        return phase in self.phases


def _pipeline_context(*, streaming: bool = True) -> tuple[TaskContext, InferenceTask, StreamingTask]:
    context = _context()
    inference = InferenceTask(None)
    inference._engine = _ScheduledEngine({"working"})
    streaming_task = StreamingTask(None)
    streaming_task._enabled = streaming
    if streaming:
        engine = DefaultStreamingEngine(context, start_output_loop=False)
        engine._ffmpeg = FakeFfmpeg()
        engine._streaming_enabled_by_phase = {"working": True, "quiet": False}
        streaming_task._engine = engine
    context.set_resource("edge_pipeline", EdgePipeline([inference, streaming_task]))
    return context, inference, streaming_task


def test_infer_enabled_follows_schedule_of_current_phase() -> None:
    context, _, _ = _pipeline_context()
    calls = _callables(context)

    context.set_resource("edge_mode", "working")
    assert calls["infer"]() is True
    context.set_resource("edge_mode", "idle")
    assert calls["infer"]() is False


def test_stream_enabled_needs_streaming_and_phase() -> None:
    context, _, streaming_task = _pipeline_context()
    calls = _callables(context)

    context.set_resource("edge_mode", "working")
    assert calls["stream"]() is True and calls["stream-output"]() is True
    context.set_resource("edge_mode", "quiet")
    assert calls["stream"]() is False and calls["stream-output"]() is False

    disabled_context, _, _ = _pipeline_context(streaming=False)
    disabled = _callables(disabled_context)
    assert disabled["stream"]() is False and disabled["stream-output"]() is False
    assert disabled["stream_sink"]() is None


def test_stream_sink_uses_engine() -> None:
    context, _, streaming_task = _pipeline_context()
    calls = _callables(context)
    streaming_task._engine.sink_connected = lambda: False

    assert calls["stream_sink"]() is False


def test_callable_errors_do_not_propagate() -> None:
    context, inference, _ = _pipeline_context()
    calls = _callables(context)

    def boom(phase):
        raise RuntimeError("boom")

    inference._engine.has_work_for = boom
    assert calls["infer"]() is True
