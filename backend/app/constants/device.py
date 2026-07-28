"""
设备相关常量 (阶段 2.B - 2026-07-20)

> 按决策 2：所有阈值实际值从 settings 读取
  本模块兜底重新导出，旧 import 仍可用。
"""
from app.core.config import settings


# SC171 默认控制设备 - 业务代码应通过 settings 读取
SC171_CONTROL_DEVICE_ID: str = settings.SC171_CONTROL_DEVICE_ID
SC171_CONTROL_INTERSECTION_ID: str = settings.SC171_CONTROL_INTERSECTION_ID

# 设备通信模式集合 (2026-07-20 新增 - 阶段 2.B)
DEVICE_COMMUNICATION_MODES: tuple = settings.DEVICE_COMMUNICATION_MODES
DEVICE_DEFAULT_MODE: str = settings.DEVICE_DEFAULT_MODE
DEVICE_OFFLINE_TIMEOUT_SECONDS: int = settings.DEVICE_OFFLINE_TIMEOUT_SECONDS
