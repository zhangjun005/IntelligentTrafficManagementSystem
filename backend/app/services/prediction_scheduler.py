"""
定时任务调度器
负责管理所有后台定时任务：
1. 模型自动训练（每天凌晨）
2. 实时预测更新（每5分钟）
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.services.prediction_hybrid import traffic_predictor
from app.utils.time import beijing_now

logger = logging.getLogger(__name__)


class PredictionScheduler:
    """
    预测任务调度器
    """

    def __init__(self):
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._is_running: bool = False
        self._last_training_time: Optional[datetime] = None
        self._background_training_task: Optional[asyncio.Task] = None  # 后台训练任务
        self._training_status: Dict[str, Any] = {
            'is_training': False,
            'progress': 0,
            'total': 0,
            'trained': 0,
            'failed': 0,
            'current_intersection': None,
            'error': None,
        }

    @property
    def is_running(self) -> bool:
        return self._is_running

    async def _train_models(self):
        """
        训练所有路口的预测模型
        每天凌晨执行，使用过去7天的数据
        """
        logger.info("[Scheduler] 开始执行模型训练任务...")

        try:
            from app.db.session import async_session_factory
            from app import crud

            async with async_session_factory() as db:
                # 获取所有有数据的路口
                intersections = await crud.intersection.get_multi(db, limit=100)
                
                trained_count = 0
                failed_count = 0
                total = len(intersections)

                # 更新总进度
                self._training_status['total'] = total
                self._training_status['progress'] = 0

                for i, intersection in enumerate(intersections):
                    # 更新当前进度
                    self._training_status['current_intersection'] = intersection.id
                    self._training_status['progress'] = int((i / total) * 100) if total > 0 else 0

                    try:
                        # 获取过去7天的数据
                        flow_data = await crud.traffic_flow_data.get_recent_data(
                            db, intersection_id=intersection.id, hours=24 * 7
                        )

                        if len(flow_data) < 50:
                            logger.info(f"[Scheduler] 路口 {intersection.id} 数据不足({len(flow_data)}条)，跳过训练")
                            continue

                        data_list = [
                            {
                                'intersection_id': d.intersection_id,
                                'timestamp': d.timestamp,
                                'total_count': d.detection_data.get('total_count', 0),
                                'avg_speed': d.detection_data.get('avg_speed', 45),
                                'congestion_level': d.detection_data.get('congestion_level', 0),
                            }
                            for d in flow_data
                        ]

                        # 训练模型
                        result = await traffic_predictor.train_intersection(
                            data_list, intersection.id
                        )

                        if result.get('model_type') != 'none':
                            trained_count += 1
                            self._training_status['trained'] = trained_count
                            logger.info(f"[Scheduler] 路口 {intersection.id} 训练成功: {result.get('message')}")
                        else:
                            failed_count += 1
                            self._training_status['failed'] = failed_count
                            logger.warning(f"[Scheduler] 路口 {intersection.id} 训练失败: {result.get('message')}")

                    except Exception as e:
                        failed_count += 1
                        self._training_status['failed'] = failed_count
                        logger.error(f"[Scheduler] 路口 {intersection.id} 训练异常: {e}")

                self._last_training_time = beijing_now()
                self._training_status['is_training'] = False
                self._training_status['progress'] = 100
                self._training_status['current_intersection'] = None
                from app.services.redis_model_store import redis_model_store
                await redis_model_store.save_scheduler_training_status({
                    'last_training_time': self._last_training_time.isoformat(),
                    'trained': trained_count,
                    'failed': failed_count,
                    'total': total,
                })
                logger.info(f"[Scheduler] 模型训练完成: 成功 {trained_count} 个, 失败 {failed_count} 个")

        except Exception as e:
            logger.error(f"[Scheduler] 模型训练任务执行失败: {e}")
            import traceback
            logger.error(f"[Scheduler] 详细错误: {traceback.format_exc()}")
            self._training_status['is_training'] = False
            self._training_status['error'] = str(e)

    def start_background_training(self):
        """
        启动后台训练任务（非阻塞）
        训练在后台异步执行，前端可以查询进度
        """
        if self._training_status['is_training']:
            logger.warning("[Scheduler] 训练任务正在进行中，忽略重复请求")
            return False

        async def _background_train():
            self._training_status['is_training'] = True
            self._training_status['error'] = None
            await self._train_models()

        self._background_training_task = asyncio.create_task(_background_train())
        logger.info("[Scheduler] 后台训练任务已启动")
        return True

    def get_training_status(self) -> Dict[str, Any]:
        """获取训练状态"""
        return {
            **self._training_status,
            'task_running': self._background_training_task is not None and not self._background_training_task.done()
        }

    async def _update_predictions(self):
        """
        更新所有路口的预测结果
        每5分钟执行一次，将预测结果缓存到 Redis
        """
        logger.info("[Scheduler] 开始执行预测更新任务...")

        try:
            from app.db.session import async_session_factory
            from app import crud

            async with async_session_factory() as db:
                # 获取所有激活的模拟器配置路口（这些是有数据的路口）
                active_configs = await crud.traffic_simulator_config.get_active_configs(db)
                
                updated_count = 0
                failed_count = 0

                for config in active_configs:
                    try:
                        # 获取最近1小时的数据
                        flow_data = await crud.traffic_flow_data.get_recent_data(
                            db, intersection_id=config.intersection_id, hours=1
                        )

                        if len(flow_data) < 5:
                            logger.debug(f"[Scheduler] 路口 {config.intersection_id} 数据不足，跳过")
                            continue

                        data_list = [
                            {
                                'intersection_id': d.intersection_id,
                                'timestamp': d.timestamp,
                                'total_count': d.detection_data.get('total_count', 0),
                                'avg_speed': d.detection_data.get('avg_speed', 45),
                                'congestion_level': d.detection_data.get('congestion_level', 0),
                            }
                            for d in flow_data
                        ]

                        # 执行预测（6个周期 = 30分钟）
                        predictions = await traffic_predictor.predict_next_n_periods(
                            data_list, 6, config.intersection_id
                        )

                        if predictions:
                            # 将预测结果缓存到 Redis
                            try:
                                from app.services.redis_model_store import redis_model_store
                                await redis_model_store.cache_predictions(
                                    config.intersection_id, predictions
                                )
                                updated_count += 1
                            except Exception as e:
                                logger.warning(f"[Scheduler] 缓存预测结果失败: {e}")

                    except Exception as e:
                        failed_count += 1
                        logger.error(f"[Scheduler] 路口 {config.intersection_id} 预测失败: {e}")

                logger.info(f"[Scheduler] 预测更新完成: 成功 {updated_count} 个, 失败 {failed_count} 个")

        except Exception as e:
            logger.error(f"[Scheduler] 预测更新任务执行失败: {e}")
            import traceback
            logger.error(f"[Scheduler] 详细错误: {traceback.format_exc()}")

    async def start(self):
        """启动调度器"""
        if self._is_running:
            logger.info("[Scheduler] 调度器已运行")
            return

        try:
            from app.services.redis_model_store import redis_model_store
            saved_status = await redis_model_store.load_scheduler_training_status()
            if saved_status and saved_status.get('last_training_time'):
                try:
                    self._last_training_time = datetime.fromisoformat(saved_status['last_training_time'])
                except (TypeError, ValueError):
                    logger.warning("[Scheduler] 已保存的训练时间无效")
            self.scheduler = AsyncIOScheduler()

            # 1. 添加模型训练任务：每天凌晨3点执行（北京时间）
            self.scheduler.add_job(
                self._train_models,
                trigger=CronTrigger(hour=3, minute=0, timezone='Asia/Shanghai'),  # 每天凌晨3:00北京时间
                id="model_training_job",
                name="模型训练任务",
                replace_existing=True,
                misfire_grace_time=3600,  # 错过1小时内仍然执行
            )
            logger.info("[Scheduler] 已添加模型训练任务（每天凌晨3:00北京时间）")

            # 2. 添加预测更新任务：每5分钟执行（北京时间）
            self.scheduler.add_job(
                self._update_predictions,
                trigger=IntervalTrigger(minutes=5, timezone='Asia/Shanghai'),
                id="prediction_update_job",
                name="预测更新任务",
                replace_existing=True,
                misfire_grace_time=300,  # 错过5分钟内仍然执行
            )
            logger.info("[Scheduler] 已添加预测更新任务（每5分钟）")

            # 启动调度器
            self.scheduler.start()
            self._is_running = True

            logger.info("[Scheduler] 调度器启动成功")

            # 立即执行一次模型训练（首次启动时）
            # await self._train_models()

        except Exception as e:
            logger.error(f"[Scheduler] 启动失败: {e}")
            import traceback
            logger.error(f"[Scheduler] 详细错误: {traceback.format_exc()}")
            self._is_running = False
            raise

    async def stop(self):
        """停止调度器"""
        if not self._is_running:
            return

        try:
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
                self.scheduler = None

            self._is_running = False
            logger.info("[Scheduler] 调度器已停止")

        except Exception as e:
            logger.error(f"[Scheduler] 停止失败: {e}")
            raise

    async def restart(self):
        """重启调度器"""
        await self.stop()
        await self.start()

    def get_status(self) -> Dict:
        """获取调度器状态"""
        status = {
            'is_running': self._is_running,
            'last_training_time': self._last_training_time.isoformat() if self._last_training_time else None,
            'jobs': []
        }

        if self.scheduler and self.scheduler.running:
            for job in self.scheduler.get_jobs():
                next_run = job.next_run_time.isoformat() if job.next_run_time else None
                status['jobs'].append({
                    'id': job.id,
                    'name': job.name,
                    'next_run': next_run
                })

        return status


# 创建全局调度器实例
prediction_scheduler = PredictionScheduler()
