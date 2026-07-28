"""
常量聚合入口

约定（按决策 2 - 2026-07-20）：
1. 所有可调业务阈值由 app.core.config.settings 控制（环境变量可覆盖）
2. 本模块仅作为"兜底 + 类型注解"层，导入后立即从 settings 重新导出
3. 旧 import 路径 `from app.constants import X` 仍然可用

使用规范:
    from app.core.config import settings       # 推荐：所有阈值动态读 settings
    from app.constants import MAX_FLOW_PER_INTERVAL  # 兜底用，仅用于类型注解
"""
from app.constants.traffic import *
from app.constants.thresholds import *
from app.constants.cache import *
from app.constants.device import *
from app.constants.signal import *
from app.constants.agent import *

__all__ = [
    # traffic
    "DEFAULT_FLOW_BY_PERIOD",
    "MAX_FLOW_PER_INTERVAL",
    "MIN_FLOW_PER_INTERVAL",
    "DEFAULT_FLOW_FALLBACK",
    "AGGREGATION_WINDOW_MINUTES",
    "DEFAULT_AVG_SPEED_FALLBACK",
    # thresholds
    "CONGESTION_THRESHOLD_HEAVY",
    "CONGESTION_THRESHOLD_BLOCKED",
    "CONGESTION_THRESHOLD_LOW_SPEED_KMH",
    # cache
    "CACHE_FLUSH_INTERVAL",
    "CACHE_IDLE_TIMEOUT",
    "CACHE_MAX_QUEUE_SIZE",
    "CACHE_BATCH_SIZE",
    "CACHE_CLEANUP_INTERVAL",
    # device (阶段 2.B)
    "SC171_CONTROL_DEVICE_ID",
    "SC171_CONTROL_INTERSECTION_ID",
    "DEVICE_COMMUNICATION_MODES",
    "DEVICE_DEFAULT_MODE",
    "DEVICE_OFFLINE_TIMEOUT_SECONDS",
    # signal (阶段 2.B)
    "SIGNAL_DIRECTION_EAST",
    "SIGNAL_DIRECTION_WEST",
    "SIGNAL_DIRECTION_SOUTH",
    "SIGNAL_DIRECTION_NORTH",
    "ADJUST_SIGNAL_KEEP",
    # agent (阶段 2.B)
    "DEFAULT_MAX_STEPS",
    "DEFAULT_TIMEOUT_SECONDS",
    "DEFAULT_RETRY_COUNT",
    "DEFAULT_TEMPERATURE",
    "DEFAULT_MAX_TOKENS",
]
