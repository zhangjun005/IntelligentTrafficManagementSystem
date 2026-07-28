"""
车流预测服务 v3.0
混合策略：指数平滑 + sklearn HistGradientBoostingRegressor
无外部依赖问题，完全兼容 scikit-learn 1.8+
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple, Literal, Any
from collections import deque
import numpy as np

from app.utils.time import beijing_now

logger = logging.getLogger(__name__)


# beijing_now() 已迁移至 app.utils.time（统一时间入口）
# 历史保留位置: app/services/prediction_hybrid.py:15（已删除 2026-07-20）

# 集中常量 (2026-07-20)
from app.constants.traffic import DEFAULT_FLOW_BY_PERIOD as SHARED_DEFAULT_FLOW_BY_PERIOD


def parse_timestamp_to_utc(ts) -> datetime:
    """将时间戳解析为 UTC datetime，确保时区一致"""
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            # 无时区信息，假设是 UTC
            return ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    if isinstance(ts, str):
        # 处理 ISO 格式时间
        ts_str = ts.replace('Z', '+00:00')
        dt = datetime.fromisoformat(ts_str)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return datetime.now(timezone.utc)


class HybridTrafficPredictor:
    """
    混合车流预测器 v3.0

    预测策略选择：
    - <5 条数据:   时段均值 (DEFAULT) - 冷启动
    - 5-15 条:     简单指数平滑 (SIMPLE) - 短期趋势
    - 15-50 条:    Holt-Winters 双指数平滑 (TREND) - 趋势
    - >50 条:      sklearn HistGradientBoosting (ML) - 复杂模式

    特点：
    - 无需 lightgbm，避免版本兼容问题
    - 使用 sklearn 原生实现，版本稳定
    - CPU 友好，无需额外依赖
    - 完全兼容现有 API 接口
    """

    # ============ 常量配置 ============

    # 时间段默认流量（单位：辆/5分钟）— 从 constants 统一读取 (2026-07-20)
    DEFAULT_FLOW_BY_PERIOD = SHARED_DEFAULT_FLOW_BY_PERIOD


    # 数据量阈值
    THRESHOLD_DEFAULT = 5      # <5 用时段均值
    THRESHOLD_SIMPLE = 15      # 5-15 用指数平滑
    THRESHOLD_TREND = 50       # 15-50 用 Holt-Winters
    # >50 用 ML 模型

    # 指数平滑参数
    SIMPLE_ALPHA = 0.3         # 简单指数平滑的平滑系数
    HOLT_ALPHA = 0.3           # Holt 双指数平滑的平滑系数
    HOLT_BETA = 0.1           # 趋势平滑系数

    # ML 模型参数（sklearn HistGradientBoosting）
    ML_PARAMS = {
        'max_iter': 100,           # 迭代次数，CPU 友好
        'learning_rate': 0.1,
        'max_depth': 5,           # 限制深度，减少过拟合
        'min_samples_leaf': 5,
        'l2_regularization': 0.1,
        'random_state': 42,
    }

    # 特征列（简化版，适合少量数据）
    FEATURE_COLUMNS = [
        'hour_sin', 'hour_cos',
        'minute_sin', 'minute_cos',
        'day_of_week_sin', 'day_of_week_cos',
        'is_weekend',
        'is_peak_morning', 'is_peak_evening',
        'flow_lag_1', 'flow_lag_2', 'flow_lag_3',
        'flow_ma_3', 'flow_ma_6',
        'speed_lag_1',
    ]

    # 版本信息
    MODEL_VERSION = "3.0"
    FEATURE_VERSION = "3.0"

    def __init__(self):
        # ML 模型存储
        self.private_models: Dict[str, any] = {}
        self.global_model: Optional[any] = None
        self.global_is_trained: bool = False
        self.private_is_trained: Dict[str, bool] = {}

        # 统计信息
        self.intersection_stats: Dict[str, Dict] = {}

        # Redis 初始化标记
        self._redis_store_initialized = False
        self._model_version_mismatch: bool = False

        # 指数平滑状态（每个路口一个）
        self._smoothing_states: Dict[str, Dict] = {}

    async def _ensure_redis_initialized(self):
        """确保从 Redis 加载模型"""
        if self._redis_store_initialized:
            return
        try:
            from app.services.redis_model_store import redis_model_store

            model, meta = await redis_model_store.load_global_model()
            if model:
                saved_version = meta.get('feature_version', '0.0') if meta else '0.0'
                if saved_version != self.FEATURE_VERSION:
                    logger.warning(f"全局模型版本不匹配，跳过加载")
                    self._model_version_mismatch = True
                else:
                    self.global_model = model
                    self.global_is_trained = True
                    logger.info("从 Redis 加载全局模型成功")

            private_models = await redis_model_store.load_all_private_models()
            for iid, (model, meta) in private_models.items():
                saved_version = meta.get('feature_version', '0.0') if meta else '0.0'
                if saved_version != self.FEATURE_VERSION:
                    logger.warning(f"路口 {iid} 模型版本不匹配，跳过")
                    self._model_version_mismatch = True
                    continue
                self.private_models[iid] = model
                self.private_is_trained[iid] = True
                if meta and 'stats' in meta:
                    self.intersection_stats[iid] = meta['stats']

            self._redis_store_initialized = True
        except Exception as e:
            logger.warning(f"Redis 模型加载失败: {e}")

    def _get_period(self, hour: int) -> str:
        """根据小时获取时间段"""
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

    def _extract_time_features(self, timestamp: datetime) -> Dict:
        """提取时间特征"""
        hour = timestamp.hour
        minute = timestamp.minute
        day_of_week = timestamp.weekday()

        return {
            'hour_sin': np.sin(2 * np.pi * hour / 24),
            'hour_cos': np.cos(2 * np.pi * hour / 24),
            'minute_sin': np.sin(2 * np.pi * minute / 60),
            'minute_cos': np.cos(2 * np.pi * minute / 60),
            'day_of_week_sin': np.sin(2 * np.pi * day_of_week / 7),
            'day_of_week_cos': np.cos(2 * np.pi * day_of_week / 7),
            'is_weekend': 1 if day_of_week >= 5 else 0,
            'is_peak_morning': 1 if 7 <= hour <= 9 else 0,
            'is_peak_evening': 1 if 17 <= hour <= 19 else 0,
        }

    def _build_features(self, data_list: List[Dict], idx: int, intersection_id: str = None) -> Dict:
        """构建滞后和统计特征"""
        features = {}

        # 流量滞后
        for lag in [1, 2, 3]:
            if idx >= lag:
                features[f'flow_lag_{lag}'] = data_list[idx - lag].get('total_count', 0)
            else:
                features[f'flow_lag_{lag}'] = 0

        # 移动平均
        for window in [3, 6]:
            if idx >= window:
                flows = [data_list[i].get('total_count', 0) for i in range(idx-window, idx)]
                features[f'flow_ma_{window}'] = np.mean(flows)
            else:
                features[f'flow_ma_{window}'] = 0

        # 速度滞后
        if idx >= 1:
            features['speed_lag_1'] = data_list[idx - 1].get('avg_speed', 45)
        else:
            features['speed_lag_1'] = 45

        return features

    # ============ 核心预测方法 ============

    def _predict_default(self, intersection_id: str, timestamp: datetime) -> int:
        """
        方法1: 时段均值预测（冷启动）
        用于数据极少(<5条)的情况
        """
        period = self._get_period(timestamp.hour)
        return self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)

    def _predict_simple_exponential_smoothing(
        self, data_list: List[Dict], n_periods: int, intersection_id: str
    ) -> List[Dict]:
        """
        方法2: 简单指数平滑
        适用于 5-15 条数据
        使用递推公式: S_t = alpha * y_{t-1} + (1-alpha) * S_{t-1}
        """
        # 提取流量序列
        flows = [d.get('total_count', 0) for d in data_list]
        last_ts = parse_timestamp_to_utc(data_list[-1].get('timestamp'))

        # 初始化：使用简单均值
        alpha = self.SIMPLE_ALPHA
        if len(flows) == 1:
            level = flows[0]
        else:
            # 使用最近几个值的加权平均作为初始水平
            level = np.mean(flows[-3:]) if len(flows) >= 3 else np.mean(flows)

        predictions = []
        current_data = data_list.copy()

        for i in range(n_periods):
            next_ts = last_ts + timedelta(minutes=5 * (i + 1))
            period = self._get_period(next_ts.hour)

            # 预测 = 当前水平 + 时段调整
            period_adjustment = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50) - 50
            pred = level + period_adjustment * 0.5  # 保留50%时段效应

            # 约束到合理范围
            pred = max(0, min(500, pred))
            pred_int = int(pred)

            predictions.append({
                'timestamp': next_ts.isoformat(),
                'predicted_flow': pred_int,
                'intersection_id': intersection_id,
                'congestion_level': min(1.0, pred_int / 200),
                'is_default': False,
                'prediction_type': 'simple_exponential_smoothing',
                'period': period,
            })

            # 更新水平（递推）
            if i < len(flows):
                actual = flows[-(len(flows) - i)]
            else:
                actual = pred  # 使用预测值继续递推

            level = alpha * actual + (1 - alpha) * level

            current_data.append({
                'timestamp': next_ts,
                'total_count': pred_int,
                'avg_speed': 45,
                'congestion_level': min(1.0, pred_int / 200)
            })

        return predictions

    def _predict_holt_winters(
        self, data_list: List[Dict], n_periods: int, intersection_id: str
    ) -> List[Dict]:
        """
        方法3: Holt 双指数平滑
        适用于 15-50 条数据
        同时捕捉水平和趋势: S_t = alpha * y_t + (1-alpha) * (S_{t-1} + b_{t-1})
                             b_t = beta * (S_t - S_{t-1}) + (1-beta) * b_{t-1}
        """
        flows = [d.get('total_count', 0) for d in data_list]
        last_ts = parse_timestamp_to_utc(data_list[-1].get('timestamp'))

        alpha = self.HOLT_ALPHA
        beta = self.HOLT_BETA

        # 初始化水平和趋势
        if len(flows) >= 3:
            level = np.mean(flows[-3:])
            trend = (flows[-1] - flows[-3]) / 2
        else:
            level = np.mean(flows) if flows else 50
            trend = 0

        predictions = []
        current_data = data_list.copy()

        for i in range(n_periods):
            next_ts = last_ts + timedelta(minutes=5 * (i + 1))
            period = self._get_period(next_ts.hour)

            # 预测 = 水平 + 趋势
            raw_pred = level + (i + 1) * trend

            # 时段调整
            period_adjustment = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50) - 50
            pred = raw_pred + period_adjustment * 0.3

            # 约束
            pred = max(0, min(500, pred))
            pred_int = int(pred)

            predictions.append({
                'timestamp': next_ts.isoformat(),
                'predicted_flow': pred_int,
                'intersection_id': intersection_id,
                'congestion_level': min(1.0, pred_int / 200),
                'is_default': False,
                'prediction_type': 'holt_winters',
                'period': period,
            })

            # 更新（使用实际值或预测值）
            if i < len(flows) - 1:
                actual = flows[-(len(flows) - i - 1)]
                old_level = level
                level = alpha * actual + (1 - alpha) * (level + trend)
                trend = beta * (level - old_level) + (1 - beta) * trend
            else:
                old_level = level
                level = alpha * pred + (1 - alpha) * (level + trend)
                trend = beta * (level - old_level) + (1 - beta) * trend

            current_data.append({
                'timestamp': next_ts,
                'total_count': pred_int,
                'avg_speed': 45,
                'congestion_level': min(1.0, pred_int / 200)
            })

        return predictions

    def _prepare_ml_features(self, data_list: List[Dict]) -> Tuple[np.ndarray, np.ndarray]:
        """准备 ML 训练数据"""
        X_list, y_list = [], []
        for idx in range(len(data_list) - 1):
            ts = parse_timestamp_to_utc(data_list[idx].get('timestamp'))

            features = {
                **self._extract_time_features(ts),
                **self._build_features(data_list, idx)
            }
            X_list.append([features[col] for col in self.FEATURE_COLUMNS])
            y_list.append(data_list[idx + 1].get('total_count', 0))

        return np.array(X_list), np.array(y_list)

    async def _predict_ml(
        self, data_list: List[Dict], n_periods: int, intersection_id: str
    ) -> List[Dict]:
        """
        方法4: sklearn HistGradientBoostingRegressor
        适用于 >50 条数据
        """
        from sklearn.ensemble import HistGradientBoostingRegressor

        # 检查是否有预训练模型
        model = None
        if intersection_id and intersection_id in self.private_models:
            model = self.private_models[intersection_id]
        elif self.global_is_trained:
            model = self.global_model

        last_ts = parse_timestamp_to_utc(data_list[-1].get('timestamp'))

        # 如果没有模型，尝试训练
        if model is None and len(data_list) >= self.THRESHOLD_TREND:
            logger.info(f"[ML] 为路口 {intersection_id} 训练模型...")
            try:
                X, y = self._prepare_ml_features(data_list)
                model = HistGradientBoostingRegressor(**self.ML_PARAMS)
                model.fit(X, y)
                self.private_models[intersection_id] = model
                self.private_is_trained[intersection_id] = True
                logger.info(f"[ML] 路口 {intersection_id} 模型训练完成")
            except Exception as e:
                logger.warning(f"[ML] 训练失败: {e}，回退到 Holt-Winters")
                return self._predict_holt_winters(data_list, n_periods, intersection_id)

        # 使用模型预测
        predictions = []
        # 保存原始数据用于特征计算，不要修改原始数据
        original_data = data_list.copy()
        historical_avg = np.mean([d.get('total_count', 0) for d in data_list[-6:]])

        for i in range(n_periods):
            next_ts = last_ts + timedelta(minutes=5 * (i + 1))
            period = self._get_period(next_ts.hour)

            # 构建特征 - 使用原始数据计算，不使用预测值
            features = {
                **self._extract_time_features(next_ts),
                **self._build_features(original_data, len(original_data) - 1)
            }
            X_pred = np.array([[features[col] for col in self.FEATURE_COLUMNS]])

            # 预测
            raw_pred = model.predict(X_pred)[0]

            # 约束到合理范围
            pred = max(0, min(500, raw_pred))
            period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
            pred = max(period_avg * 0.2, min(period_avg * 3, pred))

            # 与历史均值融合（平滑）
            if historical_avg > 5:
                pred = pred * 0.8 + historical_avg * 0.2

            pred_int = int(pred)

            predictions.append({
                'timestamp': next_ts.isoformat(),
                'predicted_flow': pred_int,
                'intersection_id': intersection_id,
                'congestion_level': min(1.0, pred_int / 200),
                'is_default': False,
                'prediction_type': 'ml_histgb',
                'period': period,
                'raw_prediction': raw_pred,
            })

            # 只将预测值追加到 original_data 供下一步使用
            # 但保持与原始数据的区分，避免特征退化
            original_data.append({
                'timestamp': next_ts,
                'total_count': pred_int,
                'avg_speed': 45,
                'congestion_level': min(1.0, pred_int / 200)
            })

        return predictions

    # 分段策略的边界（单位：期，每期5分钟）
    SHORT_TERM_CUTOFF = 3       # 前3期 = 15分钟
    MEDIUM_TERM_CUTOFF = 9     # 前9期 = 45分钟
    # >9期（>45分钟）用长期策略

    def _select_strategy_for_range(
        self, data_count: int, period_index: int, total_periods: int
    ) -> str:
        """
        根据预测的时间范围选择策略

        分段策略：
        - 短期（≤3期/≤15分钟）：指数平滑 - 流量惯性最强
        - 中期（4-9期/15-45分钟）：Holt-Winters - 趋势
        - 长期（>9期/>45分钟）：ML 模型 - 周期模式
        """
        # 1. 冷启动：数据太少
        if data_count < self.THRESHOLD_DEFAULT:
            return 'default'

        # 2. 短期预测（≤3期）：使用指数平滑
        if period_index <= self.SHORT_TERM_CUTOFF:
            if data_count < self.THRESHOLD_SIMPLE:
                return 'simple_exponential'
            else:
                return 'holt_winters'

        # 3. 中期预测（4-9期）：使用 Holt-Winters
        if period_index <= self.MEDIUM_TERM_CUTOFF:
            return 'holt_winters'

        # 4. 长期预测（>9期）+ 足够数据：使用 ML
        if data_count >= self.THRESHOLD_TREND:
            return 'ml_histgb'

        # 5. 长期预测但数据不足：回退到 Holt-Winters
        return 'holt_winters'

    async def predict_next_n_periods(
        self, last_data: List[Dict], n_periods: int = 6, intersection_id: str = None
    ) -> List[Dict]:
        """
        混合预测主方法 - 分段混合策略

        核心思想：根据预测的时间范围选择最适合的方法
        - 短期（≤15分钟/3期）：指数平滑 - 流量有强惯性
        - 中期（15-45分钟/4-9期）：Holt-Winters - 趋势外推
        - 长期（>45分钟/>9期）：ML 模型 - 学习周期模式

        示例：
        - 请求1小时预测（12期）：
          - 前3期（15分钟）：holt_winters
          - 中间6期（15-45分钟）：holt_winters
          - 后3期（45-60分钟）：ml_histgb

        - 请求30分钟预测（6期）：
          - 全部6期：holt_winters（短期用统计方法更稳）
        """
        await self._ensure_redis_initialized()

        if not last_data:
            return self.get_default_prediction(intersection_id or 'unknown')

        data_count = len(last_data)
        target_id = intersection_id or last_data[-1].get('intersection_id', 'unknown')

        logger.info(
            f"[Predictor] 路口 {target_id} 数据量: {data_count} 条, "
            f"预测周期: {n_periods} 期 ({n_periods * 5}分钟)"
        )

        # 一次性生成所有预测（使用原始数据，避免递归误差累积）
        all_predictions = []
        # 使用原始数据，不要修改
        original_data = last_data.copy()

        # 数据可能是倒序（最新在前），确保取到最新数据的时间戳
        # 如果最后一个元素的 timestamp < 第一个元素的 timestamp，说明是倒序
        last_item = last_data[-1]
        first_item = last_data[0]
        if hasattr(first_item.get('timestamp'), '__lt__'):
            # 比较两个 timestamp
            try:
                first_ts = parse_timestamp_to_utc(first_item.get('timestamp'))
                last_ts_check = parse_timestamp_to_utc(last_item.get('timestamp'))
                if first_ts > last_ts_check:
                    # 数据是倒序的，[0] 是最新的
                    last_ts = first_ts
                else:
                    # 数据是正序的，[-1] 是最新的
                    last_ts = last_ts_check
            except:
                last_ts = parse_timestamp_to_utc(last_item.get('timestamp'))
        else:
            last_ts = parse_timestamp_to_utc(last_item.get('timestamp'))

        for i in range(n_periods):
            next_ts = last_ts + timedelta(minutes=5 * (i + 1))
            period = self._get_period(next_ts.hour)

            # 根据位置选择策略
            strategy = self._select_strategy_for_range(data_count, i + 1, n_periods)

            # 执行预测
            if strategy == 'default':
                pred_flow = self._predict_default(target_id, next_ts)
                predictions_dict = {
                    'timestamp': next_ts.isoformat(),
                    'predicted_flow': pred_flow,
                    'intersection_id': target_id,
                    'congestion_level': min(1.0, pred_flow / 200),
                    'is_default': True,
                    'prediction_type': 'default',
                    'period': period,
                }
            else:
                # 使用原始历史数据预测下一个值（不使用之前的预测值）
                if strategy == 'simple_exponential':
                    # 指数平滑的多步预测
                    flows = [d.get('total_count', 0) for d in original_data]
                    pred_flow = self._get_stable_exponential_prediction(flows, period)
                elif strategy == 'holt_winters':
                    flows = [d.get('total_count', 0) for d in original_data]
                    pred_flow = self._get_holt_multi_step_prediction(flows, i + 1, period)
                else:  # ml_histgb
                    pred_flow = self._single_step_ml(original_data, target_id, next_ts)

                predictions_dict = {
                    'timestamp': next_ts.isoformat(),
                    'predicted_flow': int(pred_flow),
                    'intersection_id': target_id,
                    'congestion_level': min(1.0, pred_flow / 200),
                    'is_default': False,
                    'prediction_type': strategy,
                    'period': period,
                }

            all_predictions.append(predictions_dict)

        # 统计各策略使用情况
        strategy_counts = {}
        for p in all_predictions:
            stype = p['prediction_type']
            strategy_counts[stype] = strategy_counts.get(stype, 0) + 1

        logger.info(f"[Predictor] 策略使用统计: {strategy_counts}")

        return all_predictions

    def _single_step_exponential(self, data_list: List[Dict]) -> float:
        """单步指数平滑预测"""
        flows = [d.get('total_count', 0) for d in data_list]
        alpha = self.SIMPLE_ALPHA

        if len(flows) < 2:
            return flows[-1] if flows else 50

        # 简单指数平滑
        level = flows[-1]
        for f in flows[:-1]:
            level = alpha * f + (1 - alpha) * level

        return max(0, min(500, level))

    def _get_stable_exponential_prediction(self, flows: List[float], period: int) -> float:
        """
        指数平滑的多步预测

        指数平滑的稳态值会收敛到某个水平值，多步预测都接近这个值
        """
        if len(flows) < 2:
            return flows[-1] if flows else 50

        alpha = self.SIMPLE_ALPHA
        level = flows[-1]
        for f in flows[:-1]:
            level = alpha * f + (1 - alpha) * level

        # 时段均值锚定
        period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
        weight = min(0.6, len(flows) / 50)
        pred = period_avg * (1 - weight) + level * weight

        # 添加小量随机波动
        import random
        noise = 1 + (random.random() - 0.5) * 0.08
        pred = pred * noise

        return max(10, min(500, pred))

    def _single_step_holt(
        self, data_list: List[Dict], intersection_id: str, next_ts: datetime = None
    ) -> float:
        """
        单步 Holt 双指数平滑预测
        """
        flows = [d.get('total_count', 0) for d in data_list]
        n = len(flows)

        if n < 3:
            return np.mean(flows) if flows else 50

        alpha = self.HOLT_ALPHA
        beta = self.HOLT_BETA

        # 只使用最近 12 个数据点计算趋势
        n_use = min(12, n)
        recent_flows = flows[-n_use:]

        # 初始化：使用最近数据的线性回归计算水平和趋势
        x = np.arange(n_use)
        x_mean = np.mean(x)
        y_mean = np.mean(recent_flows)
        slope = np.sum((x - x_mean) * (recent_flows - y_mean)) / (np.sum((x - x_mean) ** 2) + 1e-6)
        slope = max(-10, min(10, slope))

        level = recent_flows[-1]
        trend = slope

        # 递推到最新状态
        for f in flows:
            old_level = level
            level = alpha * f + (1 - alpha) * (level + trend)
            trend = beta * (level - old_level) + (1 - beta) * trend

        # 预测下一步
        pred = level + trend

        # 时段锚定：预测值受时段基准值约束
        recent_avg = np.mean(recent_flows)
        if recent_avg > 0:
            deviation_ratio = abs(pred - recent_avg) / recent_avg
            if deviation_ratio > 0.5:
                pred = recent_avg * 0.7 + pred * 0.3

        # 时段均值锚定：对于远期预测，融合时段均值
        if next_ts:
            period = self._get_period(next_ts.hour)
            period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
            # 根据数据充足程度决定融合比例
            weight = min(0.8, n / 100)
            pred = period_avg * (1 - weight) + pred * weight

        return max(10, min(500, pred))

    def _get_holt_multi_step_prediction(self, flows: List[float], step: int, period: int) -> float:
        """
        Holt 双指数平滑多步预测

        多步预测时，趋势会线性外推，需要衰减以避免极端值
        """
        n = len(flows)
        if n < 3:
            return np.mean(flows) if flows else 50

        alpha = self.HOLT_ALPHA
        beta = self.HOLT_BETA

        n_use = min(12, n)
        recent_flows = flows[-n_use:]

        # 计算趋势
        x = np.arange(n_use)
        x_mean = np.mean(x)
        y_mean = np.mean(recent_flows)
        slope = np.sum((x - x_mean) * (recent_flows - y_mean)) / (np.sum((x - x_mean) ** 2) + 1e-6)
        slope = max(-10, min(10, slope))

        # 初始化水平和趋势
        level = recent_flows[-1]
        trend = slope

        # 递推到最新状态
        for f in flows:
            old_level = level
            level = alpha * f + (1 - alpha) * (level + trend)
            trend = beta * (level - old_level) + (1 - beta) * trend

        # 多步预测：趋势衰减（避免远期预测过于极端）
        trend_decay = 0.7 ** (step - 1)  # 趋势每步衰减30%
        pred = level + trend * step * trend_decay

        # 时段锚定
        period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
        recent_avg = np.mean(recent_flows)
        if recent_avg > 0:
            deviation_ratio = abs(pred - recent_avg) / recent_avg
            if deviation_ratio > 0.5:
                pred = recent_avg * 0.7 + pred * 0.3

        # 与时段均值融合
        weight = min(0.7, n / 100)
        pred = period_avg * (1 - weight) + pred * weight

        # 添加合理的随机波动（±5%），使预测曲线更自然
        import random
        noise = 1 + (random.random() - 0.5) * 0.1
        pred = pred * noise

        return max(10, min(500, pred))

    def _single_step_ml(
        self, data_list: List[Dict], intersection_id: str, next_ts: datetime = None
    ) -> float:
        """
        单步 ML 预测

        使用预训练的模型（由调度器训练，从 Redis 加载）
        如果没有预训练模型，回退到 Holt-Winters
        """
        # 检查是否有预训练模型
        model = None
        if intersection_id and intersection_id in self.private_models:
            model = self.private_models[intersection_id]
        elif self.global_is_trained:
            model = self.global_model

        # 没有预训练模型，回退到 Holt-Winters
        if model is None:
            logger.debug(f"[ML] 路口 {intersection_id} 无预训练模型，回退到 Holt-Winters")
            # 从 data_list 推断 next_ts
            if next_ts is None:
                last_ts = parse_timestamp_to_utc(data_list[-1].get('timestamp'))
                next_ts = last_ts + timedelta(minutes=5)
            return self._single_step_holt(data_list, intersection_id, next_ts)

        # 使用预训练模型
        try:
            # 构建预测特征
            last_ts = parse_timestamp_to_utc(data_list[-1].get('timestamp'))

            # 使用传入的 next_ts 或推断
            if next_ts is None:
                next_ts = last_ts + timedelta(minutes=5)

            features = {
                **self._extract_time_features(next_ts),
                **self._build_features(data_list, len(data_list) - 1, intersection_id)
            }
            X_pred = np.array([[features[col] for col in self.FEATURE_COLUMNS]])

            raw_pred = model.predict(X_pred)[0]

            # 约束到合理范围
            period = self._get_period(next_ts.hour)
            period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
            pred = max(period_avg * 0.2, min(period_avg * 3, raw_pred))

            return max(10, min(500, pred))
        except Exception as e:
            logger.warning(f"[ML] 预测失败: {e}，回退到 Holt-Winters")
            return self._single_step_holt(data_list, intersection_id, next_ts)

    def _predict_by_default(
        self, last_data: List[Dict], n_periods: int, intersection_id: str
    ) -> List[Dict]:
        """时段均值预测（冷启动）"""
        predictions = []
        last_ts = parse_timestamp_to_utc(last_data[-1].get('timestamp'))

        for i in range(n_periods):
            next_ts = last_ts + timedelta(minutes=5 * (i + 1))
            period = self._get_period(next_ts.hour)
            pred_flow = self._predict_default(intersection_id, next_ts)

            predictions.append({
                'timestamp': next_ts.isoformat(),
                'predicted_flow': pred_flow,
                'intersection_id': intersection_id,
                'congestion_level': min(1.0, pred_flow / 200),
                'is_default': True,
                'prediction_type': 'default',
                'period': period,
            })

        return predictions

    def get_default_prediction(
        self, intersection_id: str, timestamp: datetime = None
    ) -> List[Dict]:
        """获取默认预测（基于时间规律）"""
        if timestamp is None:
            timestamp = beijing_now()

        predictions = []
        for i in range(6):
            pred_time = timestamp + timedelta(minutes=5 * i)
            period = self._get_period(pred_time.hour)
            base_flow = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)

            predictions.append({
                'timestamp': pred_time.isoformat(),
                'predicted_flow': base_flow,
                'intersection_id': intersection_id,
                'congestion_level': min(1.0, base_flow / 200),
                'is_default': True,
                'prediction_type': 'default',
                'period': period
            })

        return predictions

    async def train_intersection(
        self, historical_data: List[Dict], intersection_id: str
    ) -> Dict:
        """训练路口模型（根据数据量选择策略）"""
        from sklearn.ensemble import HistGradientBoostingRegressor

        filtered = [d for d in historical_data if d.get('intersection_id') == intersection_id]
        data_count = len(filtered)

        if data_count > 0:
            flows = [d.get('total_count', 0) for d in filtered]
            self.intersection_stats[intersection_id] = {
                'data_count': data_count,
                'avg_flow': float(np.mean(flows)) if flows else 0,
                'max_flow': float(max(flows)) if flows else 0,
            }

        model_type = 'none'
        model_trained = False

        # 根据数据量选择训练策略
        if data_count >= self.THRESHOLD_TREND:
            # 数据充足，训练 ML 模型
            model_type = 'ml'
            try:
                X, y = self.prepare_training_data(filtered, intersection_id)
                if len(X) >= 10:
                    model = HistGradientBoostingRegressor(**self.ML_PARAMS)
                    model.fit(X, y)
                    self.private_models[intersection_id] = model
                    self.private_is_trained[intersection_id] = True
                    model_trained = True
                    logger.info(f"[Train] 路口 {intersection_id} ML 模型训练完成，样本数: {len(y)}")

                    # 保存到 Redis
                    try:
                        from app.services.redis_model_store import redis_model_store
                        await redis_model_store.save_private_model(
                            intersection_id, model,
                            {
                                'stats': self.intersection_stats.get(intersection_id, {}),
                                'model_version': self.MODEL_VERSION,
                                'feature_version': self.FEATURE_VERSION,
                                'feature_columns': self.FEATURE_COLUMNS,
                                'trained_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
                            }
                        )
                        logger.info(f"[Train] 路口 {intersection_id} 模型已保存到 Redis")
                    except Exception as e:
                        logger.warning(f"[Train] 保存模型到 Redis 失败: {e}")
                else:
                    logger.warning(f"[Train] 路口 {intersection_id} 有效样本不足({len(X)}条)，回退到 Holt-Winters")
                    model_type = 'holt_winters'
            except Exception as e:
                logger.warning(f"[Train] 路口 {intersection_id} ML 模型训练失败: {e}，回退到 Holt-Winters")
                model_type = 'holt_winters'
        elif data_count >= self.THRESHOLD_SIMPLE:
            model_type = 'holt_winters'
        elif data_count >= self.THRESHOLD_DEFAULT:
            model_type = 'simple_exponential'

        return {
            'intersection_id': intersection_id,
            'model_type': model_type,
            'data_count': data_count,
            'message': f'训练完成，使用 {model_type} 模型' + ('（已保存）' if model_trained else ''),
            'prediction_strategy': self._get_strategy_name(data_count),
            'model_trained': model_trained,
        }

    def _get_strategy_name(self, data_count: int) -> str:
        """获取策略名称"""
        if data_count < self.THRESHOLD_DEFAULT:
            return 'default'
        elif data_count < self.THRESHOLD_SIMPLE:
            return 'simple_exponential_smoothing'
        elif data_count < self.THRESHOLD_TREND:
            return 'holt_winters'
        else:
            return 'ml_histgradientboosting'

    def prepare_training_data(
        self, data_list: List[Dict], intersection_id: str = None
    ) -> tuple:
        """
        准备训练数据

        Args:
            data_list: 历史数据列表
            intersection_id: 路口ID（可选，用于过滤）

        Returns:
            X: 特征矩阵
            y: 目标变量
        """
        # 过滤数据
        if intersection_id:
            data_list = [d for d in data_list if d.get('intersection_id') == intersection_id]

        # 构建样本
        X_list, y_list = [], []
        for idx in range(len(data_list) - 1):
            ts = parse_timestamp_to_utc(data_list[idx].get('timestamp'))

            features = {
                **self._extract_time_features(ts),
                **self._build_features(data_list, idx)
            }
            X_list.append([features[col] for col in self.FEATURE_COLUMNS])
            y_list.append(data_list[idx + 1].get('total_count', 0))

        return np.array(X_list), np.array(y_list)

    async def train(self, X: np.ndarray, y: np.ndarray) -> Dict:
        """
        训练全局模型

        Args:
            X: 特征矩阵
            y: 目标变量

        Returns:
            训练结果
        """
        from sklearn.ensemble import HistGradientBoostingRegressor

        try:
            # 使用 HistGradientBoosting（轻量级，适合小数据集）
            self.global_model = HistGradientBoostingRegressor(
                learning_rate=0.05,
                max_iter=200,
                max_depth=6,
                min_samples_leaf=10,
                random_state=42
            )
            self.global_model.fit(X, y)
            self.global_is_trained = True
            self._redis_store_initialized = True  # 标记已初始化

            logger.info(f"全局模型训练完成，样本数: {len(y)}")

            return {
                'success': True,
                'message': '全局模型训练完成',
                'sample_count': len(y),
            }
        except Exception as e:
            logger.error(f"全局模型训练失败: {e}")
            return {
                'success': False,
                'message': f'训练失败: {str(e)}',
            }

    def get_model_status(self, intersection_id: str = None) -> Dict:
        """获取模型状态"""
        status = {
            'global_trained': self.global_is_trained,
            'private_models_count': len(self.private_models),
            'intersection_stats': self.intersection_stats.copy(),
            'private_models': list(self.private_models.keys()),
            'model_version': self.MODEL_VERSION,
            'feature_version': self.FEATURE_VERSION,
            'strategy_thresholds': {
                'default': self.THRESHOLD_DEFAULT,
                'simple_exponential': self.THRESHOLD_SIMPLE,
                'holt_winters': self.THRESHOLD_TREND,
                'ml': self.THRESHOLD_TREND,
            },
            'version_mismatch': self._model_version_mismatch,
        }

        if intersection_id:
            status['intersection_id'] = intersection_id
            status['has_private_model'] = intersection_id in self.private_models
            status['intersection_data'] = self.intersection_stats.get(intersection_id, {})

        return status


class AlertGenerator:
    """预警生成器"""

    # 高峰时段定义
    PEAK_HOURS = {
        'morning': list(range(7, 10)),  # 早高峰 7-9点
        'evening': list(range(17, 20))   # 晚高峰 17-19点
    }

    # 疏导建议模板
    SUGGESTIONS = {
        'morning_peak': [
            '延长东西向绿灯 15 秒',
            '引导车辆绕行 R003 → R007',
            '启用可变车道增加进口道'
        ],
        'evening_peak': [
            '延长南北向绿灯 20 秒',
            '发布绕行提示信息',
            '协调相邻路口信号配时'
        ],
        'accident': [
            '通知交警处理',
            '开启事故路段应急车道',
            '发布路况提示'
        ],
        'severe_congestion': [
            '启动区域信号协调控制',
            '发布诱导信息分流',
            '通知应急响应队伍'
        ]
    }

    @staticmethod
    def get_peak_type(hour: int) -> str:
        """获取高峰类型"""
        if hour in AlertGenerator.PEAK_HOURS['morning']:
            return 'morning_peak'
        elif hour in AlertGenerator.PEAK_HOURS['evening']:
            return 'evening_peak'
        return 'normal'

    @staticmethod
    def estimate_dissipation_time(
        congestion_level: float,
        historical_avg: float,
        current_hour: int
    ) -> int:
        """估计拥堵消散时间（分钟）"""
        if congestion_level < 0.6:
            return 0

        # 基于拥堵程度估计
        base_time = {
            0.6: 15,
            0.7: 25,
            0.8: 40,
            0.9: 60,
            1.0: 90
        }

        level_key = min(1.0, max(0.6, round(congestion_level * 10) / 10))
        est_time = base_time.get(level_key, 30)

        # 高峰时段增加消散时间
        peak_type = AlertGenerator.get_peak_type(current_hour)
        if peak_type != 'normal':
            est_time = int(est_time * 1.5)

        return est_time

    @staticmethod
    def analyze_root_cause(
        congestion_level: float,
        historical_avg: float,
        current_hour: int
    ) -> Dict[str, Any]:
        """分析拥堵根因"""
        peak_type = AlertGenerator.get_peak_type(current_hour)

        # 计算当前流量与历史均值的偏差
        deviation = (congestion_level - historical_avg) / historical_avg if historical_avg > 0 else 0

        causes = []

        # 时段性原因
        if peak_type == 'morning_peak':
            causes.append({
                'type': 'time_period',
                'reason': '早高峰通勤流量叠加',
                'weight': 0.6
            })
        elif peak_type == 'evening_peak':
            causes.append({
                'type': 'time_period',
                'reason': '晚高峰下班流量叠加',
                'weight': 0.6
            })

        # 流量异常原因
        if deviation > 0.3:
            causes.append({
                'type': 'flow_anomaly',
                'reason': '车流量异常增高',
                'weight': 0.8
            })

        # 高拥堵原因
        if congestion_level >= 0.8:
            causes.append({
                'type': 'severe_congestion',
                'reason': '已达到严重拥堵阈值',
                'weight': 0.9
            })

        return {
            'primary_cause': causes[0]['reason'] if causes else '常规交通流',
            'causes': causes,
            'severity': 'high' if congestion_level >= 0.8 else 'medium'
        }

    @staticmethod
    def generate_suggestions(
        congestion_level: float,
        current_hour: int,
        root_cause: Dict[str, Any]
    ) -> List[Dict]:
        """生成疏导建议"""
        peak_type = AlertGenerator.get_peak_type(current_hour)
        suggestions = []

        # 根据高峰类型选择建议
        if peak_type in ['morning_peak', 'evening_peak']:
            base_suggestions = AlertGenerator.SUGGESTIONS.get(peak_type, [])
        elif congestion_level >= 0.8:
            base_suggestions = AlertGenerator.SUGGESTIONS.get('severe_congestion', [])
        else:
            base_suggestions = ['优化信号配时', '加强路况监控']

        for i, suggestion in enumerate(base_suggestions[:3], 1):
            suggestions.append({
                'order': i,
                'action': suggestion,
                'priority': 'high' if i <= 2 else 'normal'
            })

        return suggestions

    @staticmethod
    def generate_alerts(
        predictions: List[Dict], historical_avg: float, include_default: bool = False
    ) -> List[Dict]:
        """生成预警"""
        alerts = []
        for pred in predictions:
            if pred.get('is_default') and not include_default:
                continue

            flow = pred.get('predicted_flow', 0)
            congestion = pred.get('congestion_level', 0)

            if congestion >= 0.8:
                alerts.append({
                    'type': 'severe_congestion', 'level': 'critical',
                    'message': f"严重拥堵: {flow}辆/5分钟", **pred
                })
            elif congestion >= 0.6:
                alerts.append({
                    'type': 'congestion_warning', 'level': 'warning',
                    'message': f"拥堵预警: {flow}辆/5分钟", **pred
                })

        return alerts

    @staticmethod
    def generate_enhanced_alerts(
        predictions: List[Dict],
        historical_avg: float = 0.5,
        include_default: bool = False
    ) -> List[Dict]:
        """生成增强预警（包含消散时间、根因、建议）"""
        alerts = AlertGenerator.generate_alerts(predictions, historical_avg, include_default)

        for alert in alerts:
            timestamp = alert.get('timestamp')
            current_hour = 12  # 默认值

            if timestamp:
                try:
                    dt = parse_timestamp_to_utc(timestamp)
                    current_hour = dt.hour
                except:
                    pass

            congestion = alert.get('congestion_level', 0)

            # 添加预计消散时间
            alert['estimated_dissipation_time'] = AlertGenerator.estimate_dissipation_time(
                congestion, historical_avg, current_hour
            )

            # 添加根因分析
            alert['root_cause'] = AlertGenerator.analyze_root_cause(
                congestion, historical_avg, current_hour
            )

            # 添加疏导建议
            alert['suggestions'] = AlertGenerator.generate_suggestions(
                congestion, current_hour, alert['root_cause']
            )

        return alerts


# 全局实例
traffic_predictor = HybridTrafficPredictor()
alert_generator = AlertGenerator()
