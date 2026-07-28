"""
Legacy 服务存档 (2026-07-20 阶段 3 启动)

保留历史服务实现以备回退，禁止在新代码中引用。

子任务 B (阶段 3): prediction_lightgbm.py - LightGBM v2
"""
from app.services._legacy.prediction_lightgbm import (  # noqa: F401
    TrafficPredictor,
    AlertGenerator as LegacyAlertGenerator,
)

__all__ = ["TrafficPredictor", "LegacyAlertGenerator"]
