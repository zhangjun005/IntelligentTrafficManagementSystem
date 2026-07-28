"""
信号决策服务

根据预测数据、事故信息、紧急车辆信息，生成信号控制指令。

增强功能：
- 道路级拥堵逆推：根据道路两端路口数据计算拥堵
- 双向分析：分别计算 A→B 和 B→A 两个方向的拥堵
"""
import logging
import re
from dataclasses import dataclass
from typing import List, Optional, Dict

from app.services.flow_buffer import flow_buffer_service
from app.schemas.signal_control import AdjustSignal, SignalDirection

logger = logging.getLogger(__name__)


# 道路 ID 字符串 -> 方向枚举的映射表（开发板内部约定）
# 后端把上层传过来的字符串 (如 "east_west"/"south") 统一归一化为 0-3 整数
ROAD_ID_TO_DIRECTION = {
    "east": 0, "东": 0, "east_west": 0, "ew": 0, "0": 0,
    "west": 1, "西": 1, "west_east": 1, "we": 1, "1": 1,
    "south": 2, "南": 2, "south_north": 2, "sn": 2, "2": 2,
    "north": 3, "北": 3, "north_south": 3, "ns": 3, "3": 3,
}
# 边界兼容：源数据里可能出现 "realtime"/"all" 这类语义占位符，统一映射为 0 (东)
ROAD_ID_TO_DIRECTION.setdefault("realtime", 0)
ROAD_ID_TO_DIRECTION.setdefault("all", 0)

# 方向整数 -> 友好名称（仅日志/前端显示用）
DIRECTION_LABELS = {0: "东", 1: "西", 2: "南", 3: "北"}


def normalize_road_id(road_id) -> int:
    """将各种来源的道路 ID 归一化为 0-3 整数
    接受：int (0-3), str ("east_west"/"south"/"0"/"R001"/"R1776491340742" 等)
    兜底：DB 主键等无法查表时，取字符串里数字部分 % 4 得到方向
    无法归一化时返回 None（调用方应跳过该道路的命令）
    """
    if isinstance(road_id, int):
        if road_id not in (0, 1, 2, 3):
            logger.warning(f"road_id 整数超范围 {road_id}，期望 0-3，跳过")
            return None
        return road_id
    key = str(road_id).strip().lower()
    if key in ROAD_ID_TO_DIRECTION:
        return ROAD_ID_TO_DIRECTION[key]
    # 尝试直接转 int
    try:
        v = int(key)
        if v in (0, 1, 2, 3):
            return v
    except (TypeError, ValueError):
        pass
    # 兜底：字符串里数字部分 % 4 (兼容 "R001" -> 1, "R1776491340742" -> 2)
    digits = re.findall(r"\d+", key)
    if digits:
        full = int("".join(digits))
        direction = full % 4
        logger.debug(f"road_id={road_id!r} 未命中查表，使用数字部分 % 4 -> {direction}")
        return direction
    logger.warning(
        f"无法将 road_id={road_id!r} 归一化为 0-3（期望 0-3 或 east/west/south/north 等），"
        f"且字符串中无数字可取模，跳过信号调整"
    )
    return None


def normalize_adjust_signal(adjust_signal) -> int:
    """归一化 adjust_signal 到 0-7 范围
    接受：int (0-7), str ("0"-"7")
    超出范围 raise ValueError
    """
    if isinstance(adjust_signal, AdjustSignal):
        return int(adjust_signal)
    if isinstance(adjust_signal, int):
        if 0 <= adjust_signal <= 7:
            return adjust_signal
        raise ValueError(f"adjust_signal 必须是 0-7, 收到 {adjust_signal}")
    try:
        v = int(adjust_signal)
        if 0 <= v <= 7:
            return v
    except (TypeError, ValueError):
        pass
    raise ValueError(f"无法识别 adjust_signal={adjust_signal!r}; 期望 0-7")


@dataclass
class SignalCommand:
    """
    信号指令 (业务层接口)

    字段语义：
    - road_id: 方向枚举值 0-3（开发板内部映射：0=东 1=西 2=南 3=北）
    - adjust_signal: 信号动作枚举 0-7（详见 AdjustSignal 枚举）
    """
    intersection_id: str  # 路口ID
    road_id: int  # 方向: 0=东 1=西 2=南 3=北
    adjust_signal: int  # 信号动作: 0=保持 1=延长绿灯 2=强制红灯 3=强制绿灯 4=强制黄灯 5=黄闪 6=全红 7=关灯
    reason: str  # 调整原因
    source: str  # 来源
    priority: int  # 优先级: 1-10
    valid_seconds: int  # 信号有效期
    extra: Optional[dict] = None


class SignalDecisionService:
    """
    信号决策服务 (增强版)
    
    支持：
    - 紧急车辆处理 (优先级 10)
    - 事故响应 (优先级 6-9)
    - 预测优化 (优先级 5)
    - 道路拥堵逆推 (优先级 7) - 新增
    - 实时数据支持：优先读取 FlowBuffer 实时数据
    """

    def __init__(self, congestion_threshold: Optional[float] = None):
        # 默认值从 settings 读取 (2026-07-20 阶段 3 改造)
        if congestion_threshold is None:
            from app.core.config import settings
            congestion_threshold = settings.CONGESTION_THRESHOLD_HEAVY  # 默认 0.50
        self.congestion_threshold = congestion_threshold
    
    def get_realtime_data(self, intersection_id: str) -> Optional[Dict]:
        """
        获取路口实时数据（来自 FlowBuffer）
        
        优先返回 FlowBuffer 中的实时统计数据，
        如果没有则返回 None。
        """
        try:
            return flow_buffer_service.get_realtime_stats(intersection_id)
        except Exception as e:
            logger.warning(f"[SignalDecision] 获取实时数据失败: {e}")
            return None
    
    async def decide_signals(
        self,
        intersection_id: str,
        predictions: List[dict],
        active_incidents: List[dict],
        approaching_vehicles: List[dict],
        roads_data: Optional[Dict] = None,  # 新增：道路两端数据
    ) -> List[SignalCommand]:
        """
        生成信号指令列表 (增强版)
        
        决策流程：
        1. 紧急车辆处理 (最高优先级)
        2. 事故响应
        3. 道路拥堵逆推 (新增)
        4. 实时数据处理（FlowBuffer，优先级 8）
        5. 预测优化 (不再被阻断)
        """
        commands = []

        # Step 1: 紧急车辆处理 (最高优先级)
        emergency_commands = self._handle_emergency_vehicles(
            intersection_id, approaching_vehicles
        )
        commands.extend(emergency_commands)

        # Step 2: 事故响应
        incident_commands = self._handle_incidents(
            intersection_id, active_incidents
        )
        commands = self._merge_commands(commands, incident_commands)

        # Step 3: 道路拥堵逆推 (新增 - 双向分析)
        if roads_data:
            road_commands = self._handle_road_congestion(
                intersection_id, roads_data
            )
            commands = self._merge_commands(commands, road_commands)

        # Step 4: 实时数据处理（来自 FlowBuffer）
        realtime_commands = self._handle_realtime_data(intersection_id)
        commands = self._merge_commands(commands, realtime_commands)

        # Step 5: 预测优化 (不再被阻断，允许并行执行)
        prediction_commands = self._handle_predictions(
            intersection_id, predictions
        )
        commands = self._merge_commands(commands, prediction_commands)

        # Step 6: keep_current 兜底
        # 无任何事件触发时，返回一条 adjust_signal=0 的占位指令
        # 开发板收到 adjust_signal=0 本就不动作（KEEP_CURRENT 语义）
        # 这样下游 signal_control.py / device_command_service 仍有"最近一次决定"的记录
        # 前端 /admin/live/demo 可以看到"此刻决策服务有运行"，而不是空白
        if not commands:
            commands.append(SignalCommand(
                intersection_id=intersection_id,
                road_id=0,
                adjust_signal=0,  # KEEP_CURRENT
                reason="当前无异常，建议保持现状",
                source="keep_current",
                priority=1,
                valid_seconds=60,
                extra={"trigger": "no_event"}
            ))

        return commands

    def _handle_road_congestion(
        self,
        intersection_id: str,
        roads_data: Dict
    ) -> List[SignalCommand]:
        """
        处理道路级拥堵 (双向逆推算法)
        
        核心逻辑：
        - A→B 方向：取决于终点路口B的拥堵程度
        - B→A 方向：取决于起点路口A的拥堵程度
        """
        commands = []
        
        for road_id, data in roads_data.items():
            congestion_info = data.get('congestion_info')
            if not congestion_info:
                continue
            
            # 方向 A→B 处理
            if congestion_info.direction_ab.flow_status in ['congested', 'blocked']:
                road_id_int = normalize_road_id(road_id)
                if road_id_int is None:
                    continue
                commands.append(SignalCommand(
                    intersection_id=congestion_info.direction_ab.source_intersection_id,
                    road_id=road_id_int,
                    adjust_signal=1,
                    reason=f"道路{road_id} A→B {congestion_info.direction_ab.flow_status} "
                           f"(拥堵={congestion_info.direction_ab.congestion_level:.2f})",
                    source="road_congestion_ab",
                    priority=7,
                    valid_seconds=180,
                    extra={
                        "direction": "A→B",
                        "congestion_level": congestion_info.direction_ab.congestion_level,
                        "flow_status": congestion_info.direction_ab.flow_status,
                        "confidence": congestion_info.direction_ab.confidence,
                        "avg_speed": congestion_info.direction_ab.avg_speed,
                        "data_points": congestion_info.direction_ab.data_points
                    }
                ))
            
            # 方向 B→A 处理
            if congestion_info.direction_ba.flow_status in ['congested', 'blocked']:
                road_id_int = normalize_road_id(road_id)
                if road_id_int is None:
                    continue
                commands.append(SignalCommand(
                    intersection_id=congestion_info.direction_ba.source_intersection_id,
                    road_id=road_id_int,
                    adjust_signal=1,
                    reason=f"道路{road_id} B→A {congestion_info.direction_ba.flow_status} "
                           f"(拥堵={congestion_info.direction_ba.congestion_level:.2f})",
                    source="road_congestion_ba",
                    priority=7,
                    valid_seconds=180,
                    extra={
                        "direction": "B→A",
                        "congestion_level": congestion_info.direction_ba.congestion_level,
                        "flow_status": congestion_info.direction_ba.flow_status,
                        "confidence": congestion_info.direction_ba.confidence,
                        "avg_speed": congestion_info.direction_ba.avg_speed,
                        "data_points": congestion_info.direction_ba.data_points
                    }
                ))
        
        return commands

    def _handle_realtime_data(self, intersection_id: str) -> List[SignalCommand]:
        """
        处理实时数据（来自 FlowBuffer）
        
        基于 FlowBuffer 提供的当前 5 分钟窗口实时统计，
        判断是否需要立即调整信号。
        
        优先级: 8（高于预测优化，低于紧急车辆和事故）
        """
        commands = []
        
        realtime_stats = self.get_realtime_data(intersection_id)
        if not realtime_stats:
            return commands
        
        current_total = realtime_stats.get("current_total", 0)
        current_congestion = realtime_stats.get("current_congestion", 0.0)
        window_progress = realtime_stats.get("window_progress", 1.0)
        projected_total = realtime_stats.get("projected_5min_total", 0)
        
        # 如果窗口进度不足 50%，且当前流量已经很高，需要立即响应
        if window_progress < 0.5 and current_total > 30:
            # 基于当前流量预测 5 分钟总量
            projected_rate = current_total / window_progress if window_progress > 0 else 0
            estimated_5min_total = projected_rate * 0.5  # 估算剩余半分钟
            
            # 阈值判断
            if estimated_5min_total > 100 or current_congestion > 0.7:
                commands.append(SignalCommand(
                    intersection_id=intersection_id,
                    road_id=0,  # "realtime" 占位 → 默认东
                    adjust_signal=1,
                    reason=f"实时拥堵预警(current={current_total}, "
                           f"congestion={current_congestion:.2f})",
                    source="realtime_flow",
                    priority=8,
                    valid_seconds=60,  # 实时数据有效期短
                    extra={
                        "current_total": current_total,
                        "current_congestion": current_congestion,
                        "window_progress": window_progress,
                        "projected_5min_total": projected_total,
                        "per_road": realtime_stats.get("per_road", {}),
                        "data_source": "flow_buffer"
                    }
                ))
        
        # 检查分道路统计
        per_road = realtime_stats.get("per_road", {})
        for road_id, road_count in per_road.items():
            if road_count > 20 and window_progress < 0.5:
                road_id_int = normalize_road_id(road_id)
                if road_id_int is None:
                    continue
                commands.append(SignalCommand(
                    intersection_id=intersection_id,
                    road_id=road_id_int,
                    adjust_signal=1,
                    reason=f"道路{road_id}实时高流量({road_count}辆/{int(window_progress*5)}分钟)",
                    source="realtime_flow_road",
                    priority=8,
                    valid_seconds=60,
                    extra={
                        "road_count": road_count,
                        "window_progress": window_progress,
                        "data_source": "flow_buffer"
                    }
                ))
        
        return commands

    def _handle_emergency_vehicles(
        self,
        intersection_id: str,
        vehicles: List[dict]
    ) -> List[SignalCommand]:
        """处理紧急车辆 - 强制放行"""
        commands = []

        for vehicle in vehicles:
            road_id = vehicle.get('road_id')
            if not road_id:
                continue

            road_id_int = normalize_road_id(road_id)
            if road_id_int is None:
                continue

            commands.append(SignalCommand(
                intersection_id=intersection_id,
                road_id=road_id_int,
                adjust_signal=3,  # 紧急车辆 → 强制绿灯
                reason=f"紧急车辆({vehicle.get('vehicle_type')})",
                source="emergency_vehicle",
                priority=10,
                valid_seconds=vehicle.get('eta_seconds', 60) + 30,
                extra={"vehicle_id": vehicle.get('id')}
            ))

        return commands

    def _handle_incidents(
        self,
        intersection_id: str,
        incidents: List[dict]
    ) -> List[SignalCommand]:
        """处理事故 - 限制事故方向通行"""
        commands = []

        severity_priority = {
            'critical': 9,
            'high': 8,
            'medium': 7,
            'low': 6
        }

        for incident in incidents:
            # 获取事故影响的道路ID
            road_id = incident.get('road_id')
            if not road_id:
                continue

            road_id_int = normalize_road_id(road_id)
            if road_id_int is None:
                continue

            commands.append(SignalCommand(
                intersection_id=intersection_id,
                road_id=road_id_int,
                adjust_signal=2,  # 事故方向 → 强制红灯
                reason=f"事故({incident.get('incident_type')})",
                source="incident_response",
                priority=severity_priority.get(incident.get('severity'), 7),
                valid_seconds=incident.get('estimated_duration', 300),
                extra={"incident_id": incident.get('id')}
            ))

        return commands

    def _handle_predictions(
        self,
        intersection_id: str,
        predictions: List[dict]
    ) -> List[SignalCommand]:
        """处理预测数据 - 预防性调整"""
        if not predictions:
            return []

        commands = []

        road_predictions = {}
        for pred in predictions:
            pred_road_id = pred.get('road_id')
            if not pred_road_id:
                continue

            if pred_road_id not in road_predictions:
                road_predictions[pred_road_id] = []
            road_predictions[pred_road_id].append(pred)

        for road_id, preds in road_predictions.items():
            is_congested = any(
                p.get('congestion_level', 0) > self.congestion_threshold
                for p in preds[:3]
            )

            if is_congested:
                avg_flow = sum(p.get('predicted_flow', 0) for p in preds) / len(preds)
                road_id_int = normalize_road_id(road_id)
                if road_id_int is None:
                    continue
                commands.append(SignalCommand(
                    intersection_id=intersection_id,
                    road_id=road_id_int,
                    adjust_signal=1,  # 预测拥堵 → 延长绿灯
                    reason=f"预测拥堵(flow={avg_flow:.0f})",
                    source="auto_prediction",
                    priority=5,
                    valid_seconds=300
                ))

        return commands

    def _merge_commands(
        self,
        existing: List[SignalCommand],
        new: List[SignalCommand]
    ) -> List[SignalCommand]:
        """合并相同 intersection_id + road_id 的命令，保留更高优先级"""
        merged = {}

        for cmd in existing + new:
            key = (cmd.intersection_id, cmd.road_id)
            if key not in merged or cmd.priority > merged[key].priority:
                merged[key] = cmd

        return list(merged.values())


# 创建全局服务实例
signal_decision_service = SignalDecisionService()
