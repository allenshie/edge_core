from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import torch
from ultralytics.engine.model import Model as UltralyticsModel
from ultralytics.trackers import register_tracker
from ultralytics.trackers import track as ultralytics_track
from ultralytics.trackers.track_tracker import TRACKTRACK
from ultralytics.utils import callbacks as ultralytics_callbacks

from edge.pipeline.tasks.inference.models import detection as detection_module
from edge.pipeline.tasks.inference.models.detection import YoloDetectionModel


def _make_model(monkeypatch, config: dict) -> tuple[YoloDetectionModel, Mock, list[Mock]]:
    fake_model = Mock()
    trackers = [Mock(), Mock()]
    fake_model.predictor = SimpleNamespace(trackers=trackers)
    fake_model.track.return_value = []
    fake_model.predict.return_value = []
    monkeypatch.setattr(YoloDetectionModel, "_load_model", lambda self: fake_model)

    model = YoloDetectionModel(
        name="detect_and_track",
        weights_path="fake.pt",
        config_loader=lambda _name: config,
    )
    return model, fake_model, trackers


def test_track_reset_runs_before_track_after_interval(monkeypatch) -> None:
    model, fake_model, trackers = _make_model(
        monkeypatch,
        {"infer_mode": "track", "track_reset_interval_seconds": 10},
    )
    now = [100.0]
    events: list[str] = []
    monkeypatch.setattr(detection_module.time, "monotonic", lambda: now[0])
    for tracker in trackers:
        tracker.reset.side_effect = lambda: events.append("reset")
    fake_model.track.side_effect = lambda *args, **kwargs: (events.append("track") or [])

    model.run("frame", metadata=None)
    now[0] = 110.0
    model.run("frame", metadata=None)

    assert events == ["track", "reset", "reset", "track"]
    assert fake_model.track.call_count == 2
    for tracker in trackers:
        tracker.reset.assert_called_once_with()


def test_track_reset_does_not_run_before_interval(monkeypatch) -> None:
    model, fake_model, trackers = _make_model(
        monkeypatch,
        {"infer_mode": "track", "track_reset_interval_seconds": 10},
    )
    now = [100.0]
    monkeypatch.setattr(detection_module.time, "monotonic", lambda: now[0])

    model.run("frame", metadata=None)
    now[0] = 109.9
    model.run("frame", metadata=None)

    for tracker in trackers:
        tracker.reset.assert_not_called()
    assert fake_model.track.call_count == 2


def test_predict_mode_does_not_reset_or_track(monkeypatch) -> None:
    model, fake_model, trackers = _make_model(
        monkeypatch,
        {"infer_mode": "predict", "track_reset_interval_seconds": 1},
    )

    model.run("frame", metadata=None)

    fake_model.predict.assert_called_once()
    fake_model.track.assert_not_called()
    for tracker in trackers:
        tracker.reset.assert_not_called()


def test_zero_interval_disables_track_reset(monkeypatch) -> None:
    model, fake_model, trackers = _make_model(
        monkeypatch,
        {"infer_mode": "track", "track_reset_interval_seconds": 0},
    )
    monkeypatch.setattr(detection_module.time, "monotonic", lambda: 1000.0)

    for _ in range(3):
        model.run("frame", metadata=None)

    assert fake_model.track.call_count == 3
    for tracker in trackers:
        tracker.reset.assert_not_called()


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), "invalid"])
def test_invalid_track_reset_interval_is_rejected(monkeypatch, value) -> None:
    monkeypatch.setattr(YoloDetectionModel, "_load_model", lambda self: Mock())

    with pytest.raises(ValueError, match="track_reset_interval_seconds"):
        YoloDetectionModel(
            name="detect_and_track",
            config_loader=lambda _name: {"track_reset_interval_seconds": value},
        )


def test_loaded_model_registers_callback_that_clears_raw_preds(monkeypatch) -> None:
    _model, fake_model, _trackers = _make_model(monkeypatch, {"infer_mode": "track"})

    fake_model.add_callback.assert_called_once()
    event, callback = fake_model.add_callback.call_args.args
    assert event == "on_predict_postprocess_end"

    predictor = SimpleNamespace(_raw_preds=torch.zeros(1, 300, 6))
    callback(predictor)
    assert predictor._raw_preds is None

    # 沒有 _raw_preds 的 predictor（例如非 TrackTrack 的 tracker）也不出錯。
    callback(SimpleNamespace())


class _CallbackOnlyYolo:
    """只有 Ultralytics Model 的 callback 註冊行為，不載入權重。"""

    add_callback = UltralyticsModel.add_callback

    def __init__(self) -> None:
        self.callbacks = ultralytics_callbacks.get_default_callbacks()


def test_raw_preds_callback_runs_before_tracker_postprocess(monkeypatch) -> None:
    fake_model = _CallbackOnlyYolo()
    monkeypatch.setattr(YoloDetectionModel, "_load_model", lambda self: fake_model)
    YoloDetectionModel(
        name="detect_and_track",
        weights_path="fake.engine",
        config_loader=lambda _name: {"infer_mode": "track", "tracker": "tracktrack.yaml"},
    )

    # 第一次 track 時 Ultralytics 才註冊 tracker 的 callback（YOLO.track -> register_tracker）。
    register_tracker(fake_model, persist=True)

    callbacks = fake_model.callbacks["on_predict_postprocess_end"]
    edge_index = callbacks.index(detection_module._clear_raw_preds)
    tracker_indexes = [
        idx
        for idx, func in enumerate(callbacks)
        if getattr(func, "func", None) is ultralytics_track.on_predict_postprocess_end
    ]
    assert len(tracker_indexes) == 1
    assert edge_index < tracker_indexes[0]

    # 依註冊順序執行到 tracker 之前，TrackTrack 拿不到 NMS 前的原始輸出，不會做寬鬆 NMS。
    predictor = SimpleNamespace(_raw_preds=torch.zeros(1, 300, 6))
    for func in callbacks[: tracker_indexes[0]]:
        func(predictor)
    assert predictor._raw_preds is None
    assert TRACKTRACK.compute_frame_extras(predictor) is None
