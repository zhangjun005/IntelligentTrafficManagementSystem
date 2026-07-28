"""
⚠️ [LEGACY] 车流预测服务 - LightGBM v2

本模块已迁移到 app/services/_legacy/prediction_lightgbm.py，
仅保留用于历史回溯和回退。所有运行时路径已切到 v3 (prediction_hybrid.HybridTrafficPredictor)。

迁移时间: 2026-07-20 (阶段 3 子任务 B)
清理计划: 阶段 4 完成后删除

不要在新代码中使用本模块的类 — 会触发 DeprecationWarning 并在阶段 4 后 ImportError。
"""
import warnings

warnings.warn(
    "app.services.prediction (LightGBM v2) is deprecated, use app.services.prediction_hybrid.HybridTrafficPredictor",
    DeprecationWarning,
    stacklevel=2,
)

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import numpy as np

# 数据补全模块
from app.services.flow_data_gap_filler import flow_data_gap_filler

# 修复 scikit-learn 1.8.0 与旧代码的兼容性问题
# force_all_finite 参数在 scikit-learn 1.2+ 中被移除
# 这个补丁必须在任何 sklearn 相关模块加载之前执行
try:
    import sklearn.utils
    import sklearn.utils.validation
    
    # 补丁 check_array
    _original_check_array = sklearn.utils.check_array
    def _patched_check_array(array, *args, **kwargs):
        kwargs.pop('force_all_finite', None)
        return _original_check_array(array, *args, **kwargs)
    sklearn.utils.check_array = _patched_check_array
    sklearn.utils.validation.check_array = _patched_check_array
    
    # 补丁 check_X_y
    _original_check_X_y = sklearn.utils.check_X_y
    def _patched_check_X_y(*args, **kwargs):
        kwargs.pop('force_all_finite', None)
        return _original_check_X_y(*args, **kwargs)
    sklearn.utils.check_X_y = _patched_check_X_y
    sklearn.utils.validation.check_X_y = _patched_check_X_y
    
    # 修补 lightgbm/sklearn.py 中的内部引用
    try:
        import lightgbm.sklearn
        if hasattr(lightgbm.sklearn, '_LGBMCheckXY'):
            _original_lgbm_check_xy = lightgbm.sklearn._LGBMCheckXY
            def _patched_lgbm_check_xy(*args, **kwargs):
                kwargs.pop('force_all_finite', None)
                return _original_lgbm_check_xy(*args, **kwargs)
            lightgbm.sklearn._LGBMCheckXY = _patched_lgbm_check_xy
    except (ImportError, AttributeError):
        pass
except ImportError:
    pass

logger = logging.getLogger(__name__)


# beijing_now() 已迁移至 app.utils.time（统一时间入口）
# 历史保留位置: app/services/prediction.py:54（已删除 2026-07-20）

# 集中常量 (2026-07-20)
from app.constants.traffic import DEFAULT_FLOW_BY_PERIOD as SHARED_DEFAULT_FLOW_BY_PERIOD


class TrafficPredictor:
    """LightGBM 车流预测器"""

    # 只使用日内时间特征（小时、分钟）和星期几，不使用年月日
    FEATURE_COLUMNS = [
        # 时间循环编码（sin/cos 表示周期性，比单独用 hour 更好）
        'hour_sin', 'hour_cos',
        'minute_sin', 'minute_cos',
        'day_of_week_sin', 'day_of_week_cos',
        # 周期标签（直接告诉模型时段）
        'is_weekend',
        'is_peak_morning', 'is_peak_evening', 'is_peak_noon', 'is_peak_night',
        # 滞后特征
        'flow_lag_1', 'flow_lag_2', 'flow_lag_3', 'flow_lag_6', 'flow_lag_12',
        'speed_lag_1', 'speed_lag_2', 'speed_lag_3',
        # 移动平均
        'flow_ma_3', 'flow_ma_6', 'flow_ma_12',
        'speed_ma_3', 'speed_ma_6',
        # 拥堵滞后
        'congestion_lag_1', 'congestion_lag_2',
        # 趋势特征（增量变化）
        'flow_diff_1', 'flow_diff_2',
        # 同期特征（上周同时段）
        'flow_same_hour_last_week',
    ]

    # 时间段默认流量（无数据时的默认值，单位：辆/5分钟）
    # 时段默认流量（单位：辆/5分钟）— 从 constants 统一读取 (2026-07-20)
    DEFAULT_FLOW_BY_PERIOD = SHARED_DEFAULT_FLOW_BY_PERIOD


    # 独立模型阈值：少于这个数量使用全局模型
    MIN_DATA_FOR_PRIVATE_MODEL = 50

    # 模型版本号：特征列变更时需要更新，强制重新训练
    MODEL_VERSION = "2.0"
    FEATURE_VERSION = "2.0"

    def __init__(self):
        self.private_models: Dict[str, any] = {}  # 每个路口的独立模型
        self.global_model: Optional[any] = None
        self.global_is_trained: bool = False
        self.private_is_trained: Dict[str, bool] = {}
        self.intersection_stats: Dict[str, Dict] = {}  # 路口统计信息
        self._redis_store_initialized = False
        self._model_version_mismatch: bool = False  # 标记版本不匹配

    async def _ensure_redis_initialized(self):
        """确保从 Redis 加载模型"""
        if self._redis_store_initialized:
            return
        try:
            from app.services.redis_model_store import redis_model_store
            
            # 加载全局模型
            model, meta = await redis_model_store.load_global_model()
            if model:
                # 校验版本
                saved_version = meta.get('feature_version', '0.0') if meta else '0.0'
                if saved_version != self.FEATURE_VERSION:
                    logger.warning(
                        f"全局模型版本不匹配: 当前={self.FEATURE_VERSION}, 已保存={saved_version}，将跳过加载"
                    )
                    self._model_version_mismatch = True
                else:
                    self.global_model = model
                    self.global_is_trained = True
                    logger.info(f"从 Redis 加载全局模型成功 (v{meta.get('trained_at', 'unknown')})")
            
            # 加载所有私有模型
            private_models = await redis_model_store.load_all_private_models()
            for iid, (model, meta) in private_models.items():
                # 校验版本
                saved_version = meta.get('feature_version', '0.0') if meta else '0.0'
                if saved_version != self.FEATURE_VERSION:
                    logger.warning(
                        f"路口 {iid} 私有模型版本不匹配: 当前={self.FEATURE_VERSION}, 已保存={saved_version}，将跳过"
                    )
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
        """
        提取时间特征（只使用日内时间，不使用年月日）
        使用 sin/cos 编码表示周期性，让模型理解时间循环
        """
        hour = timestamp.hour
        minute = timestamp.minute
        day_of_week = timestamp.weekday()

        # 时间循环编码（保留周期性信息）
        # 24小时周期：hour_sin/cos
        hour_sin = np.sin(2 * np.pi * hour / 24)
        hour_cos = np.cos(2 * np.pi * hour / 24)

        # 分钟循环编码（60分钟周期）
        minute_sin = np.sin(2 * np.pi * minute / 60)
        minute_cos = np.cos(2 * np.pi * minute / 60)

        # 星期循环编码（7天周期）
        dow_sin = np.sin(2 * np.pi * day_of_week / 7)
        dow_cos = np.cos(2 * np.pi * day_of_week / 7)

        return {
            # 时间循环编码
            'hour_sin': hour_sin,
            'hour_cos': hour_cos,
            'minute_sin': minute_sin,
            'minute_cos': minute_cos,
            'day_of_week_sin': dow_sin,
            'day_of_week_cos': dow_cos,
            # 周期标签
            'is_weekend': 1 if day_of_week >= 5 else 0,
            'is_peak_morning': 1 if 7 <= hour <= 9 else 0,
            'is_peak_evening': 1 if 17 <= hour <= 19 else 0,
            'is_peak_noon': 1 if 12 <= hour <= 13 else 0,
            'is_peak_night': 1 if (22 <= hour or hour < 6) else 0,
        }

    def _build_features(self, data_list: List[Dict], idx: int, intersection_id: str = None, same_hour_last_week: float = None) -> Dict:
        """
        构建滞后和统计特征

        Args:
            data_list: 历史数据列表
            idx: 当前索引（用于构建滞后特征）
            intersection_id: 路口ID（不再用于编码特征）
            same_hour_last_week: 上周同时段的流量（如果有）
        """
        n = len(data_list)

        # 不再使用路口哈希特征 - 所有路口共享同一套时间规律
        features = {}

        # 流量/速度滞后（1/2/3/6/12 个时间步前）
        for lag in [1, 2, 3, 6, 12]:
            if idx >= lag:
                features[f'flow_lag_{lag}'] = data_list[idx - lag].get('total_count', 0)
                if lag <= 3:  # 只对前3个lag添加速度特征
                    features[f'speed_lag_{lag}'] = data_list[idx - lag].get('avg_speed', 45)
            else:
                features[f'flow_lag_{lag}'] = 0
                if lag <= 3:
                    features[f'speed_lag_{lag}'] = 45

        # 移动平均（3/6/12 个时间步）
        for window in [3, 6, 12]:
            if idx >= window:
                flows = [data_list[i].get('total_count', 0) for i in range(idx-window, idx)]
                speeds = [data_list[i].get('avg_speed', 45) for i in range(idx-window, idx)]
                features[f'flow_ma_{window}'] = np.mean(flows)
                if window <= 6:
                    features[f'speed_ma_{window}'] = np.mean(speeds)
            else:
                flows = [data_list[i].get('total_count', 0) for i in range(max(0, idx-window), idx)] if idx > 0 else []
                features[f'flow_ma_{window}'] = np.mean(flows) if flows else 0
                if window <= 6:
                    speeds = [data_list[i].get('avg_speed', 45) for i in range(max(0, idx-window), idx)] if idx > 0 else []
                    features[f'speed_ma_{window}'] = np.mean(speeds) if speeds else 45

        # 拥堵滞后
        for lag in [1, 2]:
            if idx >= lag:
                features[f'congestion_lag_{lag}'] = data_list[idx - lag].get('congestion_level', 0)
            else:
                features[f'congestion_lag_{lag}'] = 0

        # 趋势特征（增量变化）
        if idx >= 1:
            features['flow_diff_1'] = data_list[idx].get('total_count', 0) - data_list[idx-1].get('total_count', 0)
        else:
            features['flow_diff_1'] = 0

        if idx >= 2:
            features['flow_diff_2'] = data_list[idx-1].get('total_count', 0) - data_list[idx-2].get('total_count', 0)
        else:
            features['flow_diff_2'] = 0

        # 同期特征（上周同时段）
        features['flow_same_hour_last_week'] = same_hour_last_week if same_hour_last_week is not None else 0

        return features

    def clamp_prediction(
        self,
        pred_flow: float,
        historical_avg: float,
        period: str,
        recent_trend: float = 0,
        intersection_id: str = None
    ) -> int:
        """
        约束预测值在合理范围内
        
        Args:
            pred_flow: 模型预测的原始值
            historical_avg: 历史平均流量
            period: 当前时间段
            recent_trend: 最近趋势（1表示上升，-1表示下降，0表示平稳）
            intersection_id: 路口ID
            
        Returns:
            约束后的流量值（整数）
        """
        # 基础约束：非负
        pred_flow = max(0, pred_flow)
        
        # 绝对最大值约束（每5分钟不超过500辆）
        MAX_FLOW_PER_INTERVAL = 500
        pred_flow = min(MAX_FLOW_PER_INTERVAL, pred_flow)
        
        # 时段基准流量
        period_avg = self.DEFAULT_FLOW_BY_PERIOD.get(period, 50)
        
        # 使用趋势调整：如果趋势明显，顺应趋势但不完全跟随
        if abs(recent_trend) > 0.3 and historical_avg > 10:
            trend_adjustment = 1 + (recent_trend * 0.15)  # 最多调整15%
            pred_flow *= trend_adjustment
        
        # 时段合理性约束：不做过度限制，仅限制极端值
        # 不超过时段均值的3倍（防止极端异常）
        if pred_flow > period_avg * 3:
            pred_flow = period_avg * 3
        
        # 不低于时段均值的20%（防止过低）
        min_flow = max(5, period_avg * 0.2)
        pred_flow = max(min_flow, pred_flow)
        
        # 模型预测与历史均值融合（平滑处理）
        # 80% 模型预测 + 20% 历史均值，让预测贴近实际但保留变化
        if historical_avg > 5:
            pred_flow = pred_flow * 0.8 + historical_avg * 0.2
        
        return int(pred_flow)

    def _aggregate_to_interval(self, data_list: List[Dict], interval_minutes: int = 5) -> List[Dict]:
        """
        将不规则数据聚合到固定时间间隔
        以5分钟为窗口聚合数据，计算每窗口的平均值
        """
        if len(data_list) < 2:
            return data_list
        
        # 按时间排序
        sorted_data = sorted(data_list, key=lambda x: x.get('timestamp', ''))
        
        # 找到起始时间，对齐到 interval_minutes 边界
        first_ts = sorted_data[0].get('timestamp')
        if isinstance(first_ts, str):
            first_ts = datetime.fromisoformat(first_ts.replace('Z', '+00:00'))
        
        # 对齐到窗口边界
        aligned_start = first_ts.replace(
            minute=(first_ts.minute // interval_minutes) * interval_minutes,
            second=0, microsecond=0
        )
        
        # 聚合
        buckets = {}
        for d in sorted_data:
            ts = d.get('timestamp')
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts.replace('Z', '+00:00'))
            
            # 计算所属窗口
            delta = ts - aligned_start
            bucket_idx = int(delta.total_seconds() // (interval_minutes * 60))
            bucket_ts = aligned_start + timedelta(minutes=interval_minutes * bucket_idx)
            
            if bucket_ts not in buckets:
                buckets[bucket_ts] = {
                    'timestamp': bucket_ts,
                    'intersection_id': d.get('intersection_id'),
                    'total_count': [],
                    'avg_speed': [],
                    'congestion_level': [],
                }
            
            buckets[bucket_ts]['total_count'].append(d.get('total_count', 0))
            buckets[bucket_ts]['avg_speed'].append(d.get('avg_speed', 45))
            buckets[bucket_ts]['congestion_level'].append(d.get('congestion_level', 0))
        
        # 计算平均值
        result = []
        for ts in sorted(buckets.keys()):
            b = buckets[ts]
            result.append({
                'timestamp': ts,
                'intersection_id': b['intersection_id'],
                'total_count': np.mean(b['total_count']) if b['total_count'] else 0,
                'avg_speed': np.mean(b['avg_speed']) if b['avg_speed'] else 45,
                'congestion_level': np.mean(b['congestion_level']) if b['congestion_level'] else 0,
            })
        
        return result

    def prepare_training_data(
        self, historical_data: List[Dict], intersection_id: str = None
    ) -> Tuple[np.ndarray, np.ndarray]:
        """准备训练数据（先聚合到5分钟间隔）"""
        if intersection_id:
            filtered = [d for d in historical_data if d.get('intersection_id') == intersection_id]
        else:
            filtered = historical_data

        # 聚合数据到5分钟间隔，使lag特征有意义
        filtered = self._aggregate_to_interval(filtered, interval_minutes=5)
        filtered.sort(key=lambda x: x.get('timestamp', ''))
        
        # 如果聚合后数据不足10条但原始数据充足，使用原始数据（lag特征可能不准确但可以训练）
        if len(filtered) < 10 and len(historical_data) >= 10:
            logger.warning(f"聚合后数据不足({len(filtered)}条)，使用原始数据训练")
            if intersection_id:
                filtered = [d for d in historical_data if d.get('intersection_id') == intersection_id]
            else:
                filtered = historical_data
            filtered.sort(key=lambda x: x.get('timestamp', ''))

        if len(filtered) < 10:
            raise ValueError(f"数据不足，至少需要10条，当前{len(filtered)}条")

        if len(filtered) < 10:
            raise ValueError(f"数据不足，至少需要10条，当前{len(filtered)}条")

        X_list, y_list = [], []
        for idx in range(len(filtered) - 1):
            ts = filtered[idx].get('timestamp')
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts.replace('Z', '+00:00'))

            # 查找上周同时段数据
            same_hour_last_week = None
            last_week_ts = ts - timedelta(days=7)
            for i, d in enumerate(filtered):
                d_ts = d.get('timestamp')
                if isinstance(d_ts, str):
                    d_ts = datetime.fromisoformat(d_ts.replace('Z', '+00:00'))
                if d_ts and abs((d_ts - last_week_ts).total_seconds()) < 300:  # 5分钟误差内
                    same_hour_last_week = d.get('total_count', 0)
                    break

            features = {
                **self._extract_time_features(ts),
                **self._build_features(filtered, idx, filtered[idx].get('intersection_id'), same_hour_last_week)
            }
            X_list.append([features[col] for col in self.FEATURE_COLUMNS])
            y_list.append(filtered[idx + 1].get('total_count', 0))

        return np.array(X_list), np.array(y_list)

    async def train(self, X: np.ndarray, y: np.ndarray, intersection_id: str = None):
        """训练模型"""
        import lightgbm as lgb
        
        # 修复 scikit-learn 1.8.0 与 lightgbm 的兼容性问题
        # lightgbm/sklearn.py 中的 _LGBMCheckXY 使用了已移除的 force_all_finite 参数
        try:
            import lightgbm.sklearn
            _original_check_xy = lightgbm.sklearn._LGBMCheckXY
            def _patched_check_xy(*args, **kwargs):
                kwargs.pop('force_all_finite', None)
                return _original_check_xy(*args, **kwargs)
            lightgbm.sklearn._LGBMCheckXY = _patched_check_xy
        except (ImportError, AttributeError) as e:
            logger.warning(f"无法修补 lightgbm/sklearn: {e}")
        
        model = lgb.LGBMRegressor(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=6,
            num_leaves=31,
            n_jobs=-1,
            random_state=42
        )
        model.fit(X, y)

        if intersection_id:
            self.private_models[intersection_id] = model
            self.private_is_trained[intersection_id] = True
            logger.info(f"路口 {intersection_id} 独立模型训练完成")
            # 保存到 Redis（包含版本信息）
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
            except Exception as e:
                logger.warning(f"保存模型到 Redis 失败: {e}")
        else:
            self.global_model = model
            self.global_is_trained = True
            logger.info("全局模型训练完成")
            # 保存到 Redis（包含版本信息）
            try:
                from app.services.redis_model_store import redis_model_store
                await redis_model_store.save_global_model(model, {
                    'model_version': self.MODEL_VERSION,
                    'feature_version': self.FEATURE_VERSION,
                    'feature_columns': self.FEATURE_COLUMNS,
                    'trained_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
                })
            except Exception as e:
                logger.warning(f"保存模型到 Redis 失败: {e}")

    async def train_intersection(self, historical_data: List[Dict], intersection_id: str) -> Dict:
        """
        训练单个路口模型，自动选择全局或独立模型
        返回训练结果信息
        """
        filtered = [d for d in historical_data if d.get('intersection_id') == intersection_id]
        data_count = len(filtered)

        # 更新路口统计
        if data_count > 0:
            flows = [d.get('total_count', 0) for d in filtered]
            self.intersection_stats[intersection_id] = {
                'data_count': data_count,
                'avg_flow': np.mean(flows) if flows else 0,
                'max_flow': max(flows) if flows else 0,
            }

        # 数据充足，训练独立模型
        if data_count >= self.MIN_DATA_FOR_PRIVATE_MODEL:
            print(f"[Train] 数据充足({data_count}条 >= {self.MIN_DATA_FOR_PRIVATE_MODEL}条)，开始训练独立模型...", flush=True)
            logger.info(f"[Train] 数据充足({data_count}条 >= {self.MIN_DATA_FOR_PRIVATE_MODEL}条)，开始训练独立模型...")
            X, y = self.prepare_training_data(historical_data, intersection_id)
            print(f"[Train] 训练数据准备完成: X.shape={X.shape}, y.shape={y.shape}", flush=True)
            logger.info(f"[Train] 训练数据准备完成: X.shape={X.shape}, y.shape={y.shape}")
            result = await self.train(X, y, intersection_id)
            print(f"[Train] 独立模型训练完成: {result}", flush=True)
            logger.info(f"[Train] 独立模型训练完成: {result}")
            # 确认模型已加载到内存
            if intersection_id in self.private_models:
                print(f"[Train] ✅ 模型已加载到内存: {intersection_id}, 模型数量: {len(self.private_models)}", flush=True)
                logger.info(f"[Train] ✅ 模型已加载到内存: {intersection_id}, 模型数量: {len(self.private_models)}")
            else:
                print(f"[Train] ❌ 模型未加载到内存: {intersection_id}", flush=True)
                logger.error(f"[Train] ❌ 模型未加载到内存: {intersection_id}")
            return {
                'intersection_id': intersection_id,
                'model_type': 'private',
                'data_count': data_count,
                'message': '独立模型训练完成'
            }
        else:
            print(f"[Train] 数据不足({data_count}条 < {self.MIN_DATA_FOR_PRIVATE_MODEL}条)，跳过独立模型训练", flush=True)
            logger.info(f"[Train] 数据不足({data_count}条 < {self.MIN_DATA_FOR_PRIVATE_MODEL}条)，跳过独立模型训练")

        # 数据不足，训练全局模型
        global_data = historical_data  # 使用所有路口的数据
        if len(global_data) < 10:
            # 全局数据也不足
            return {
                'intersection_id': intersection_id,
                'model_type': 'none',
                'data_count': data_count,
                'message': f'路口数据不足({data_count}条)，全局数据也不足({len(global_data)}条)，无法训练模型'
            }
        
        X, y = self.prepare_training_data(global_data, None)
        await self.train(X, y, None)
        return {
            'intersection_id': intersection_id,
            'model_type': 'global',
            'data_count': data_count,
            'message': f'数据不足({data_count}条)，使用全局模型'
        }

    def predict(self, X: np.ndarray, intersection_id: str = None) -> np.ndarray:
        """使用合适的模型预测"""
        # 优先使用独立模型
        if intersection_id and intersection_id in self.private_models:
            return self.private_models[intersection_id].predict(X)
        # 其次使用全局模型
        elif self.global_is_trained:
            return self.global_model.predict(X)
        else:
            raise ValueError("没有可用的模型，请先训练")

    def get_default_prediction(self, intersection_id: str, timestamp: datetime = None) -> List[Dict]:
        """
        获取默认预测（基于时间规律，用于无数据的新路口）
        """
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
                'is_default': True,  # 标记为默认预测
                'period': period
            })

        return predictions

    def predict_similar_fallback(
        self,
        target_intersection: str,
        similar_data: List[Dict],
        similar_intersection_id: str,
        n_periods: int = 6
    ) -> List[Dict]:
        """
        使用相似路口数据预测，并调整结果
        
        特征基于相似路口的历史数据，模型也使用相似路口的模型，
        然后根据流量比例调整到目标路口。
        """
        if not similar_data or len(similar_data) < 5:
            return self.get_default_prediction(target_intersection)

        predictions = []
        current_data = similar_data.copy()

        # 计算流量调整系数
        target_stats = self.intersection_stats.get(target_intersection, {})
        similar_stats = self.intersection_stats.get(similar_intersection_id, {})

        adjustment = 1.0
        if target_stats.get('avg_flow') and similar_stats.get('avg_flow'):
            adjustment = target_stats['avg_flow'] / similar_stats['avg_flow']
            adjustment = max(0.5, min(2.0, adjustment))  # 限制在0.5-2.0范围

        for i in range(n_periods):
            ts = current_data[-1].get('timestamp')
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts.replace('Z', '+00:00'))
            next_ts = ts + timedelta(minutes=5)

            # 构建特征（数据来自相似路口，不再需要路口ID参数）
            features = {
                **self._extract_time_features(next_ts),
                **self._build_features(current_data, len(current_data) - 1, None, None)
            }
            X_pred = np.array([[features[col] for col in self.FEATURE_COLUMNS]])

            # 预测并调整
            pred_flow = max(0, self.predict(X_pred, similar_intersection_id)[0] * adjustment)

            prediction = {
                'timestamp': next_ts.isoformat(),
                'predicted_flow': int(pred_flow),
                'intersection_id': target_intersection,
                'congestion_level': min(1.0, pred_flow / 200),
                'is_similar_fallback': True,  # 标记为相似路口预测
                'based_on': similar_intersection_id,
                'adjustment': adjustment
            }
            predictions.append(prediction)

            current_data.append({
                'timestamp': next_ts,
                'total_count': pred_flow,
                'avg_speed': current_data[-1].get('avg_speed', 45),
                'congestion_level': min(1.0, pred_flow / 200)
            })

        return predictions

    async def predict_next_n_periods(
        self, last_data: List[Dict], n_periods: int = 6, intersection_id: str = None
    ) -> List[Dict]:
        """
        预测未来N个时间段
        
        P1 数据补全：在预测前自动检测并补全缺失的5分钟窗口数据，
        确保滞后特征(lag features)的计算准确性。
        """
        await self._ensure_redis_initialized()
        
        if not last_data:
            logger.warning("[Predictor] No data provided for prediction, using default")
            return self.get_default_prediction(intersection_id or 'unknown')

        # P1: 预测前数据补全
        # 检测并补全缺失的5分钟窗口
        current_data = last_data.copy()
        
        # 先尝试使用历史数据（更早的历史）用于历史同时段填充
        historical_data = None  # 可扩展：传入更长的历史数据用于同期填充
        
        # 执行数据补全
        filled_data, fill_info = flow_data_gap_filler.fill_data(
            data=current_data,
            intersection_id=intersection_id,
            historical_data=historical_data
        )
        
        # 如果有补全，更新 current_data
        if fill_info.filled_count > 0:
            logger.info(f"[Predictor] P1数据补全: 原始{len(current_data)}条, 补全{fill_info.filled_count}条, 共{len(filled_data)}条")
            logger.debug(f"[Predictor] 补全详情: {fill_info}")
            current_data = filled_data
        
        predictions = []
        target_id = intersection_id or last_data[-1].get('intersection_id', 'unknown')
        
        # 检查模型状态
        has_private = target_id in self.private_models
        has_global = self.global_is_trained
        import sys; sys.stderr.flush()
        logger.info(f"[Predictor] 模型状态检查: 路口={target_id}, 私有模型={has_private}, 全局模型={has_global}, 已加载私有模型数={len(self.private_models)}")
        import sys; sys.stderr.flush()
        
        # 计算最近记录的平均流量，用于约束预测值
        recent_flows = [d.get('total_count', 0) for d in last_data[-6:]]
        historical_avg = np.mean(recent_flows) if recent_flows else 0
        logger.info(f"[Predictor] Recent 6 avg flow: {historical_avg:.2f}, data points: {len(recent_flows)}")
        
        # 计算最近趋势（用于调整预测）
        recent_trend = 0
        if len(recent_flows) >= 3:
            # 正趋势 = 上升，负趋势 = 下降
            trend_diff = recent_flows[-1] - recent_flows[-3] if len(recent_flows) >= 3 else 0
            if historical_avg > 10:
                recent_trend = np.clip(trend_diff / historical_avg, -1, 1)  # 归一化到 [-1, 1]

        # 获取最后一个数据点的时间戳
        last_ts = current_data[-1].get('timestamp')
        if isinstance(last_ts, str):
            last_ts = datetime.fromisoformat(last_ts.replace('Z', '+00:00'))
        
        # 计算时间差，如果历史数据太旧，从当前北京时间开始
        now_beijing = beijing_now()
        time_diff = (now_beijing - last_ts).total_seconds() if last_ts else float('inf')
        
        # 如果历史数据超过10分钟，或者最后一条数据早于当前时间，使用当前时间
        if time_diff > 600 or (last_ts and last_ts < now_beijing - timedelta(minutes=5)):
            # 对齐到下一个5分钟边界
            current_ts = now_beijing.replace(second=0, microsecond=0)
            minute = current_ts.minute
            next_boundary = (minute // 5 + 1) * 5
            if next_boundary >= 60:
                current_ts = current_ts + timedelta(hours=1)
                current_ts = current_ts.replace(minute=next_boundary - 60)
            else:
                current_ts = current_ts.replace(minute=next_boundary)
            logger.info(f"[Predictor] 使用当前时间预测: {current_ts}, last_ts: {last_ts}")
        else:
            # 从最后一条数据开始，5分钟后的时间
            current_ts = last_ts + timedelta(minutes=5)
            logger.info(f"[Predictor] 从历史数据延续预测: {current_ts}, last_ts: {last_ts}")
        
        # 调试日志：输出历史数据和预测数据的时间对比
        logger.info(f"[Predictor] === 预测调试信息 ===")
        logger.info(f"[Predictor] 历史数据最后一条时间: {last_ts}")
        logger.info(f"[Predictor] 当前北京时间: {now_beijing}")
        logger.info(f"[Predictor] 时间差(秒): {time_diff:.1f}")
        logger.info(f"[Predictor] 第一个预测时间点: {current_ts}")
        logger.info(f"[Predictor] 历史数据最后6条流量: {[d.get('total_count', 0) for d in last_data[-6:]]}")
        logger.info(f"[Predictor] 历史平均流量(辆/5min): {historical_avg:.2f}")
        logger.info(f"[Predictor] 预期显示流量(辆/h): {historical_avg * 12:.2f}")

        for i in range(n_periods):
            # 使用对齐后的时间戳
            next_ts = current_ts + timedelta(minutes=5 * i)
            period = self._get_period(next_ts.hour)

            # 查找上周同时段数据（如果有）
            same_hour_last_week = None
            last_week_ts = next_ts - timedelta(days=7)
            for d in last_data:
                d_ts = d.get('timestamp')
                if isinstance(d_ts, str):
                    d_ts = datetime.fromisoformat(d_ts.replace('Z', '+00:00'))
                if d_ts and abs((d_ts - last_week_ts).total_seconds()) < 300:  # 5分钟误差内
                    same_hour_last_week = d.get('total_count', 0)
                    break

            # 构建特征
            features = {
                **self._extract_time_features(next_ts),
                **self._build_features(current_data, len(current_data) - 1, target_id, same_hour_last_week)
            }
            X_pred = np.array([[features[col] for col in self.FEATURE_COLUMNS]])

            try:
                raw_pred = self.predict(X_pred, target_id)[0]
                # 使用约束方法规范化预测值
                pred_flow = self.clamp_prediction(raw_pred, historical_avg, period, recent_trend, target_id)
            except ValueError:
                # 模型未训练，使用默认预测
                logger.warning(f"[Predictor] Model not trained for {target_id}, using default prediction")
                return self.get_default_prediction(target_id, next_ts)

            prediction = {
                'timestamp': next_ts.isoformat(),
                'predicted_flow': pred_flow,
                'intersection_id': target_id,
                'congestion_level': min(1.0, pred_flow / 200),
                'is_default': False,
                'period': period,
                'raw_prediction': raw_pred,  # 保留原始预测值用于调试
                'recent_trend': recent_trend
            }
            predictions.append(prediction)

            # 将预测结果添加到数据列表用于下一步预测（仅用于特征构建）
            current_data.append({
                'timestamp': next_ts,
                'total_count': pred_flow,
                'avg_speed': current_data[-1].get('avg_speed', 45),
                'congestion_level': min(1.0, pred_flow / 200)
            })

        return predictions

    def get_model_status(self, intersection_id: str = None) -> Dict:
        """获取模型状态"""
        status = {
            'global_trained': self.global_is_trained,
            'private_models_count': len(self.private_models),
            'intersection_stats': self.intersection_stats.copy(),
            'private_models': list(self.private_models.keys()),  # 返回已训练的路口列表
            # 版本信息
            'model_version': self.MODEL_VERSION,
            'feature_version': self.FEATURE_VERSION,
            'feature_columns': self.FEATURE_COLUMNS,
            'version_mismatch': self._model_version_mismatch,
        }

        if intersection_id:
            status['intersection_id'] = intersection_id
            status['has_private_model'] = intersection_id in self.private_models
            status['private_model_trained'] = self.private_is_trained.get(intersection_id, False)
            status['intersection_data'] = self.intersection_stats.get(intersection_id, {})

        return status


class AlertGenerator:
    """预警生成器"""

    @staticmethod
    def generate_alerts(
        predictions: List[Dict], historical_avg: float, include_default: bool = False
    ) -> List[Dict]:
        """生成预警"""
        alerts = []
        for pred in predictions:
            # 默认预测不生成预警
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
            elif historical_avg > 0 and flow > historical_avg * 1.5:
                alerts.append({
                    'type': 'flow_spike', 'level': 'info',
                    'message': f"流量突增: {flow}辆 (均值{historical_avg:.0f})", **pred
                })

        return alerts


# 全局预测器实例
traffic_predictor = TrafficPredictor()
alert_generator = AlertGenerator()
