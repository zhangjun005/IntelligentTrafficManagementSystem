"""
模拟器服务
负责定时生成模拟车流数据并存入数据库

改进版本 v3.0：
1. 平滑过渡：高峰前后30分钟逐渐变化
2. 时间相关性：新值部分继承上一时刻的值
3. 速度-拥堵关联：拥堵越高，速度越低
4. 周末区分：周末流量更低、峰值不明显
5. 动态车辆类型：高峰期更多公交
6. 突发流量事件：5%概率产生±50%流量波动
7. 持续拥堵事件：10%概率持续3个周期的高流量状态
8. 速度异常事件：偶发的低速/超速情况
"""
import asyncio
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import logging
from app.utils.time import beijing_now
from app.constants.traffic import DEFAULT_FLOW_BY_PERIOD as SHARED_DEFAULT_FLOW_BY_PERIOD

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.models.simulator_config import SimulatorConfig
from app.models.vehicle import TrafficFlowData
from app.models.intersection import Road
from app.schemas.simulator import SimulatorConfigCreate
from app.db.session import async_session_factory

logger = logging.getLogger(__name__)

# 时段感知的基础流量配置（辆/5分钟）
# 从 constants 统一读取 (2026-07-20) — 与预测器 DEFAULT_FLOW_BY_PERIOD 完全一致
DEFAULT_FLOW_BY_5MIN = SHARED_DEFAULT_FLOW_BY_PERIOD



def _get_period_by_hour(hour: int) -> str:
    """
    根据小时获取时间段（与预测器保持一致）

    Args:
        hour: 当前小时 (0-23)

    Returns:
        时间段名称: night/morning_peak/midday/evening_peak/evening
    """
    if 22 <= hour or hour < 6:
        return 'night'
    elif 7 <= hour <= 9:
        return 'morning_peak'
    elif 17 <= hour <= 19:
        return 'evening_peak'
    elif 20 <= hour <= 21:
        return 'evening'
    else:
        return 'midday'


def _calculate_peak_multiplier_smooth(hour: int, minute: int, peak_hours: List[int], peak_multiplier: float) -> float:
    """
    计算带平滑过渡的流量倍数
    在高峰开始前30分钟逐渐上升，高峰结束后30分钟逐渐下降

    Args:
        hour: 当前小时 (0-23)
        minute: 当前分钟 (0-59)
        peak_hours: 高峰时段列表，如 [7, 8, 17, 18]
        peak_multiplier: 高峰时段的倍数

    Returns:
        平滑过渡后的流量倍数
    """
    if not peak_hours:
        return 1.0

    # 时间转换为小数表示（如 8:30 -> 8.5）
    time_value = hour + minute / 60.0
    sorted_peaks = sorted(peak_hours)
    ramp_duration = 0.5  # 30分钟过渡期

    for i, peak_hour in enumerate(sorted_peaks):
        # 获取下一个高峰小时（循环）
        next_peak = sorted_peaks[(i + 1) % len(sorted_peaks)]

        # 处理跨天情况（如 23:00 到 01:00）
        if next_peak <= peak_hour:
            next_peak += 24

        # 计算上升过渡期：[peak_hour - 0.5, peak_hour]
        ramp_up_start = peak_hour - ramp_duration
        ramp_up_end = peak_hour

        # 计算下降过渡期：[next_peak, next_peak + 0.5]
        ramp_down_start = next_peak
        ramp_down_end = next_peak + ramp_duration

        # 调整时间用于跨天比较
        compare_time = time_value if time_value >= peak_hour - 24 else time_value + 24

        # 上升过渡期
        if ramp_up_start <= compare_time < ramp_up_end:
            progress = (compare_time - ramp_up_start) / ramp_duration
            return 1.0 + (peak_multiplier - 1.0) * progress

        # 下降过渡期
        if ramp_down_start <= compare_time < ramp_down_end:
            progress = (compare_time - ramp_down_start) / ramp_duration
            return peak_multiplier - (peak_multiplier - 1.0) * progress

        # 高峰期内
        if peak_hour <= compare_time < ramp_down_start:
            return peak_multiplier

    return 1.0


def _get_vehicle_type_ratios(is_peak: bool, is_weekend: bool) -> Dict[str, float]:
    """
    根据时段获取车辆类型分布比例

    Args:
        is_peak: 是否高峰期
        is_weekend: 是否周末

    Returns:
        车辆类型比例字典
    """
    if is_weekend:
        # 周末：更多私家车出行
        return {
            "car": 0.75,
            "truck": 0.12,
            "bus": 0.08,
            "motorcycle": 0.05
        }
    elif is_peak:
        # 工作日高峰：更多通勤车辆（公交、出租）
        return {
            "car": 0.68,   # 通勤私家车
            "truck": 0.10,
            "bus": 0.17,   # 公交增加
            "motorcycle": 0.05
        }
    else:
        # 工作日非高峰
        return {
            "car": 0.70,
            "truck": 0.15,
            "bus": 0.10,
            "motorcycle": 0.05
        }


# ============== 新增：突发流量和异常事件模拟 ==============

class TrafficEventGenerator:
    """
    交通事件生成器
    模拟真实场景中的突发流量和异常情况
    """

    def __init__(self):
        # 每个路口的持续事件状态
        self._active_events: Dict[str, Dict] = {}

        # 事件类型
        self.EVENT_SUDDEN_SPIKE = "sudden_spike"      # 突发流量高峰
        self.EVENT_SUDDEN_DROP = "sudden_drop"        # 突发流量下降
        self.EVENT_SLOW_TRAFFIC = "slow_traffic"      # 持续缓行
        self.EVENT_FREE_FLOW = "free_flow"            # 畅通状态
        self.EVENT_SPEED_ANOMALY = "speed_anomaly"    # 速度异常

    def reset_intersection(self, intersection_id: str):
        """重置路口的事件状态"""
        if intersection_id in self._active_events:
            del self._active_events[intersection_id]

    def check_and_generate_event(
        self,
        intersection_id: str,
        current_time: datetime,
        base_flow: int,
        base_speed: int,
        is_peak: bool
    ) -> Tuple[int, float, int, Optional[Dict]]:
        """
        检查是否触发新的交通事件，并返回调整后的参数

        Args:
            intersection_id: 路口ID
            current_time: 当前时间
            base_flow: 基础流量
            base_speed: 基础速度
            is_peak: 是否高峰期

        Returns:
            (调整后流量, 调整后拥堵, 调整后速度, 事件信息)
        """
        event_info = None
        adjusted_flow = base_flow
        adjusted_congestion = 0.0
        adjusted_speed = base_speed

        # 检查当前活跃事件
        active_event = self._active_events.get(intersection_id)

        # 如果有活跃事件，处理持续事件
        if active_event:
            remaining_cycles = active_event.get("remaining_cycles", 0)
            event_type = active_event.get("type")

            if remaining_cycles > 0:
                # 事件持续中
                if event_type == self.EVENT_SUDDEN_SPIKE:
                    # 突发高峰：流量增加
                    spike_intensity = active_event.get("intensity", 1.0)
                    adjusted_flow = int(base_flow * (1 + 0.3 * spike_intensity))
                    adjusted_congestion = min(1.0, 0.3 * spike_intensity)
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": remaining_cycles - 1,
                        "message": f"突发高峰事件 (强度{spike_intensity:.1f}, 剩余{remaining_cycles - 1}周期)"
                    }

                elif event_type == self.EVENT_SLOW_TRAFFIC:
                    # 持续缓行：拥堵增加，速度降低
                    slow_intensity = active_event.get("intensity", 1.0)
                    adjusted_congestion = min(1.0, 0.5 * slow_intensity)
                    adjusted_speed = int(base_speed * (1 - 0.3 * slow_intensity))
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": remaining_cycles - 1,
                        "message": f"持续缓行事件 (强度{slow_intensity:.1f}, 剩余{remaining_cycles - 1}周期)"
                    }

                elif event_type == self.EVENT_FREE_FLOW:
                    # 畅通状态：拥堵降低
                    adjusted_congestion = 0.1
                    adjusted_speed = min(base_speed, int(base_speed * 1.1))
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": remaining_cycles - 1,
                        "message": f"畅通事件 (剩余{remaining_cycles - 1}周期)"
                    }

                # 更新剩余周期
                active_event["remaining_cycles"] = remaining_cycles - 1
                if active_event["remaining_cycles"] <= 0:
                    # 事件结束
                    del self._active_events[intersection_id]

            return adjusted_flow, adjusted_congestion, adjusted_speed, event_info

        # 没有活跃事件，尝试触发新事件（5%概率）
        if random.random() < 0.05:
            # 根据时段选择事件类型
            if is_peak:
                # 高峰期：更可能触发突发高峰或持续缓行
                event_roll = random.random()
                if event_roll < 0.4:
                    event_type = self.EVENT_SUDDEN_SPIKE
                    intensity = random.uniform(1.0, 2.0)
                    duration = random.randint(2, 5)  # 2-5个周期（10-25分钟）
                    adjusted_flow = int(base_flow * (1 + 0.3 * intensity))
                    adjusted_congestion = min(1.0, 0.3 * intensity)
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": duration,
                        "intensity": intensity,
                        "message": f"突发高峰事件 (强度{intensity:.1f}, 持续{duration}周期)"
                    }
                elif event_roll < 0.7:
                    event_type = self.EVENT_SLOW_TRAFFIC
                    intensity = random.uniform(0.8, 1.5)
                    duration = random.randint(3, 8)  # 3-8个周期
                    adjusted_congestion = min(1.0, 0.5 * intensity)
                    adjusted_speed = int(base_speed * (1 - 0.3 * intensity))
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": duration,
                        "intensity": intensity,
                        "message": f"持续缓行事件 (强度{intensity:.1f}, 持续{duration}周期)"
                    }
                else:
                    # 非高峰期更可能触发畅通
                    event_type = self.EVENT_FREE_FLOW
                    duration = random.randint(2, 4)
                    adjusted_congestion = 0.1
                    adjusted_speed = min(base_speed, int(base_speed * 1.1))
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": duration,
                        "message": f"畅通事件 (持续{duration}周期)"
                    }
            else:
                # 非高峰期：更可能触发突发下降或畅通
                event_roll = random.random()
                if event_roll < 0.3:
                    event_type = self.EVENT_SUDDEN_DROP
                    intensity = random.uniform(0.5, 0.8)
                    duration = random.randint(2, 4)
                    adjusted_flow = int(base_flow * intensity)
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": duration,
                        "intensity": intensity,
                        "message": f"突发下降事件 (强度{intensity:.1f}, 持续{duration}周期)"
                    }
                elif event_roll < 0.6:
                    event_type = self.EVENT_FREE_FLOW
                    duration = random.randint(2, 4)
                    adjusted_congestion = 0.1
                    adjusted_speed = min(base_speed, int(base_speed * 1.1))
                    event_info = {
                        "type": event_type,
                        "remaining_cycles": duration,
                        "message": f"畅通事件 (持续{duration}周期)"
                    }
                else:
                    # 速度异常事件
                    event_type = self.EVENT_SPEED_ANOMALY
                    is_high = random.random() < 0.5
                    if is_high:
                        adjusted_speed = min(base_speed * 1.3, base_speed + 20)
                        event_info = {
                            "type": event_type,
                            "remaining_cycles": 1,
                            "direction": "high",
                            "message": "超速事件"
                        }
                    else:
                        adjusted_speed = max(15, base_speed - 15)
                        event_info = {
                            "type": event_type,
                            "remaining_cycles": 1,
                            "direction": "low",
                            "message": "低速事件"
                        }

            # 保存事件状态
            self._active_events[intersection_id] = event_info.copy()

        return adjusted_flow, adjusted_congestion, adjusted_speed, event_info

    def get_active_event(self, intersection_id: str) -> Optional[Dict]:
        """获取路口当前活跃事件"""
        return self._active_events.get(intersection_id)


# 全局事件生成器实例
traffic_event_generator = TrafficEventGenerator()


class TrafficSimulatorService:
    """
    车流模拟器服务
    """

    def __init__(self):
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._is_running: bool = False
        self._interval_seconds: int = 300
        self._initialized: bool = False
        # 存储每个路口上一次生成的流量，用于时间相关性
        self._last_flows: Dict[str, int] = {}

    @property
    def is_running(self) -> bool:
        """检查模拟器是否正在运行"""
        # 如果调度器正在运行，同步内存状态
        if self.scheduler and self.scheduler.running and not self._is_running:
            self._is_running = True
        return self._is_running

    async def initialize_from_db(self, db: AsyncSession):
        """
        从数据库恢复状态（启动时调用）
        确保内存状态与数据库一致
        """
        if self._initialized:
            return
            
        try:
            from app import crud
            status = await crud.simulator_status.get_global_status(db)
            if status and status.is_running:
                # 数据库显示运行中，但调度器没运行 - 需要重启
                logger.warning("[Simulator] 数据库显示运行中，但内存状态不一致，将同步...")
                self._is_running = True
                self._interval_seconds = status.interval_seconds or 300
            self._initialized = True
        except Exception as e:
            logger.error(f"[Simulator] 初始化状态同步失败: {e}")
            self._initialized = True

    async def generate_historical_data(
        self,
        db: AsyncSession,
        config: SimulatorConfig,
        hours: int = 24,
        interval_minutes: int = 5
    ) -> Dict:
        """
        生成过去N小时的批量模拟数据（改进版）

        改进点：
        1. 平滑过渡：高峰前后30分钟逐渐变化
        2. 时间相关性：新值部分继承上一时刻的值
        3. 速度-拥堵关联：拥堵越高，速度越低
        4. 周末区分：周末流量更低、峰值不明显
        5. 动态车辆类型：高峰期更多公交

        Args:
            db: 数据库会话
            config: 模拟器配置
            hours: 回溯小时数（默认24小时）
            interval_minutes: 生成间隔（分钟，默认5分钟）

        Returns:
            生成结果的统计信息
        """
        from datetime import timedelta
        from app.models.vehicle import TrafficFlowData

        now = beijing_now()
        start_time = now - timedelta(hours=hours)

        total_records = 0
        peak_records = 0
        errors = 0

        # 用于时间相关性的上一步流量
        last_flow = None

        # 获取高峰时段配置
        peak_hours = config.peak_hours if isinstance(config.peak_hours, list) else []
        peak_multiplier = config.peak_multiplier or 3.0

        # 重置事件生成器状态（确保历史数据生成时状态干净）
        from app.services.simulator import traffic_event_generator
        traffic_event_generator.reset_intersection(config.intersection_id)

        current_time = start_time
        while current_time <= now:
            try:
                hour = current_time.hour
                minute = current_time.minute

                # 判断是否周末
                is_weekend = current_time.weekday() >= 5
                weekend_multiplier = 0.6 if is_weekend else 1.0

                # 判断是否处于高峰期
                is_peak = hour in peak_hours

                # 1. 计算带平滑过渡的流量倍数
                smooth_multiplier = _calculate_peak_multiplier_smooth(
                    hour, minute, peak_hours, peak_multiplier
                )

                # 2. 使用时段感知的基础流量（与预测器保持一致）
                period = _get_period_by_hour(hour)
                period_base_flow = DEFAULT_FLOW_BY_5MIN.get(period, 60)  # 辆/5分钟

                # 转换为辆/小时（用于与其他因子相乘）
                base_flow_per_hour = period_base_flow * (60 / interval_minutes)

                # 3. 计算目标流量（辆/小时 × 倍数 × 间隔比例）
                interval_hours = interval_minutes / 60.0
                target_flow = max(1, int(base_flow_per_hour * smooth_multiplier * weekend_multiplier * interval_hours))

                # 4. 时间相关性
                persistence = 0.6
                if last_flow is not None:
                    flow_noise = random.uniform(-0.1, 0.1)
                    total_vehicles = int(last_flow * persistence + target_flow * (1 - persistence))
                    total_vehicles = max(10, int(total_vehicles * (1 + flow_noise)))
                else:
                    total_vehicles = target_flow

                last_flow = total_vehicles

                if is_peak:
                    peak_records += 1

                # 4.1 突发流量事件处理（模拟真实场景中的异常波动）
                from app.services.simulator import traffic_event_generator
                base_speed = config.base_speed or 45
                total_vehicles, congestion_delta, adjusted_speed, event_info = traffic_event_generator.check_and_generate_event(
                    intersection_id=config.intersection_id,
                    current_time=current_time,
                    base_flow=total_vehicles,
                    base_speed=base_speed,
                    is_peak=is_peak
                )

                # 4.2 计算拥堵等级（考虑事件影响）
                congestion_base = 0.2 + (smooth_multiplier - 1.0) / (peak_multiplier - 1.0) * 0.4
                if is_weekend:
                    congestion_base *= 0.7
                congestion_variance = 0.3
                # 事件可能已经调整了拥堵
                if event_info and event_info.get("type") in [traffic_event_generator.EVENT_SUDDEN_SPIKE, traffic_event_generator.EVENT_SLOW_TRAFFIC]:
                    congestion_level = congestion_delta
                elif event_info and event_info.get("type") == traffic_event_generator.EVENT_FREE_FLOW:
                    congestion_level = congestion_delta
                else:
                    congestion_level = min(1.0, max(0.0,
                        congestion_base + random.uniform(-congestion_variance/2, congestion_variance/2)
                    ))

                # 4.3 计算平均速度（与拥堵关联，可能被事件覆盖）
                if event_info and event_info.get("type") == traffic_event_generator.EVENT_SPEED_ANOMALY:
                    # 速度异常事件已在上一步设置
                    pass
                elif event_info and event_info.get("type") in [traffic_event_generator.EVENT_SLOW_TRAFFIC, traffic_event_generator.EVENT_FREE_FLOW]:
                    # 缓行/畅通事件已在上一步设置
                    pass
                else:
                    # 正常计算速度
                    target_speed = base_speed * (1 - congestion_level * 0.6)
                    speed_variance = config.speed_variance or 10
                    avg_speed = random.randint(
                        max(10, int(target_speed - speed_variance)),
                        min(base_speed, int(target_speed + speed_variance))
                    )

                # 6. 生成每条道路的流量
                per_road = await self._generate_road_flows(db, config.intersection_id, is_peak)
                if not per_road:
                    per_road = {"default": total_vehicles}
                else:
                    road_total = sum(per_road.values())
                    if road_total > 0:
                        scale = total_vehicles / road_total
                        per_road = {k: int(v * scale) for k, v in per_road.items()}

                # 7. 动态车辆类型分布
                vehicle_ratios = _get_vehicle_type_ratios(is_peak, is_weekend)

                vehicle_types = {
                    "car": int(total_vehicles * vehicle_ratios["car"]),
                    "truck": int(total_vehicles * vehicle_ratios["truck"]),
                    "bus": int(total_vehicles * vehicle_ratios["bus"]),
                    "motorcycle": int(total_vehicles * vehicle_ratios["motorcycle"]),
                }
                vehicle_types["car"] = total_vehicles - sum(v for k, v in vehicle_types.items() if k != "car")

                # 检测数据
                detection_data = {
                    "total_count": total_vehicles,
                    "avg_speed": avg_speed,
                    "congestion_level": round(congestion_level, 2),
                    "vehicle_types": vehicle_types,
                    "data_source": "simulation",
                    "per_road": per_road,
                }

                detection_metadata = {
                    "generated_at": current_time.isoformat(),
                    "simulator_config_id": str(config.id),
                    "is_peak_hour": is_peak,
                    "is_weekend": is_weekend,
                    "smooth_multiplier": round(smooth_multiplier, 2),
                    "simulation_version": "3.0",  # 升级版本号
                    "is_historical": True,  # 标记为历史数据
                    "traffic_event": event_info,  # 记录交通事件
                }

                # 创建记录
                flow_data = TrafficFlowData(
                    timestamp=current_time,
                    intersection_id=config.intersection_id,
                    camera_id=config.camera_id,
                    detection_data=detection_data,
                    detection_metadata=detection_metadata,
                )

                db.add(flow_data)
                total_records += 1

            except Exception as e:
                errors += 1
                logger.error(f"生成历史数据失败: {e}")

            # 移动到下一个时间点
            current_time += timedelta(minutes=interval_minutes)

        # 批量插入后失效缓存
        try:
            from app.services.traffic_cache import traffic_cache
            await traffic_cache.invalidate_flow(intersection_id=config.intersection_id)
        except Exception as cache_err:
            logger.warning(f"[Simulator] 缓存失效失败: {cache_err}")

        return {
            "total_records": total_records,
            "peak_records": peak_records,
            "normal_records": total_records - peak_records,
            "errors": errors,
            "start_time": start_time.isoformat(),
            "end_time": now.isoformat(),
            "interval_minutes": interval_minutes,
            "cache_invalidated": config.intersection_id
        }

    async def generate_traffic_data(
        self, db: AsyncSession, config: SimulatorConfig
    ) -> Optional[TrafficFlowData]:
        """
        根据配置生成单条模拟车流数据（改进版）

        改进点：
        1. 平滑过渡：高峰前后30分钟逐渐变化
        2. 时间相关性：新值部分继承上一时刻的值
        3. 速度-拥堵关联：拥堵越高，速度越低
        4. 周末区分：周末流量更低、峰值不明显
        5. 动态车辆类型：高峰期更多公交

        Args:
            db: 数据库会话
            config: 模拟器配置

        Returns:
            生成的车流数据对象
        """
        try:
            now = beijing_now()
            hour = now.hour
            minute = now.minute

            # 获取高峰时段配置
            peak_hours = config.peak_hours if isinstance(config.peak_hours, list) else []
            peak_multiplier = config.peak_multiplier or 3.0

            # 判断是否为周末
            is_weekend = now.weekday() >= 5  # 0=周一, 5=周六, 6=周日

            # 计算周末倍数（周末流量约为工作日的60%）
            weekend_multiplier = 0.6 if is_weekend else 1.0

            # 判断是否处于高峰期
            is_peak = hour in peak_hours

            # 1. 计算带平滑过渡的流量倍数
            smooth_multiplier = _calculate_peak_multiplier_smooth(
                hour, minute, peak_hours, peak_multiplier
            )

            # 2. 使用时段感知的基础流量（与预测器保持一致）
            period = _get_period_by_hour(hour)
            period_base_flow = DEFAULT_FLOW_BY_5MIN.get(period, 60)  # 辆/5分钟

            # 转换为辆/小时（用于与其他因子相乘）
            interval_minutes = self._interval_seconds / 60
            base_flow_per_hour = period_base_flow * (60 / interval_minutes)

            # 3. 计算目标流量（辆/小时 × 倍数 × 间隔比例）
            interval_hours = interval_minutes / 60.0
            target_flow = max(1, int(base_flow_per_hour * smooth_multiplier * weekend_multiplier * interval_hours))

            # 4. 时间相关性：平滑过渡到目标值
            persistence = 0.6  # 持久系数：60%旧值 + 40%目标值
            intersection_id = config.intersection_id
            prev_flow = self._last_flows.get(intersection_id)

            if prev_flow is not None:
                # 使用时间相关性平滑过渡
                flow_noise = random.uniform(-0.1, 0.1)  # 只加少量噪声
                total_vehicles = int(prev_flow * persistence + target_flow * (1 - persistence))
                total_vehicles = max(10, int(total_vehicles * (1 + flow_noise)))
            else:
                # 首次生成，直接使用目标值
                total_vehicles = target_flow

            # 保存当前流量用于下一次计算
            self._last_flows[intersection_id] = total_vehicles

            # 5. 突发流量事件处理（模拟真实场景中的异常波动）
            from app.services.simulator import traffic_event_generator
            base_speed = config.base_speed or 45
            total_vehicles, congestion_delta, adjusted_speed, event_info = traffic_event_generator.check_and_generate_event(
                intersection_id=intersection_id,
                current_time=now,
                base_flow=total_vehicles,
                base_speed=base_speed,
                is_peak=is_peak
            )

            # 5.1 计算拥堵等级（考虑事件影响）
            congestion_base = 0.2 + (smooth_multiplier - 1.0) / (peak_multiplier - 1.0) * 0.4
            if is_weekend:
                congestion_base *= 0.7  # 周末拥堵更低
            congestion_variance = 0.3
            # 事件可能已经调整了拥堵
            if event_info and event_info.get("type") in [traffic_event_generator.EVENT_SUDDEN_SPIKE, traffic_event_generator.EVENT_SLOW_TRAFFIC]:
                congestion_level = congestion_delta
            elif event_info and event_info.get("type") == traffic_event_generator.EVENT_FREE_FLOW:
                congestion_level = congestion_delta
            else:
                congestion_level = min(1.0, max(0.0,
                    congestion_base + random.uniform(-congestion_variance/2, congestion_variance/2)
                ))

            # 5.2 计算平均速度（与拥堵关联，可能被事件覆盖）
            if event_info and event_info.get("type") == traffic_event_generator.EVENT_SPEED_ANOMALY:
                # 速度异常事件已在上一步设置
                avg_speed = adjusted_speed
            elif event_info and event_info.get("type") in [traffic_event_generator.EVENT_SLOW_TRAFFIC, traffic_event_generator.EVENT_FREE_FLOW]:
                # 缓行/畅通事件已在上一步设置
                avg_speed = adjusted_speed
            else:
                # 正常计算速度
                target_speed = base_speed * (1 - congestion_level * 0.6)
                speed_variance = config.speed_variance or 10
                avg_speed = random.randint(
                    max(10, int(target_speed - speed_variance)),
                    min(base_speed, int(target_speed + speed_variance))
                )

            # 7. 查询路口关联的所有道路，生成每条道路的流量
            per_road = await self._generate_road_flows(db, intersection_id, is_peak)

            # 如果没有关联道路，使用传统方式
            if not per_road:
                per_road = {"default": total_vehicles}
            else:
                # 确保总数与 total_vehicles 一致，按比例调整
                road_total = sum(per_road.values())
                if road_total > 0:
                    scale = total_vehicles / road_total
                    per_road = {k: int(v * scale) for k, v in per_road.items()}

            # 8. 动态车辆类型分布
            vehicle_ratios = _get_vehicle_type_ratios(is_peak, is_weekend)

            vehicle_types = {
                "car": int(total_vehicles * vehicle_ratios["car"]),
                "truck": int(total_vehicles * vehicle_ratios["truck"]),
                "bus": int(total_vehicles * vehicle_ratios["bus"]),
                "motorcycle": int(total_vehicles * vehicle_ratios["motorcycle"]),
            }

            # 确保总数一致
            vehicle_types["car"] = total_vehicles - sum(v for k, v in vehicle_types.items() if k != "car")

            # 构建检测数据
            detection_data = {
                "total_count": total_vehicles,
                "avg_speed": avg_speed,
                "congestion_level": round(congestion_level, 2),
                "vehicle_types": vehicle_types,
                "data_source": "simulation",
                "per_road": per_road,  # 每条道路的流量
            }

            # 构建元数据
            detection_metadata = {
                "generated_at": now.isoformat(),
                "simulator_config_id": str(config.id),
                "is_peak_hour": is_peak,
                "is_weekend": is_weekend,
                "smooth_multiplier": round(smooth_multiplier, 2),
                "simulation_version": "3.0",  # 升级版本号
                "traffic_event": event_info,  # 记录交通事件
            }

            # 创建车流数据记录
            flow_data = TrafficFlowData(
                timestamp=now,
                intersection_id=config.intersection_id,
                camera_id=config.camera_id,
                detection_data=detection_data,
                detection_metadata=detection_metadata,
            )

            db.add(flow_data)

            # 更新配置的上次运行时间
            await crud.traffic_simulator_config.update_last_run(
                db, config_id=config.id
            )

            # 失效缓存
            try:
                from app.services.traffic_cache import traffic_cache
                await traffic_cache.invalidate_flow(intersection_id=config.intersection_id)
            except Exception as cache_err:
                logger.warning(f"[Simulator] 缓存失效失败: {cache_err}")

            # 日志输出（包含事件信息）
            event_msg = f" [事件: {event_info['message']}]" if event_info else ""
            logger.info(
                f"[Simulator] Generated data for {config.intersection_id}: "
                f"{total_vehicles} vehicles, congestion={congestion_level:.2f}, "
                f"speed={avg_speed}km/h, is_peak={is_peak}, is_weekend={is_weekend}{event_msg}"
            )

            return flow_data

        except Exception as e:
            logger.error(f"[Simulator] Error generating data for {config.intersection_id}: {e}")
            return None

    async def _generate_road_flows(
        self, db: AsyncSession, intersection_id: str, is_peak: bool
    ) -> Dict[str, int]:
        """
        根据路口关联的道路生成每条道路的流量

        Args:
            db: 数据库会话
            intersection_id: 路口ID
            is_peak: 是否高峰期

        Returns:
            Dict[道路ID, 流量值]
        """
        try:
            from sqlalchemy.future import select
            from sqlalchemy import or_

            # 查询该路口关联的所有道路
            result = await db.execute(
                select(Road).where(
                    or_(
                        Road.start_intersection_id == intersection_id,
                        Road.end_intersection_id == intersection_id
                    )
                )
            )
            roads = result.scalars().all()

            if not roads:
                return {}

            per_road = {}
            # 为每条道路生成流量（高峰期流量更高）
            for road in roads:
                base_flow = random.randint(15, 35)
                if is_peak:
                    base_flow = int(base_flow * random.uniform(2.5, 3.5))
                per_road[road.id] = base_flow

            return per_road

        except Exception as e:
            logger.error(f"[Simulator] Error generating road flows: {e}")
            return {}

    async def _run_cycle_with_session(self):
        """
        执行一次模拟周期（使用独立的数据库会话）
        由调度器调用，确保每次执行都有新鲜的数据库会话
        """
        logger.info("[Simulator] === 模拟器周期开始 ===")
        logger.info(f"[Simulator] is_running状态: {self._is_running}, scheduler: {self.scheduler}")
        
        if not self._is_running:
            logger.warning("[Simulator] Simulator is not running, skipping cycle")
            return

        async with async_session_factory() as db:
            try:
                # 获取所有激活的配置
                logger.info("[Simulator] 正在获取激活配置...")
                active_configs = await crud.traffic_simulator_config.get_active_configs(db)
                logger.info(f"[Simulator] 找到 {len(active_configs)} 个激活配置")

                if not active_configs:
                    logger.warning("[Simulator] No active configs found, skipping cycle")
                    return

                generated_count = 0
                for config in active_configs:
                    logger.info(f"[Simulator] 为路口 {config.intersection_id} 生成数据...")
                    flow_data = await self.generate_traffic_data(db, config)
                    if flow_data:
                        generated_count += 1
                        logger.info(f"[Simulator] 路口 {config.intersection_id} 生成成功: {flow_data.detection_data.get('total_count')} 辆车")

                # 更新执行统计
                await crud.simulator_status.update_execution(
                    db, data_points=generated_count
                )

                # 统一提交事务
                await db.commit()
                logger.info(f"[Simulator] 周期完成，生成 {generated_count} 条数据记录")

            except Exception as e:
                logger.error(f"[Simulator] Error in simulation cycle: {e}")
                import traceback
                logger.error(f"[Simulator] 详细错误: {traceback.format_exc()}")
                await db.rollback()

    async def run_simulation_cycle(self, db: AsyncSession):
        """
        执行一次模拟周期（使用外部传入的数据库会话）
        用于手动触发的场景

        Args:
            db: 数据库会话（由调用方管理）
        """
        if not self.is_running:
            logger.warning("[Simulator] Simulator is not running, skipping cycle")
            return

        logger.info("[Simulator] Starting simulation cycle...")

        try:
            # 获取所有激活的配置
            active_configs = await crud.traffic_simulator_config.get_active_configs(db)

            if not active_configs:
                logger.info("[Simulator] No active configs found, skipping cycle")
                return

            generated_count = 0
            for config in active_configs:
                flow_data = await self.generate_traffic_data(db, config)
                if flow_data:
                    generated_count += 1

            # 更新执行统计
            await crud.simulator_status.update_execution(
                db, data_points=generated_count
            )

            # 统一提交事务
            await db.commit()

            logger.info(
                f"[Simulator] Cycle completed. Generated {generated_count} data points."
            )

        except Exception as e:
            logger.error(f"[Simulator] Error in simulation cycle: {e}")
            await db.rollback()

    async def start(self, db: AsyncSession, interval_seconds: int = 300):
        """
        启动模拟器

        Args:
            db: 数据库会话（仅用于初始化状态）
            interval_seconds: 执行间隔（秒）
        """
        try:
            if self.is_running:
                logger.info("[Simulator] Simulator is already running")
                return

            self._interval_seconds = interval_seconds
            self._is_running = True

            # 创建调度器
            self.scheduler = AsyncIOScheduler()

            # 添加定时任务 - 使用独立会话方法（北京时间）
            self.scheduler.add_job(
                self._run_cycle_with_session,
                trigger=IntervalTrigger(seconds=interval_seconds, timezone='Asia/Shanghai'),
                id="traffic_simulator_job",
                replace_existing=True,
            )

            # 启动调度器
            self.scheduler.start()

            # 更新全局状态（使用传入的会话）
            await crud.simulator_status.set_running(db, is_running=True)
            await db.commit()

            # 立即执行一次
            await self._run_cycle_with_session()

            logger.info(
                f"[Simulator] Started with interval {interval_seconds} seconds"
            )
        except Exception as e:
            logger.error(f"[Simulator] 启动失败: {e}")
            import traceback
            logger.error(f"[Simulator] 详细错误: {traceback.format_exc()}")
            # 回滚状态
            self._is_running = False
            self.scheduler = None
            raise

    async def stop(self, db: AsyncSession):
        """
        停止模拟器
        """
        try:
            logger.info(f"[Simulator] 停止请求: 当前 _is_running={self._is_running}, scheduler={self.scheduler}, scheduler.running={self.scheduler.running if self.scheduler else 'N/A'}")
            
            # 如果调度器没运行，但 _is_running 是 True，说明状态不一致
            if self.scheduler is None or not self.scheduler.running:
                if self._is_running:
                    logger.warning("[Simulator] 调度器未运行但 _is_running 为 True，状态不一致")
                    self._is_running = False
                
                # 更新数据库状态
                await crud.simulator_status.set_running(db, is_running=False)
                await db.commit()
                return

            self._is_running = False

            # 关闭调度器
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
                self.scheduler = None

            # 更新全局状态
            await crud.simulator_status.set_running(db, is_running=False)
            await db.commit()

            logger.info("[Simulator] Stopped")
        except Exception as e:
            logger.error(f"[Simulator] 停止失败: {e}")
            import traceback
            logger.error(f"[Simulator] 详细错误: {traceback.format_exc()}")
            raise

    async def restart(self, db: AsyncSession, interval_seconds: Optional[int] = None):
        """
        重启模拟器

        Args:
            db: 数据库会话
            interval_seconds: 新的执行间隔（可选）
        """
        await self.stop(db)

        if interval_seconds is None:
            interval_seconds = self._interval_seconds

        await self.start(db, interval_seconds=interval_seconds)
        logger.info(f"[Simulator] Restarted with interval {interval_seconds} seconds")

    async def trigger_immediate_run(self, db: AsyncSession):
        """
        立即触发一次模拟执行（不等待定时器）
        使用传入的数据库会话执行
        """
        if not self.is_running:
            logger.warning("[Simulator] Simulator is not running")
            return

        await self.run_simulation_cycle(db)


# 创建全局模拟器服务实例
simulator_service = TrafficSimulatorService()
