"""推理 Engine 的故障：startup_stuck、infer_stuck、infer_error、infer_cuda。"""
from __future__ import annotations

from typing import Any

from edge.pipeline.tasks.inference.engine import InferenceOutcome
from edge.pipeline.tasks.inference.scheduled_engine.engine import ScheduledInferenceEngine

from .flags import block_while, is_set


class FaultInferenceEngine(ScheduledInferenceEngine):
    def warmup(self) -> None:
        block_while("startup_stuck")  # 暖機卡住，不會送出 READY=1
        super().warmup()

    def process(self, frame: Any, *, phase: str | None = None, metadata: dict[str, Any] | None = None) -> InferenceOutcome:
        if is_set("infer_cuda"):  # CUDA context 損壞，訊息要含 illegal memory access 才會判成無法恢復
            raise RuntimeError("CUDA error: an illegal memory access was encountered (injected fault)")
        if is_set("infer_error"):  # 一般的推理錯誤，可以恢復
            raise RuntimeError("injected fault: recoverable inference error")
        block_while("infer_stuck")  # 推理卡住，主迴圈停在這一輪
        return super().process(frame, phase=phase, metadata=metadata)


__all__ = ["FaultInferenceEngine"]
