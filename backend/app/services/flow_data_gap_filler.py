"""
车流数据缺失补全服务

提供数据缺失检测和插值补全功能，支持：
1. 线性插值：适用于少量连续缺失（< 3个窗口）
2. 历史同时段填充：适用于大量连续缺失（>= 3个窗口）
3. 边界填充：适用于数据开头/结尾缺失

使用场景：
- P0: API 查询时补全 (traffic.py)
- P1: 预测前数据补全 (prediction.py)
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class GapInfo:
    """缺失窗口信息"""
    start_time: datetime
    end_time: datetime
    gap_count: int  # 缺失的窗口数量
    prev_value: Optional[Dict] = None  # 前一个有效值
    next_value: Optional[Dict] = None  # 后一个有效值
    
    def __repr__(self):
        return f"Gap({self.start_time} ~ {self.end_time}, {self.gap_count} windows)"


@dataclass
class FilledData:
    """补全后的数据"""
    original_count: int
    filled_count: int
    gaps: List[GapInfo]
    method: str  # 'linear', 'historical', 'forward', 'backward'
    
    def __repr__(self):
        return f"FilledData(original={self.original_count}, filled={self.filled_count}, gaps={len(self.gaps)}, method={self.method})"


class FlowDataGapFiller:
    """
    车流数据缺失补全器
    
    核心功能：
    1. 检测数据中的时间窗口缺失
    2. 根据缺失情况选择合适的补全策略
    3. 生成补全后的数据
    """
    
    # 时间窗口间隔（分钟）
    WINDOW_MINUTES = 5
    
    # 线性插值阈值：连续缺失少于该数量使用线性插值
    LINEAR_THRESHOLD = 3
    
    def __init__(self, window_minutes: int = 5):
        self.WINDOW_MINUTES = window_minutes
        self.interval = timedelta(minutes=window_minutes)
    
    def detect_gaps(
        self, 
        data: List[Dict],
        timestamp_field: str = 'timestamp',
        sort_key: str = 'timestamp'
    ) -> List[GapInfo]:
        """
        检测数据中的缺失时间窗口
        
        Args:
            data: 数据列表
            timestamp_field: 时间戳字段名
            
        Returns:
            缺失窗口信息列表
        """
        if not data:
            return []
        
        # 按时间排序
        sorted_data = sorted(data, key=lambda x: x.get(timestamp_field, ''))
        
        gaps = []
        for i in range(len(sorted_data) - 1):
            current_ts = sorted_data[i].get(timestamp_field) if isinstance(sorted_data[i], dict) else sorted_data[i].timestamp
            next_ts = sorted_data[i + 1].get(timestamp_field) if isinstance(sorted_data[i + 1], dict) else sorted_data[i + 1].timestamp
            
            if isinstance(current_ts, str):
                current_ts = datetime.fromisoformat(current_ts.replace('Z', '+00:00'))
            if isinstance(next_ts, str):
                next_ts = datetime.fromisoformat(next_ts.replace('Z', '+00:00'))
            
            # 计算时间差
            diff_minutes = (next_ts - current_ts).total_seconds() / 60
            
            # 如果间隔大于一个窗口，说明有缺失
            # 公式：(间隔时间 - 一个窗口) / 窗口长度，然后向上取整
            # 例如：7分钟间隔 -> (7-5)/5 = 0.4 → 1个缺失
            #       10分钟间隔 -> (10-5)/5 = 1 → 1个缺失
            #       16分钟间隔 -> (16-5)/5 = 2.2 → 3个缺失
            if diff_minutes > self.WINDOW_MINUTES + 1:  # 1分钟容差
                gap_count = int((diff_minutes - self.WINDOW_MINUTES) / self.WINDOW_MINUTES) + 1
                
                # 计算缺失区间的起止时间
                gap_start = current_ts + self.interval
                gap_end = gap_start + self.interval * (gap_count - 1)
                
                gap_info = GapInfo(
                    start_time=gap_start,
                    end_time=gap_end,
                    gap_count=gap_count,
                    prev_value=sorted_data[i],
                    next_value=sorted_data[i + 1]
                )
                gaps.append(gap_info)
                logger.debug(f"检测到缺失: {gap_info}")
        
        if gaps:
            logger.info(f"检测到 {len(gaps)} 个缺失区间，共 {sum(g.gap_count for g in gaps)} 个窗口")
        
        return gaps
    
    def _get_field_value(self, record: Dict, field_name: str, default: Any = 0) -> Any:
        """安全获取字段值"""
        if record is None:
            return default
        
        # 处理嵌套字段（如 detection_data.total_count）
        if '.' in field_name:
            parts = field_name.split('.')
            value = record
            for part in parts:
                if isinstance(value, dict):
                    value = value.get(part, default)
                else:
                    return default
            return value
        
        return record.get(field_name, default)
    
    def _interpolate_value(
        self,
        prev_value: float,
        next_value: float,
        prev_time: datetime,
        next_time: datetime,
        target_time: datetime
    ) -> float:
        """
        线性插值计算
        
        Args:
            prev_value: 前一个值
            next_value: 后一个值
            prev_time: 前一个时间点
            next_time: 后一个时间点
            target_time: 目标时间点
            
        Returns:
            插值后的值
        """
        if prev_time == next_time:
            return prev_value
        
        # 计算插值比例
        total_duration = (next_time - prev_time).total_seconds()
        elapsed = (target_time - prev_time).total_seconds()
        ratio = elapsed / total_duration
        
        # 线性插值
        return prev_value + (next_value - prev_value) * ratio
    
    def _estimate_congestion_from_flow(self, flow: float, period: str = 'midday') -> float:
        """
        根据流量估算拥堵等级
        
        基于经验公式：拥堵等级 ≈ min(1.0, flow / 200)
        高峰时段阈值更低，非高峰时段阈值更高
        """
        if period in ['morning_peak', 'evening_peak']:
            threshold = 150  # 高峰时段更易拥堵
        elif period == 'night':
            threshold = 50   # 夜间阈值低
        else:
            threshold = 200  # 平时阈值
        
        return min(1.0, flow / threshold)
    
    def _estimate_speed_from_congestion(self, congestion: float, base_speed: float = 45) -> int:
        """
        根据拥堵等级估算速度
        
        拥堵越高，速度越低
        """
        return max(10, int(base_speed * (1 - congestion * 0.6)))
    
    def fill_gap_linear(
        self,
        gap: GapInfo,
        intersection_id: str = None,
        camera_id: str = None,
        fill_speed: bool = True,
        fill_congestion: bool = True
    ) -> List[Dict]:
        """
        对单个缺失区间使用线性插值补全
        
        Args:
            gap: 缺失窗口信息
            intersection_id: 路口ID
            camera_id: 摄像头ID
            fill_speed: 是否补全速度
            fill_congestion: 是否补全拥堵等级
            
        Returns:
            补全的数据列表
        """
        if gap.gap_count <= 0 or gap.prev_value is None or gap.next_value is None:
            return []
        
        # 获取前后值
        prev_data = gap.prev_value
        next_data = gap.next_value
        
        # 获取需要插值的字段
        prev_flow = self._get_field_value(prev_data, 'total_count', 
                                          self._get_field_value(prev_data, 'detection_data.total_count', 50))
        next_flow = self._get_field_value(next_data, 'total_count',
                                          self._get_field_value(next_data, 'detection_data.total_count', 50))
        
        prev_speed = self._get_field_value(prev_data, 'avg_speed',
                                          self._get_field_value(prev_data, 'detection_data.avg_speed', 45))
        next_speed = self._get_field_value(next_data, 'avg_speed',
                                          self._get_field_value(next_data, 'detection_data.avg_speed', 45))
        
        prev_congestion = self._get_field_value(prev_data, 'congestion_level',
                                               self._get_field_value(prev_data, 'detection_data.congestion_level', 0.3))
        next_congestion = self._get_field_value(next_data, 'congestion_level',
                                               self._get_field_value(next_data, 'detection_data.congestion_level', 0.3))
        
        # 获取时间
        prev_time = prev_data.get('timestamp') if isinstance(prev_data, dict) else prev_data.timestamp
        next_time = next_data.get('timestamp') if isinstance(next_data, dict) else next_data.timestamp
        
        if isinstance(prev_time, str):
            prev_time = datetime.fromisoformat(prev_time.replace('Z', '+00:00'))
        if isinstance(next_time, str):
            next_time = datetime.fromisoformat(next_time.replace('Z', '+00:00'))
        
        filled_data = []
        # 从第一个缺失窗口开始，填充 gap_count 个窗口
        current_time = gap.start_time
        
        for i in range(gap.gap_count):
            # 线性插值
            flow = int(self._interpolate_value(prev_flow, next_flow, prev_time, next_time, current_time))
            
            result = {
                'timestamp': current_time,
                'intersection_id': intersection_id or self._get_field_value(prev_data, 'intersection_id'),
                'camera_id': camera_id or self._get_field_value(prev_data, 'camera_id'),
                'detection_data': {
                    'total_count': flow,
                },
                'is_filled': True,
                'fill_method': 'linear',
                'gap_info': {
                    'original_prev': prev_time.isoformat(),
                    'original_next': next_time.isoformat(),
                }
            }
            
            if fill_speed:
                speed = int(self._interpolate_value(prev_speed, next_speed, prev_time, next_time, current_time))
                result['detection_data']['avg_speed'] = speed
            
            if fill_congestion:
                congestion = self._interpolate_value(prev_congestion, next_congestion, prev_time, next_time, current_time)
                result['detection_data']['congestion_level'] = round(max(0, min(1, congestion)), 3)
            
            filled_data.append(result)
            # 移动到下一个窗口
            current_time = current_time + self.interval
        
        return filled_data
    
    def fill_gap_historical(
        self,
        gap: GapInfo,
        historical_data: List[Dict],
        intersection_id: str = None,
        camera_id: str = None
    ) -> List[Dict]:
        """
        使用历史同时段数据填充缺失
        
        策略：查找历史上同一星期几、同一时段的平均值
        
        Args:
            gap: 缺失窗口信息
            historical_data: 历史数据列表（用于查找同期数据）
            intersection_id: 路口ID
            camera_id: 摄像头ID
        """
        if not historical_data or gap.gap_count <= 0:
            return self.fill_gap_linear(gap, intersection_id, camera_id)
        
        # 分析缺失时间的特征（星期几、小时）
        target_weekday = gap.start_time.weekday()
        target_hour = gap.start_time.hour
        target_minute = gap.start_time.minute
        
        # 在历史数据中查找同一时段的数据
        similar_records = []
        for record in historical_data:
            record_time = record.get('timestamp')
            if isinstance(record_time, str):
                record_time = datetime.fromisoformat(record_time.replace('Z', '+00:00'))
            
            # 同一星期几、同一小时（±1小时范围）
            if (record_time.weekday() == target_weekday and 
                abs(record_time.hour - target_hour) <= 1):
                similar_records.append(record)
        
        if not similar_records:
            logger.warning(f"未找到历史同期数据，使用线性插值")
            return self.fill_gap_linear(gap, intersection_id, camera_id)
        
        # 计算平均值
        avg_flow = np.mean([
            self._get_field_value(r, 'total_count', 
                                 self._get_field_value(r, 'detection_data.total_count', 50))
            for r in similar_records
        ])
        avg_speed = np.mean([
            self._get_field_value(r, 'avg_speed',
                                 self._get_field_value(r, 'detection_data.avg_speed', 45))
            for r in similar_records
        ])
        avg_congestion = np.mean([
            self._get_field_value(r, 'congestion_level',
                                 self._get_field_value(r, 'detection_data.congestion_level', 0.3))
            for r in similar_records
        ])
        
        logger.info(f"历史同时段填充: 找到 {len(similar_records)} 条同期数据，avg_flow={avg_flow:.1f}")
        
        # 生成补全数据
        filled_data = []
        current_time = gap.start_time
        
        while current_time <= gap.end_time:
            result = {
                'timestamp': current_time,
                'intersection_id': intersection_id or gap.prev_value.get('intersection_id') if gap.prev_value else None,
                'camera_id': camera_id or gap.prev_value.get('camera_id') if gap.prev_value else None,
                'detection_data': {
                    'total_count': int(avg_flow),
                    'avg_speed': int(avg_speed),
                    'congestion_level': round(max(0, min(1, avg_congestion)), 3),
                },
                'is_filled': True,
                'fill_method': 'historical',
                'historical_sample_count': len(similar_records)
            }
            filled_data.append(result)
            current_time += self.interval
        
        return filled_data
    
    def fill_data(
        self,
        data: List[Dict],
        intersection_id: str = None,
        camera_id: str = None,
        historical_data: List[Dict] = None,
        timestamp_field: str = 'timestamp'
    ) -> Tuple[List[Dict], FilledData]:
        """
        填充数据中的所有缺失窗口
        
        Args:
            data: 原始数据列表
            intersection_id: 路口ID（用于补全数据的字段）
            camera_id: 摄像头ID
            historical_data: 历史数据（用于历史同时段填充）
            timestamp_field: 时间戳字段名
            
        Returns:
            (补全后的数据, 补全统计信息)
        """
        if not data:
            return [], FilledData(
                original_count=0,
                filled_count=0,
                gaps=[],
                method='none'
            )
        
        # 检测缺失
        gaps = self.detect_gaps(data, timestamp_field)
        
        if not gaps:
            # 无缺失，返回原始数据
            return list(data), FilledData(
                original_count=len(data),
                filled_count=0,
                gaps=[],
                method='none'
            )
        
        # 收集所有补全数据
        all_filled = []
        total_filled = 0
        
        for gap in gaps:
            # 根据缺失数量选择补全策略
            if gap.gap_count < self.LINEAR_THRESHOLD and gap.prev_value and gap.next_value:
                # 少量缺失：使用线性插值
                filled = self.fill_gap_linear(gap, intersection_id, camera_id)
                method = 'linear'
            elif historical_data and len(historical_data) > 10:
                # 大量缺失且有历史数据：使用历史同时段填充
                filled = self.fill_gap_historical(gap, historical_data, intersection_id, camera_id)
                method = 'historical'
            else:
                # 无历史数据：使用线性插值
                filled = self.fill_gap_linear(gap, intersection_id, camera_id)
                method = 'linear'
            
            all_filled.extend(filled)
            total_filled += len(filled)
            logger.debug(f"补全区间 {gap}: {len(filled)} 条数据, 方法={method}")
        
        # 合并原始数据和补全数据
        result = list(data) + all_filled
        
        # 按时间排序
        result.sort(key=lambda x: x.get(timestamp_field))
        
        # 构建补全统计
        fill_info = FilledData(
            original_count=len(data),
            filled_count=total_filled,
            gaps=gaps,
            method=method
        )
        
        logger.info(f"数据补全完成: 原始 {len(data)} 条, 补全 {total_filled} 条, 共 {len(result)} 条")
        
        return result, fill_info
    
    def fill_data_simple(
        self,
        data: List[Dict],
        timestamp_field: str = 'timestamp'
    ) -> List[Dict]:
        """
        简化版补全：只返回补全后的数据，不返回统计信息
        
        Args:
            data: 原始数据列表
            timestamp_field: 时间戳字段名
            
        Returns:
            补全后的数据列表
        """
        filled_data, _ = self.fill_data(data, timestamp_field=timestamp_field)
        return filled_data


# 全局实例
flow_data_gap_filler = FlowDataGapFiller()
