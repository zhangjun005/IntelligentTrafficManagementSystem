"""
道路拥堵计算器

通过道路两端路口的检测数据逆推双向道路的拥堵状态。

核心逻辑：
- 每条道路是双向的（两个方向独立分析）
- A→B 方向的拥堵程度取决于路口B的拥堵情况（下游路口）
- B→A 方向的拥堵程度取决于路口A的拥堵情况（下游路口）
"""
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class DirectionCongestion:
    """
    单向拥堵信息
    """
    direction: str                    # 方向标识，如 "A→B"
    source_intersection_id: str      # 下游路口ID（拥堵来源）
    congestion_level: float          # 拥堵等级 0-1
    avg_speed: float                 # 平均速度 km/h
    flow_status: str                # 'normal'/'congested'/'blocked'
    confidence: float               # 置信度 0-1
    data_points: int               # 用于计算的数据点数量


@dataclass
class RoadCongestionInfo:
    """
    道路双向拥堵信息
    """
    road_id: str
    
    # A→B 方向（从起点到终点）
    direction_ab: DirectionCongestion
    
    # B→A 方向（从终点到起点）
    direction_ba: DirectionCongestion
    
    # 综合拥堵等级（取两个方向的最大值）
    overall_congestion: float
    
    # 综合置信度
    overall_confidence: float


class RoadCongestionCalculator:
    """
    道路拥堵计算器
    
    通过道路两端路口的检测数据逆推双向道路的拥堵状态。
    无需新增数据表，直接使用现有的路口检测数据。
    """
    
    # 阈值常量
    BLOCKED_THRESHOLD = 0.70        # 堵塞阈值
    CONGESTED_THRESHOLD = 0.50     # 拥堵阈值
    LOW_SPEED_THRESHOLD = 15.0       # 低速阈值 km/h
    
    def __init__(self):
        self._cache: Dict[str, RoadCongestionInfo] = {}
    
    def calculate(
        self,
        road_id: str,
        start_intersection_id: str,
        end_intersection_id: str,
        start_data: List[dict],      # 起点路口检测数据
        end_data: List[dict],        # 终点路口检测数据
    ) -> RoadCongestionInfo:
        """
        计算道路双向拥堵状态
        
        Args:
            road_id: 道路ID
            start_intersection_id: 起点路口ID
            end_intersection_id: 终点路口ID
            start_data: 起点路口的检测数据列表
            end_data: 终点路口的检测数据列表
        
        Returns:
            RoadCongestionInfo: 双向拥堵信息
        """
        # 计算起点指标
        start_metrics = self._calculate_metrics(start_data)
        
        # 计算终点指标
        end_metrics = self._calculate_metrics(end_data)
        
        # A→B 方向：使用终点路口B的数据（下游路口）
        direction_ab = self._calculate_direction_congestion(
            direction="A→B",
            downstream_metrics=end_metrics,
            downstream_intersection_id=end_intersection_id
        )
        
        # B→A 方向：使用起点路口A的数据（下游路口）
        direction_ba = self._calculate_direction_congestion(
            direction="B→A",
            downstream_metrics=start_metrics,
            downstream_intersection_id=start_intersection_id
        )
        
        # 综合拥堵等级取两个方向的最大值
        overall_congestion = max(
            direction_ab.congestion_level,
            direction_ba.congestion_level
        )
        
        # 综合置信度取加权平均
        overall_confidence = (
            direction_ab.confidence * direction_ab.data_points +
            direction_ba.confidence * direction_ba.data_points
        ) / max(direction_ab.data_points + direction_ba.data_points, 1)
        
        return RoadCongestionInfo(
            road_id=road_id,
            direction_ab=direction_ab,
            direction_ba=direction_ba,
            overall_congestion=overall_congestion,
            overall_confidence=overall_confidence
        )
    
    def _calculate_metrics(self, data: List[dict]) -> Dict:
        """
        从检测数据列表计算关键指标
        
        Args:
            data: 检测数据列表，每项包含 congestion_level, avg_speed, total_count
        
        Returns:
            指标字典
        """
        if not data:
            return {
                'congestion': 0.0,
                'speed': 45.0,
                'flow': 0,
                'data_points': 0
            }
        
        # 取最近3条数据计算平均值
        recent = data[-3:] if len(data) >= 3 else data
        
        congestion_values = [d.get('congestion_level', 0) for d in recent]
        speed_values = [d.get('avg_speed', 45) for d in recent]
        flow_values = [d.get('total_count', 0) for d in recent]
        
        return {
            'congestion': sum(congestion_values) / len(congestion_values),
            'speed': sum(speed_values) / len(speed_values),
            'flow': sum(flow_values) / len(flow_values),
            'data_points': len(recent)
        }
    
    def _calculate_direction_congestion(
        self,
        direction: str,
        downstream_metrics: Dict,
        downstream_intersection_id: str
    ) -> DirectionCongestion:
        """
        计算单向拥堵程度
        
        核心逻辑：
        下游路口的拥堵程度直接反映该方向的拥堵程度。
        如果车辆要驶入的下游路口拥堵，说明该方向道路上的车辆无法及时消散。
        
        Args:
            direction: 方向标识
            downstream_metrics: 下游路口的指标
            downstream_intersection_id: 下游路口ID
        
        Returns:
            DirectionCongestion: 单向拥堵信息
        """
        congestion = downstream_metrics.get('congestion', 0.0)
        speed = downstream_metrics.get('speed', 45.0)
        data_points = downstream_metrics.get('data_points', 0)
        
        # 计算置信度
        if data_points >= 10:
            confidence = 0.9
        elif data_points >= 5:
            confidence = 0.7
        elif data_points >= 3:
            confidence = 0.5
        else:
            confidence = 0.3
        
        # 拥堵状态判断
        flow_status = 'normal'
        final_congestion = congestion
        
        # 条件1：拥堵等级过高
        if congestion >= self.BLOCKED_THRESHOLD:
            flow_status = 'blocked'
            final_congestion = congestion
        elif congestion >= self.CONGESTED_THRESHOLD:
            flow_status = 'congested'
            final_congestion = congestion
        
        # 条件2：速度过低（即使拥堵等级不高，也说明有问题）
        if speed < self.LOW_SPEED_THRESHOLD:
            if flow_status == 'normal':
                flow_status = 'congested'
            else:
                flow_status = 'blocked'
            final_congestion = max(final_congestion, 0.6)
        
        return DirectionCongestion(
            direction=direction,
            source_intersection_id=downstream_intersection_id,
            congestion_level=final_congestion,
            avg_speed=speed,
            flow_status=flow_status,
            confidence=confidence,
            data_points=data_points
        )
    
    def get_congestion_summary(self, info: RoadCongestionInfo) -> str:
        """
        生成拥堵摘要描述
        """
        summary_parts = []
        
        if info.direction_ab.flow_status != 'normal':
            summary_parts.append(
                f"A→B: {info.direction_ab.flow_status} "
                f"(拥堵={info.direction_ab.congestion_level:.2f})"
            )
        
        if info.direction_ba.flow_status != 'normal':
            summary_parts.append(
                f"B→A: {info.direction_ba.flow_status} "
                f"(拥堵={info.direction_ba.congestion_level:.2f})"
            )
        
        if not summary_parts:
            return "畅通"
        
        return "; ".join(summary_parts)


# 创建全局计算器实例
road_congestion_calculator = RoadCongestionCalculator()
