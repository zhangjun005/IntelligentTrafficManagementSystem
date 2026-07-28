"""
⚠️ [LEGACY 兼容壳] - 2026-07-20 阶段 3 子任务 B

模块已迁移到 app/services/_legacy/prediction_lightgbm.py。

本壳保留是为了:
1. 让 `from app.services.prediction import TrafficPredictor` 这种旧 import 不立即报错
2. 通过 DeprecationWarning 提醒调用方迁移到 v3 (prediction_hybrid)

阶段 4 完成后此壳将删除 — 不要在新代码中写 `from app.services.prediction import ...`。
"""
import warnings as _w

_w.warn(
    "app.services.prediction 已废弃，请改用 app.services.prediction_hybrid.HybridTrafficPredictor",
    DeprecationWarning,
    stacklevel=2,
)

from app.services._legacy.prediction_lightgbm import (  # noqa: E402,F401
    TrafficPredictor,
    AlertGenerator,
)

__all__ = ["TrafficPredictor", "AlertGenerator"]
