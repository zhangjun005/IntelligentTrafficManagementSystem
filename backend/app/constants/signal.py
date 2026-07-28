"""
信号控制相关常量 (阶段 2.B - 2026-07-20)

> IntEnum 真源仍在 app/schemas/signal_control.py (Pydantic Field 依赖)
  本模块仅做数值兜底重新导出，方便业务代码不依赖 schemas 也能取默认值
"""
from app.core.config import settings


# SignalDirection 数值常量（兜底，与 IntEnum 同步）
SIGNAL_DIRECTION_EAST: int = settings.SIGNAL_DIRECTION_EAST
SIGNAL_DIRECTION_WEST: int = settings.SIGNAL_DIRECTION_WEST
SIGNAL_DIRECTION_SOUTH: int = settings.SIGNAL_DIRECTION_SOUTH
SIGNAL_DIRECTION_NORTH: int = settings.SIGNAL_DIRECTION_NORTH

# AdjustSignal 数值常量
ADJUST_SIGNAL_KEEP: int = settings.ADJUST_SIGNAL_KEEP
