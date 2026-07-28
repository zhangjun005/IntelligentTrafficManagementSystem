"""
主动推理引擎 - 实现预测性分析和主动预警
Phase 4: Proactive Reasoning
"""
import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)


class _AlertStore:
    """
    已确认告警的内存存储（TTL 1 小时）

    线程安全的 dict，用于 proactive_reasoner 去重和端点查询。
    单实例部署够用，多实例需换 Redis。
    """

    def __init__(self, ttl_seconds: int = 3600):
        self._store: Dict[str, float] = {}
        self._ttl = ttl_seconds

    def ack(self, key: str) -> bool:
        """ack 一个 key，返回是否新接受（重复 ack 不计数）"""
        import threading
        if not hasattr(self, "_lock"):
            self._lock = threading.Lock()
        with self._lock:
            now_ts = time_module.time()
            # 清理过期
            for k in [k for k, t in self._store.items() if now_ts - t > self._ttl]:
                self._store.pop(k, None)
            if key in self._store:
                return False
            self._store[key] = now_ts
            return True

    def is_acked(self, key: str) -> bool:
        for k, t in list(self._store.items()):
            if time_module.time() - t > self._ttl:
                self._store.pop(k, None)
        return key in self._store

    def keys(self) -> List[str]:
        return list(self._store.keys())


import time as time_module


class ProactiveReasoner:
    """主动推理引擎 - 持续监控交通态势，主动发现问题并预警"""

    def __init__(self):
        # 异常检测阈值
        self.congestion_warning = 0.7   # 拥堵预警阈值
        self.congestion_critical = 0.85  # 严重拥堵阈值
        self.speed_slow_threshold = 20   # 低速阈值 km/h
        self.flow_spike_ratio = 1.5     # 流量突增倍数

        # Phase 4: 告警去重 / 回执
        self._ack_store = _AlertStore(ttl_seconds=3600)

    def ack_anomaly(self, key: str) -> bool:
        """
        确认一条告警，返回是否为新确认（重复 ack 返回 False）

        ack 由 agent 处理完主动建议后调用，避免重复提醒。
        """
        return self._ack_store.ack(key)

    def is_acked(self, key: str) -> bool:
        return self._ack_store.is_acked(key)

    @staticmethod
    def heartbeat_alert_key(device_id: str, intersection_id: str) -> str:
        """心跳超时告警的去重 key"""
        return f"device_heartbeat_timeout:{device_id}:{intersection_id}"

    async def run_monitoring_cycle(self) -> Dict[str, Any]:
        """
        执行一次监控循环
        返回检测到的异常和建议
        """
        try:
            from app.db.session import async_session_factory
            from app import crud

            async with async_session_factory() as db:
                # 1. 获取所有路口状态
                traffic_status = await self._get_traffic_status(db)

                # 2. 获取活跃事故
                incidents = await self._get_active_incidents(db)

                # 3. 获取紧急车辆
                emergency_vehicles = await self._get_emergency_vehicles(db)

                # 4. Phase 4: 检测设备心跳超时
                heartbeat_alerts = await self._detect_heartbeat_timeouts(db)

                # 5. 检测异常
                anomalies = self._detect_anomalies(
                    traffic_status, incidents, emergency_vehicles, heartbeat_alerts
                )

                # 6. 生成主动建议
                suggestions = self._generate_suggestions(anomalies)

                return {
                    "timestamp": datetime.utcnow().isoformat(),
                    "summary": self._generate_summary(anomalies),
                    "anomalies": anomalies,
                    "suggestions": suggestions,
                    "heartbeat_alerts": heartbeat_alerts,
                    "active_incidents": len(incidents),
                    "emergency_vehicles": len(emergency_vehicles),
                    "monitored_intersections": len(traffic_status)
                }

        except Exception as e:
            logger.error(f"主动推理监控异常: {e}")
            return {
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def _get_traffic_status(self, db) -> List[Dict]:
        """获取路口交通状态"""
        try:
            from app.models.intersection import Intersection
            from app.models.intersection_data_source import IntersectionDataSource
            from app.models.vehicle import TrafficFlowData
            from sqlalchemy import select

            result = await db.execute(
                select(Intersection)
                .where(Intersection.status == "active")
                .limit(20)
            )
            intersections = result.scalars().all()

            status_list = []
            for intersection in intersections:
                flow_result = await db.execute(
                    select(TrafficFlowData)
                    .where(TrafficFlowData.intersection_id == intersection.id)
                    .order_by(TrafficFlowData.timestamp.desc())
                    .limit(1)
                )
                flow = flow_result.scalars().first()
                if not flow or not flow.timestamp:
                    continue

                timestamp = flow.timestamp
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - timestamp > timedelta(minutes=5):
                    continue

                source_result = await db.execute(
                    select(IntersectionDataSource)
                    .where(IntersectionDataSource.intersection_id == intersection.id)
                    .limit(1)
                )
                source = source_result.scalars().first()
                detection = flow.detection_data or {}
                congestion = float(detection.get("congestion_level") or 0)
                avg_speed = float(detection.get("avg_speed") or 0)

                status_list.append({
                    "id": intersection.id,
                    "name": intersection.name,
                    "congestion_level": round(congestion, 3),
                    "avg_speed": round(avg_speed, 1),
                    "flow_count": int(detection.get("total_count") or 0),
                    "data_source": source.data_source_type if source else "unknown",
                    "data_timestamp": timestamp.isoformat(),
                    "status": "normal" if congestion < 0.7 else "warning" if congestion < 0.85 else "critical"
                })

            return status_list
        except Exception as e:
            logger.error(f"获取交通状态失败: {e}")
            return []

    async def _get_active_incidents(self, db) -> List[Dict]:
        """获取活跃事故"""
        try:
            from app.models.incident import Incident
            from sqlalchemy import select

            result = await db.execute(
                select(Incident).where(
                    Incident.status.in_(["active", "acknowledged"]),
                    Incident.start_time >= datetime.now(timezone.utc) - timedelta(hours=24)
                )
            )
            incidents = result.scalars().all()

            return [
                {
                    "id": inc.id,
                    "type": inc.incident_type,
                    "severity": inc.severity,
                    "intersection_id": inc.intersection_id,
                    "start_time": inc.start_time.isoformat() if inc.start_time else None
                }
                for inc in incidents[:10]
            ]
        except Exception as e:
            logger.error(f"获取活跃事故失败: {e}")
            return []

    async def _get_emergency_vehicles(self, db) -> List[Dict]:
        """获取紧急车辆"""
        try:
            from app.models.emergency_vehicle import EmergencyVehicle
            from sqlalchemy import select

            result = await db.execute(
                select(EmergencyVehicle).where(
                    EmergencyVehicle.status.in_(["approaching", "at_intersection"]),
                    EmergencyVehicle.detected_at >= datetime.now(timezone.utc) - timedelta(minutes=30)
                )
            )
            vehicles = result.scalars().all()

            return [
                {
                    "id": v.id,
                    "type": v.vehicle_type,
                    "status": v.status,
                    "intersection_id": v.intersection_id
                }
                for v in vehicles
            ]
        except Exception as e:
            logger.error(f"获取紧急车辆失败: {e}")
            return []

    def _detect_anomalies(
        self,
        traffic_status: List[Dict],
        incidents: List[Dict],
        emergency_vehicles: List[Dict],
        heartbeat_alerts: Optional[List[Dict]] = None,
    ) -> List[Dict[str, Any]]:
        """检测交通异常"""
        anomalies = []

        # 1. 检测拥堵路口
        for intersection in traffic_status:
            congestion = intersection.get("congestion_level", 0)

            if congestion >= self.congestion_critical:
                anomalies.append({
                    "type": "critical_congestion",
                    "level": "critical",
                    "intersection_id": intersection["id"],
                    "intersection_name": intersection["name"],
                    "congestion_value": congestion,
                    "data_source": intersection.get("data_source", "unknown"),
                    "data_timestamp": intersection.get("data_timestamp"),
                    "message": f"路口 {intersection['name']} 严重拥堵",
                    "recommendation": "建议立即启动应急预案"
                })
            elif congestion >= self.congestion_warning:
                anomalies.append({
                    "type": "warning_congestion",
                    "level": "warning",
                    "intersection_id": intersection["id"],
                    "intersection_name": intersection["name"],
                    "congestion_value": congestion,
                    "data_source": intersection.get("data_source", "unknown"),
                    "data_timestamp": intersection.get("data_timestamp"),
                    "message": f"路口 {intersection['name']} 出现拥堵预警",
                    "recommendation": "建议关注并考虑信号优化"
                })

            # 2. 检测低速
            speed = intersection.get("avg_speed", 60)
            if speed < self.speed_slow_threshold:
                anomalies.append({
                    "type": "low_speed",
                    "level": "warning",
                    "intersection_id": intersection["id"],
                    "intersection_name": intersection["name"],
                    "speed_value": speed,
                    "data_source": intersection.get("data_source", "unknown"),
                    "data_timestamp": intersection.get("data_timestamp"),
                    "message": f"路口 {intersection['name']} 平均车速过低 ({speed} km/h)",
                    "recommendation": "可能存在拥堵或事故"
                })

        # 3. 汇总事故影响
        if incidents:
            critical_incidents = [i for i in incidents if i.get("severity") == "critical"]
            if critical_incidents:
                anomalies.append({
                    "type": "critical_incident",
                    "level": "critical",
                    "count": len(critical_incidents),
                    "message": f"存在 {len(critical_incidents)} 个严重事故",
                    "recommendation": "建议立即响应"
                })

        # 4. 紧急车辆响应
        if emergency_vehicles:
            anomalies.append({
                "type": "emergency_vehicle",
                "level": "info",
                "count": len(emergency_vehicles),
                "vehicles": emergency_vehicles[:3],
                "message": f"检测到 {len(emergency_vehicles)} 辆紧急车辆",
                "recommendation": "建议启动绿波通道预案"
            })

        # 5. 设备心跳超时（Phase 4）
        for alert in (heartbeat_alerts or []):
            anomalies.append(alert)

        return anomalies

    def _generate_suggestions(self, anomalies: List[Dict]) -> List[Dict]:
        """生成处理建议"""
        suggestions = []

        # 按严重程度排序
        critical = [a for a in anomalies if a.get("level") == "critical"]
        warning = [a for a in anomalies if a.get("level") == "warning"]
        info = [a for a in anomalies if a.get("level") == "info"]

        # 高优先级建议
        if critical:
            suggestions.append({
                "priority": 1,
                "title": "紧急响应",
                "content": f"发现 {len(critical)} 个紧急情况需要立即处理",
                "action": "建议立即查看并启动应急预案",
                "action_type": "urgent"
            })

        # 拥堵建议
        congestion_anomalies = [a for a in anomalies if "congestion" in a.get("type", "")]
        if congestion_anomalies:
            intersection_names = [a["intersection_name"] for a in congestion_anomalies[:3]]
            suggestions.append({
                "priority": 2,
                "title": "拥堵疏导",
                "content": f"以下路口需要关注: {', '.join(intersection_names)}",
                "action": "建议优化信号配时或启动疏导预案",
                "action_type": "optimize"
            })

        # 事故建议
        incident_anomalies = [a for a in anomalies if "incident" in a.get("type", "")]
        if incident_anomalies:
            suggestions.append({
                "priority": 3,
                "title": "事故处理",
                "content": f"当前有 {len(incident_anomalies)} 条事故相关预警",
                "action": "建议安排人员现场处置",
                "action_type": "dispatch"
            })

        # 紧急车辆建议
        emergency = [a for a in anomalies if a.get("type") == "emergency_vehicle"]
        if emergency:
            suggestions.append({
                "priority": 4,
                "title": "特种车辆",
                "content": "检测到特种车辆通行",
                "action": "可一键启动绿波通道",
                "action_type": "green_corridor"
            })

        return suggestions[:5]  # 最多返回5条建议

    def _generate_summary(self, anomalies: List[Dict]) -> str:
        """生成摘要"""
        if not anomalies:
            return "当前交通态势平稳，未检测到异常"

        critical = len([a for a in anomalies if a.get("level") == "critical"])
        warning = len([a for a in anomalies if a.get("level") == "warning"])

        if critical > 0:
            return f"⚠️ 警告: 检测到 {critical} 个紧急情况和 {warning} 个预警"
        elif warning > 0:
            return f"📊 提示: 检测到 {warning} 个预警，请关注"
        else:
            return "✅ 态势平稳"

    async def _detect_heartbeat_timeouts(
        self,
        db,
        heartbeat_timeout_seconds: int = 120,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        检测在线但心跳超时的活跃设备

        用 PG 服务端 NOW() 计算秒数，避免容器/host clock 漂移。
        """
        try:
            from sqlalchemy import func, select
            from app.models.device import Device, DeviceIntersection

            age_expr = func.coalesce(
                func.extract("epoch", func.now() - Device.last_heartbeat),
                99999,
            )

            stmt = (
                select(
                    Device,
                    DeviceIntersection.intersection_id,
                    age_expr.label("age_seconds"),
                )
                .join(DeviceIntersection, DeviceIntersection.device_id == Device.id)
                .where(Device.status == "online")
                .where(DeviceIntersection.status == "active")
                .where(age_expr > heartbeat_timeout_seconds)
                .order_by(age_expr.desc())
                .limit(limit)
            )

            rows = (await db.execute(stmt)).all()

            alerts = []
            for device, intersection_id, age in rows:
                key = self.heartbeat_alert_key(device.id, intersection_id or "")
                if self._ack_store.is_acked(key):
                    continue
                alerts.append({
                    "key": key,
                    "type": "device_heartbeat_timeout",
                    "level": "critical" if age > 600 else "warning",
                    "device_id": device.id,
                    "device_name": device.device_name,
                    "intersection_id": intersection_id,
                    "heartbeat_age_seconds": int(age),
                    "last_heartbeat": device.last_heartbeat.isoformat() if device.last_heartbeat else None,
                    "message": (
                        f"设备 {device.device_name}({device.id}) 管理路口 {intersection_id}，"
                        f"已 {int(age)}s 未上报心跳（阈值 {heartbeat_timeout_seconds}s），可能离线"
                    ),
                    "requires_action": True,
                    "suggested_action": "查询设备状态；如确认离线，联系现场运维 / 切换备用设备",
                })
            return alerts
        except Exception as e:
            logger.error(f"心跳超时检测失败: {e}")
            return []

    async def get_status_summary(self) -> Dict[str, Any]:
        """获取状态摘要"""
        try:
            result = await self.run_monitoring_cycle()
            return {
                "success": True,
                "summary": result.get("summary", ""),
                "alert_count": len(result.get("anomalies", [])),
                "critical_count": len([a for a in result.get("anomalies", []) if a.get("level") == "critical"]),
                "timestamp": result.get("timestamp")
            }
        except Exception as e:
            return {"success": False, "error": str(e)}


# 全局实例
proactive_reasoner = ProactiveReasoner()
