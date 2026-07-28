"""
时间工具统一入口

设计原则：
1. 默认输出是 timezone-aware 的 datetime
2. 系统内只使用 UTC 和 Asia/Shanghai (+8) 两个时区
3. 写入 PostgreSQL (timestamptz) 前转为 UTC naive
4. 窗口对齐、用户展示用 Beijing

> 业务代码不应直接调用 datetime.now() 和自定义 beijing_now()，
  全部从本模块导入以避免时区漂移。
"""
from datetime import datetime, timezone, timedelta
from typing import Optional


UTC_TZ = timezone.utc
BEIJING_TZ = timezone(timedelta(hours=8))


def now_utc() -> datetime:
    """返回 timezone-aware 的当前 UTC 时间（tzinfo=UTC）。"""
    return datetime.now(UTC_TZ)


def beijing_now() -> datetime:
    """返回 timezone-aware 的当前北京时间 (tzinfo=+08:00)。

    原 3 处 beijing_now() 重复定义（prediction.py / prediction_hybrid.py /
    api_v1/endpoints/traffic.py）已统一收敛到本函数。
    """
    return datetime.now(BEIJING_TZ)


def utc_to_beijing(dt: datetime) -> datetime:
    """UTC -> Beijing。无时区视为 UTC。"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC_TZ)
    return dt.astimezone(BEIJING_TZ)


def beijing_to_utc(dt: datetime) -> datetime:
    """Beijing -> UTC。无时区视为 Beijing。"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BEIJING_TZ)
    return dt.astimezone(UTC_TZ)


def parse_iso(s: Optional[str]) -> Optional[datetime]:
    """安全解析 ISO 8601 字符串，返回 aware UTC；解析失败返回 None。"""
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC_TZ)
    return dt.astimezone(UTC_TZ)


def to_naive_utc(dt: datetime) -> datetime:
    """aware UTC/Beijing -> naive UTC（去 tzinfo 用于 SQL timestamptz 列写入）。

    若输入无 tzinfo，原样返回（假设调用方已知语义）。
    """
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(UTC_TZ).replace(tzinfo=None)


def to_aware_utc(dt: datetime) -> datetime:
    """naive datetime 视为 UTC 并加 tzinfo。"""
    if dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=UTC_TZ)


def align_to_window(
    dt: datetime,
    window_minutes: int = 5,
    tz: timezone = BEIJING_TZ,
) -> datetime:
    """将时间对齐到最近的整点窗口起始（默认北京时间 5 分钟）。

    例: 08:07:23 -> 08:05:00；08:00:00 -> 08:00:00（不变）。
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    else:
        dt = dt.astimezone(tz)
    minute = (dt.minute // window_minutes) * window_minutes
    return dt.replace(minute=minute, second=0, microsecond=0)
