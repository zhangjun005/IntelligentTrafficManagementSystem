"""
车流业务常量

按时段默认流量字典（5 分钟窗口）

> 注意：所有阈值实际值通过 settings 读取；本模块做兜底重新导出。
  旧调用 `from app.constants.traffic import DEFAULT_FLOW_BY_PERIOD` 仍可用。
"""
from app.core.config import settings


# 时段默认流量（辆/5分钟）— 与 prediction.py / prediction_hybrid.py / simulator.py 保持一致
DEFAULT_FLOW_BY_PERIOD: dict = {
    "night": 15,
    "morning_peak": 120,
    "midday": 60,
    "evening_peak": 150,
    "evening": 50,
}

# 流量上下限（由 settings 控制，本模块兜底重新导出）
MAX_FLOW_PER_INTERVAL: int = settings.MAX_FLOW_PER_INTERVAL
MIN_FLOW_PER_INTERVAL: int = settings.MIN_FLOW_PER_INTERVAL
DEFAULT_FLOW_FALLBACK: int = settings.DEFAULT_FLOW_FALLBACK

# 5min 聚合窗口
AGGREGATION_WINDOW_MINUTES: int = settings.AGGREGATION_WINDOW_MINUTES

# 慢速阈值
DEFAULT_AVG_SPEED_FALLBACK: float = settings.DEFAULT_AVG_SPEED_FALLBACK
