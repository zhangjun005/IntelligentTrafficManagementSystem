"""
阈值常量

> 按决策 2（2026-07-20）：所有阈值实际值从 settings 读取
  本模块兜底重新导出，保证旧 `from app.constants.thresholds import X` 不报错
"""
from app.core.config import settings


# 拥堵等级阈值
CONGESTION_THRESHOLD_HEAVY: float = settings.CONGESTION_THRESHOLD_HEAVY       # 0.50
CONGESTION_THRESHOLD_BLOCKED: float = settings.CONGESTION_THRESHOLD_BLOCKED   # 0.70
CONGESTION_THRESHOLD_LOW_SPEED_KMH: float = settings.CONGESTION_THRESHOLD_LOW_SPEED_KMH
