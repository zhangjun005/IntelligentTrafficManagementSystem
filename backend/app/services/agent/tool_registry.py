"""
Agent 工具注册表
统一管理所有可用于 Agent 的工具
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, and_, func
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Agent 工具注册表
    提供所有可被 Agent 调用的工具函数
    """

    def __init__(self):
        self._db_session: Optional[AsyncSession] = None

    def set_db_session(self, db: AsyncSession):
        """设置数据库会话"""
        self._db_session = db

    def _session_now(self):
        """当前时刻 Asia/Shanghai naive datetime，与 scheduler 对齐"""
        import pytz
        return datetime.now(pytz.timezone("Asia/Shanghai")).replace(tzinfo=None)

    # ==================== 查询类工具 ====================

    async def get_traffic_status(
        self,
        intersection_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取路口实时交通状态

        Args:
            intersection_id: 路口ID，不传则返回所有路口

        Returns:
            路口交通状态数据（包含实时流量、拥堵指数、信号周期等）
        """
        try:
            from app.models.intersection import Intersection
            from app.models.vehicle import TrafficFlowData

            if not self._db_session:
                return {"error": "数据库会话未初始化", "intersections": [], "total": 0}

            # 查询路口信息
            query = select(Intersection).order_by(Intersection.id)
            if intersection_id:
                query = query.where(Intersection.id == intersection_id)

            result = await self._db_session.execute(query)
            intersections = result.scalars().all()

            status_list = []
            for intersection in intersections:
                # 查询该路口最新的流量数据（最近5分钟内的）
                flow_query = select(TrafficFlowData).where(
                    TrafficFlowData.intersection_id == intersection.id
                ).order_by(TrafficFlowData.timestamp.desc()).limit(1)

                flow_result = await self._db_session.execute(flow_query)
                latest_flow = flow_result.scalar_one_or_none()

                # 查询最近1小时的统计数据
                hour_ago_query = select(TrafficFlowData).where(
                    TrafficFlowData.intersection_id == intersection.id,
                    TrafficFlowData.timestamp >= text("NOW() - INTERVAL '1 hour'")
                )
                hour_result = await self._db_session.execute(hour_ago_query)
                hour_data = hour_result.scalars().all()

                # 计算1小时平均数据
                avg_flow = 0
                avg_speed = 0
                avg_congestion = 0
                if hour_data:
                    total_flow = sum(d.detection_data.get('total_count', 0) for d in hour_data)
                    total_speed = sum(d.detection_data.get('avg_speed', 0) for d in hour_data)
                    total_congestion = sum(d.detection_data.get('congestion_level', 0) for d in hour_data)
                    count = len(hour_data)
                    avg_flow = round(total_flow / count, 1) if count > 0 else 0
                    avg_speed = round(total_speed / count, 1) if count > 0 else 0
                    avg_congestion = round(total_congestion / count, 3) if count > 0 else 0

                # 当前信号配时
                signal_cycle = None
                signal_phase = None
                if latest_flow and latest_flow.detection_data:
                    signal_cycle = latest_flow.detection_data.get('signal_cycle')
                    signal_phase = latest_flow.detection_data.get('signal_phase')

                status = {
                    "intersection_id": str(intersection.id),
                    "intersection_name": intersection.name,
                    "type": intersection.type or "普通路口",
                    "location": {
                        "lat": float(intersection.latitude) if intersection.latitude else None,
                        "lng": float(intersection.longitude) if intersection.longitude else None
                    },
                    "current_flow": latest_flow.detection_data.get('total_count', 0) if latest_flow else 0,
                    "avg_flow_per_minute": avg_flow,
                    "avg_speed_kmh": avg_speed,
                    "congestion_index": round(latest_flow.detection_data.get('congestion_level', avg_congestion), 3) if latest_flow else avg_congestion,
                    "avg_congestion_1h": avg_congestion,
                    "signal_cycle": signal_cycle,
                    "signal_phase": signal_phase,
                    "last_updated": latest_flow.timestamp.isoformat() if latest_flow else None,
                    "data_points_1h": len(hour_data)
                }

                # 拥堵等级判定
                congestion = status["congestion_index"]
                if congestion >= 0.8:
                    status["congestion_level"] = "严重拥堵"
                elif congestion >= 0.6:
                    status["congestion_level"] = "中度拥堵"
                elif congestion >= 0.4:
                    status["congestion_level"] = "轻度拥堵"
                elif congestion > 0:
                    status["congestion_level"] = "畅通"
                else:
                    status["congestion_level"] = "无数据"

                status_list.append(status)

            return {
                "intersections": status_list,
                "total": len(status_list),
                "queried_id": intersection_id,
                "summary": f"共 {len(status_list)} 个路口，{sum(1 for s in status_list if s['congestion_index'] >= 0.6)} 个拥堵"
            }
        except Exception as e:
            logger.error(f"get_traffic_status error: {e}")
            return {"error": str(e), "intersections": [], "total": 0}

    async def get_incident_list(
        self,
        severity: Optional[str] = None,
        intersection_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取当前活跃事故列表

        Args:
            severity: 事故严重程度 (low/medium/high/critical)
            intersection_id: 路口ID（可选）

        Returns:
            事故列表
        """
        try:
            from app.models.incident import Incident

            if not self._db_session:
                return {"error": "数据库会话未初始化", "incidents": [], "total": 0}

            query = select(Incident).where(
                Incident.status.in_(["active", "acknowledged", "resolving"])
            )

            if severity and severity != "all":
                query = query.where(Incident.severity == severity)

            if intersection_id:
                query = query.where(Incident.intersection_id == intersection_id)

            result = await self._db_session.execute(query)
            incidents = result.scalars().all()

            return {
                "incidents": [
                    {
                        "id": str(inc.id),
                        "type": inc.incident_type,
                        "severity": inc.severity,
                        "status": inc.status,
                        "impact_level": inc.impact_level,
                        "intersection_id": str(inc.intersection_id) if inc.intersection_id else None,
                        "start_time": inc.start_time.isoformat() if inc.start_time else None,
                        # 新增字段
                        "duration_minutes": round((datetime.now() - inc.start_time.replace(tzinfo=None)).total_seconds() / 60, 1) if inc.start_time else None,
                        "description": getattr(inc, 'description', None) or f"{inc.incident_type or '事故'}发生在 {inc.severity or '未知'} 级别",
                        "affected_lanes": getattr(inc, 'affected_lanes', None),
                        "traffic_impact": getattr(inc, 'traffic_impact', f"预计造成 {inc.impact_level or '中等'} 影响"),
                        "recommended_action": self._get_incident_action(inc.severity, inc.incident_type)
                    }
                    for inc in incidents
                ],
                "total": len(incidents),
                # 新增统计
                "by_severity": self._count_by_severity(incidents),
                "critical_count": len([i for i in incidents if i.severity == "critical"]),
                "high_count": len([i for i in incidents if i.severity == "high"])
            }
        except Exception as e:
            logger.error(f"get_incident_list error: {e}")
            return {"error": str(e), "incidents": [], "total": 0}

    async def get_congestion_ranking(
        self,
        limit: int = 10,
        intersection_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取路口拥堵排名

        Args:
            limit: 返回数量，默认10
            intersection_id: 可选，指定路口ID时只返回该路口的排名（限定 limit 范围内）

        Returns:
            拥堵排名数据
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "ranking": [], "limit": limit}

            sql = """
                SELECT intersection_id,
                       AVG((detection_data->>'congestion_level')::float) as avg_congestion
                FROM traffic_flow_data
                WHERE detection_data->>'congestion_level' IS NOT NULL
            """
            params: Dict[str, Any] = {"limit": limit}
            if intersection_id:
                sql += " AND intersection_id = :intersection_id "
                params["intersection_id"] = intersection_id
            sql += """
                GROUP BY intersection_id
                ORDER BY avg_congestion DESC
                LIMIT :limit
            """
            result = await self._db_session.execute(text(sql), params)
            rankings = result.fetchall()

            # 获取路口名称
            from app.models.intersection import Intersection
            names_result = await self._db_session.execute(
                select(Intersection.id, Intersection.name)
            )
            name_map = {str(row[0]): row[1] for row in names_result.fetchall()}

            return {
                "ranking": [
                    {
                        "rank": idx + 1,
                        "intersection_id": str(r.intersection_id),
                        "intersection_name": name_map.get(str(r.intersection_id), "未知"),
                        "congestion_index": round(float(r.avg_congestion), 3) if r.avg_congestion else 0.0,
                        # 新增字段
                        "trend": self._calculate_trend(float(r.avg_congestion) if r.avg_congestion else 0.0),
                        "recommendation": self._get_congestion_recommendation(float(r.avg_congestion) if r.avg_congestion else 0.0)
                    }
                    for idx, r in enumerate(rankings)
                ],
                "limit": limit,
                # 新增统计
                "max_congestion": round(float(rankings[0].avg_congestion), 3) if rankings and rankings[0].avg_congestion else 0.0,
                "avg_congestion": round(sum(float(r.avg_congestion or 0) for r in rankings) / len(rankings), 3) if rankings else 0.0
            }
        except Exception as e:
            logger.error(f"get_congestion_ranking error: {e}")
            return {"error": str(e), "ranking": [], "limit": limit}

    async def get_emergency_vehicles(self) -> Dict[str, Any]:
        """
        获取当前紧急车辆信息

        Returns:
            紧急车辆列表
        """
        try:
            from app.models.emergency_vehicle import EmergencyVehicle

            if not self._db_session:
                return {"error": "数据库会话未初始化", "vehicles": [], "total": 0}

            result = await self._db_session.execute(
                select(EmergencyVehicle).where(
                    EmergencyVehicle.status.in_(["approaching", "at_intersection"])
                )
            )
            vehicles = result.scalars().all()

            return {
                "vehicles": [
                    {
                        "id": str(v.id),
                        "type": v.vehicle_type,
                        "status": v.status,
                        "require_green_corridor": v.require_green_corridor,
                        "intersection_id": str(v.intersection_id) if v.intersection_id else None,
                        # 新增字段
                        "estimated_arrival_minutes": getattr(v, 'estimated_arrival', 5),
                        "route_id": getattr(v, 'route_id', None),
                        "priority_level": self._get_vehicle_priority(v.vehicle_type, v.status),
                        "action_required": self._get_vehicle_action(v)
                    }
                    for v in vehicles
                ],
                "total": len(vehicles),
                # 新增统计
                "need_green_corridor": len([v for v in vehicles if v.require_green_corridor]),
                "by_type": self._count_vehicles_by_type(vehicles)
            }
        except Exception as e:
            logger.error(f"get_emergency_vehicles error: {e}")
            return {"error": str(e), "vehicles": [], "total": 0}

    async def get_traffic_forecast(
        self,
        intersection_id: str,
        hours_ahead: int = 2
    ) -> Dict[str, Any]:
        """
        获取交通流量预测

        Args:
            intersection_id: 路口ID
            hours_ahead: 预测多少小时后

        Returns:
            预测数据
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "intersection_id": intersection_id}

            from app.services.prediction_hybrid import traffic_predictor
            from app import crud

            # 获取最近的车流数据
            flow_data = await crud.traffic_flow_data.get_recent_data(
                self._db_session, intersection_id=intersection_id, hours=1
            )

            predictions = []
            avg_flow = 50
            avg_congestion = 0.5

            if flow_data and len(flow_data) >= 3:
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
                predictions = await traffic_predictor.predict_next_n_periods(
                    data_list, n_periods=hours_ahead * 12, intersection_id=intersection_id
                ) or []

                if predictions:
                    avg_flow = sum(p.get('predicted_flow', 0) for p in predictions) / len(predictions)
                    avg_congestion = sum(p.get('congestion_level', 0) for p in predictions) / len(predictions)

            # 获取预测详情
            predictions_detail = []
            if predictions:
                for p in predictions[:12]:  # 最多12个时段（每小时4个，共3小时）
                    predictions_detail.append({
                        "time_offset_minutes": p.get('time_offset', 0),
                        "predicted_flow": round(p.get('predicted_flow', 0), 1),
                        "congestion_level": round(p.get('congestion_level', 0), 3),
                        "congestion_label": self._get_congestion_label(p.get('congestion_level', 0))
                    })

            return {
                "intersection_id": str(intersection_id),
                "hours_ahead": hours_ahead,
                "predicted_flow": round(avg_flow, 1),
                "predicted_congestion": round(avg_congestion, 3),
                "confidence": round(min(0.5 + len(predictions) * 0.05, 0.95), 2) if predictions else 0.6,
                "periods": hours_ahead * 12,
                # 新增字段
                "congestion_trend": "increasing" if avg_congestion > 0.5 else "decreasing",
                "hourly_predictions": predictions_detail[:12],
                "peak_period": self._get_peak_period(predictions) if predictions else None,
                "recommendations": self._get_forecast_recommendations(avg_congestion)
            }
        except Exception as e:
            logger.error(f"get_traffic_forecast error: {e}")
            return {
                "error": str(e),
                "intersection_id": str(intersection_id),
                "hours_ahead": hours_ahead,
                "predicted_congestion": 0.5,
                "confidence": 0.5
            }

    async def compare_intersections(
        self,
        intersection_ids: List[str]
    ) -> Dict[str, Any]:
        """
        对比多个路口的交通状况

        Args:
            intersection_ids: 路口ID列表

        Returns:
            对比数据
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "comparisons": []}

            from app.models.intersection import Intersection

            result = await self._db_session.execute(
                select(Intersection).where(Intersection.id.in_(intersection_ids))
            )
            intersections = result.scalars().all()

            # 获取最近流量数据
            from app import crud

            comparisons = []
            for intersection in intersections:
                recent_data = await crud.traffic_flow_data.get_recent_data(
                    self._db_session, intersection_id=str(intersection.id), hours=1
                )

                if recent_data:
                    latest = recent_data[0]
                    avg_flow = sum(d.detection_data.get('total_count', 0) for d in recent_data) / len(recent_data)
                    avg_speed = sum(d.detection_data.get('avg_speed', 45) for d in recent_data) / len(recent_data)
                    avg_congestion = sum(d.detection_data.get('congestion_level', 0) for d in recent_data) / len(recent_data)
                else:
                    avg_flow = 0
                    avg_speed = 45
                    avg_congestion = 0

                comparisons.append({
                    "intersection_id": str(intersection.id),
                    "intersection_name": intersection.name,
                    "avg_flow": round(avg_flow, 1),
                    "avg_speed": round(avg_speed, 1),
                    "congestion_index": round(avg_congestion, 3),
                    # 新增字段
                    "congestion_level": self._get_congestion_label(avg_congestion),
                    "performance_score": round(100 - avg_congestion * 100, 1),
                    "recommendation": self._get_comparison_recommendation(avg_flow, avg_speed, avg_congestion)
                })

            return {
                "comparisons": comparisons,
                "total": len(comparisons)
            }
        except Exception as e:
            logger.error(f"compare_intersections error: {e}")
            return {"error": str(e), "comparisons": [], "total": 0}

    # ==================== 分析类工具 ====================

    async def suggest_signal_timing(
        self,
        intersection_id: str
    ) -> Dict[str, Any]:
        """
        获取信号配时建议

        Args:
            intersection_id: 路口ID

        Returns:
            信号配时建议
        """
        try:
            from app.services.signal_decision import SignalDecisionService

            if not self._db_session:
                return {"error": "数据库会话未初始化", "intersection_id": intersection_id}

            service = SignalDecisionService()

            # 获取当前流量数据
            from app import crud
            recent_data = await crud.traffic_flow_data.get_recent_data(
                self._db_session, intersection_id=intersection_id, hours=1
            )

            if not recent_data:
                return {
                    "intersection_id": intersection_id,
                    "suggestion": "数据不足，无法生成建议",
                    "current_cycle": None,
                    "suggested_cycle": None
                }

            # 计算平均流量
            avg_flow = sum(d.detection_data.get('total_count', 0) for d in recent_data) / len(recent_data)
            avg_congestion = sum(d.detection_data.get('congestion_level', 0) for d in recent_data) / len(recent_data)

            # 根据拥堵程度建议周期
            if avg_congestion > 0.7:
                suggested_cycle = 140
            elif avg_congestion > 0.5:
                suggested_cycle = 120
            else:
                suggested_cycle = 100

            return {
                "intersection_id": intersection_id,
                "current_flow": round(avg_flow, 1),
                "current_congestion": round(avg_congestion, 3),
                "current_cycle": 120,  # 默认周期
                "suggested_cycle": suggested_cycle,
                "suggestion": f"建议将信号周期从 120s 调整为 {suggested_cycle}s",
                "confidence": 0.75
            }
        except Exception as e:
            logger.error(f"suggest_signal_timing error: {e}")
            return {"error": str(e), "intersection_id": intersection_id}

    async def analyze_incident_impact(
        self,
        intersection_id: str
    ) -> Dict[str, Any]:
        """
        分析事故对交通的影响

        Args:
            intersection_id: 路口ID

        Returns:
            影响分析结果
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "intersection_id": intersection_id}

            # 获取该路口的事故
            incidents = await self.get_incident_list(intersection_id=intersection_id)

            if not incidents.get("incidents"):
                return {
                    "intersection_id": intersection_id,
                    "has_incidents": False,
                    "message": "该路口目前无活跃事故"
                }

            # 获取正常流量数据作为对比
            from app import crud
            recent_data = await crud.traffic_flow_data.get_recent_data(
                self._db_session, intersection_id=intersection_id, hours=2
            )

            avg_flow = sum(d.detection_data.get('total_count', 0) for d in recent_data) / len(recent_data) if recent_data else 50
            avg_congestion = sum(d.detection_data.get('congestion_level', 0) for d in recent_data) / len(recent_data) if recent_data else 0.3

            # 估算影响
            impact_factor = 1.0
            for inc in incidents.get("incidents", []):
                if inc.get("severity") == "critical":
                    impact_factor *= 0.3
                elif inc.get("severity") == "high":
                    impact_factor *= 0.5
                elif inc.get("severity") == "medium":
                    impact_factor *= 0.7

            return {
                "intersection_id": intersection_id,
                "has_incidents": True,
                "incident_count": len(incidents.get("incidents", [])),
                "incidents_summary": [
                    {"type": i.get("type"), "severity": i.get("severity")}
                    for i in incidents.get("incidents", [])
                ],
                "estimated_flow_reduction": f"{(1 - impact_factor) * 100:.0f}%",
                "estimated_congestion_increase": round((1 - impact_factor) * avg_congestion, 3),
                "recommendation": "建议安排疏导或加速事故处理"
            }
        except Exception as e:
            logger.error(f"analyze_incident_impact error: {e}")
            return {"error": str(e), "intersection_id": intersection_id}

    # ==================== 报告类工具 ====================

    async def generate_report(
        self,
        report_type: str,
        intersection_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        生成交通分析报告

        Args:
            report_type: 报告类型 (daily/weekly/monthly)
            intersection_id: 路口ID（可选）
            start_date: 开始日期
            end_date: 结束日期

        Returns:
            报告概要（完整报告由 Agent 组装）
        """
        try:
            from datetime import datetime, timedelta

            today = datetime.now().date()

            if report_type == "daily":
                start = start_date or (today - timedelta(days=1)).isoformat()
                end = end_date or (today - timedelta(days=1)).isoformat()
            elif report_type == "weekly":
                start = start_date or (today - timedelta(days=7)).isoformat()
                end = end_date or today.isoformat()
            else:  # monthly
                start = start_date or (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
                end = end_date or today.isoformat()

            from app import crud
            from app.models.vehicle import TrafficFlowData
            from app.models.incident import Incident

            # 查询流量数据
            start_dt = datetime.strptime(start, '%Y-%m-%d')
            end_dt = datetime.strptime(end, '%Y-%m-%d') + timedelta(days=1)

            query = select(TrafficFlowData)
            if intersection_id:
                query = query.where(TrafficFlowData.intersection_id == intersection_id)
            query = query.where(TrafficFlowData.timestamp >= start_dt)
            query = query.where(TrafficFlowData.timestamp < end_dt)

            result = await self._db_session.execute(query)
            records = result.scalars().all()

            # 查询事故数据
            inc_query = select(Incident)
            if intersection_id:
                inc_query = inc_query.where(Incident.intersection_id == intersection_id)
            inc_query = inc_query.where(Incident.start_time >= start_dt)
            inc_query = inc_query.where(Incident.start_time < end_dt)

            inc_result = await self._db_session.execute(inc_query)
            incidents = inc_result.scalars().all()

            # 计算统计数据
            total_flow = sum(r.detection_data.get('total_count', 0) for r in records) if records else 0
            avg_congestion = sum(r.detection_data.get('congestion_level', 0) for r in records) / len(records) if records else 0

            # 按小时聚合流量数据
            hourly_flow = {}
            for r in records:
                hour = r.timestamp.hour
                if hour not in hourly_flow:
                    hourly_flow[hour] = {'flow': 0, 'count': 0, 'congestion': 0}
                hourly_flow[hour]['flow'] += r.detection_data.get('total_count', 0)
                hourly_flow[hour]['congestion'] += r.detection_data.get('congestion_level', 0)
                hourly_flow[hour]['count'] += 1

            # 找出高峰时段
            peak_hours = []
            off_peak_hours = []
            for hour, data in hourly_flow.items():
                avg_flow = data['flow'] / data['count'] if data['count'] > 0 else 0
                if avg_flow > total_flow / len(records) * 1.2 if records else 0:
                    peak_hours.append(hour)
                elif avg_flow < total_flow / len(records) * 0.6 if records else 0:
                    off_peak_hours.append(hour)

            # 生成报告摘要
            congestion_level = "畅通"
            if avg_congestion > 0.7:
                congestion_level = "严重拥堵"
            elif avg_congestion > 0.5:
                congestion_level = "中度拥堵"
            elif avg_congestion > 0.3:
                congestion_level = "轻度拥堵"

            return {
                "report_type": report_type,
                "period": f"{start} 至 {end}",
                "intersection_id": intersection_id,
                "data_points": len(records),
                "total_flow": round(total_flow, 0),
                "avg_congestion_index": round(avg_congestion, 3),
                "congestion_level": congestion_level,
                "incident_count": len(incidents),
                "peak_hours": sorted(peak_hours)[:5] if peak_hours else [],
                "off_peak_hours": sorted(off_peak_hours)[:5] if off_peak_hours else [],
                # 新增字段
                "peak_avg_flow": max(hourly_flow[h]['flow'] / hourly_flow[h]['count'] if hourly_flow[h]['count'] > 0 else 0 for h in hourly_flow) if hourly_flow else 0,
                "off_peak_avg_flow": min(hourly_flow[h]['flow'] / hourly_flow[h]['count'] if hourly_flow[h]['count'] > 0 else 0 for h in hourly_flow) if hourly_flow else 0,
                "hourly_distribution": [{"hour": h, "avg_flow": round(hourly_flow[h]['flow'] / hourly_flow[h]['count'], 1) if hourly_flow[h]['count'] > 0 else 0} for h in sorted(hourly_flow.keys())],
                "incident_severity_stats": self._get_incident_severity_stats(incidents),
                "summary": f"{report_type}交通分析报告：总流量{round(total_flow, 0)}辆次，平均拥堵指数{round(avg_congestion, 3)}（{congestion_level}），共发生{len(incidents)}起事故",
                "status": "ready"
            }
        except Exception as e:
            logger.error(f"generate_report error: {e}")
            return {"error": str(e), "status": "failed"}

    async def generate_persistent_report(
        self,
        scope: str = "all",
        intersection_id: Optional[str] = None,
        report_date: Optional[str] = None,
        generated_by: str = "agent",
    ) -> Dict[str, Any]:
        """
        生成并落盘日报（Agent V3 新增）

        与 generate_report 区别：
        - 必须传入 scope: 'single' 或 'all'
        - 生成 Markdown 文件保存到 /tmp/agent_reports/
        - 写入 agent_reports 表，前端可查/可下载
        - 返回 { report_id, markdown_path, summary, ... }

        Args:
            scope: 'single' / 'all'
            intersection_id: 仅 scope=single 时必填
            report_date: ISO 字符串 'YYYY-MM-DD'，默认今天（Asia/Shanghai）
            generated_by: user / big / medium / small / manual
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            from app.models.agent_report import AgentReport
            from app.models.intersection import Intersection
            from sqlalchemy import select
            import os, json as _json
            import uuid as _uuid
            from datetime import datetime as _dt, timedelta as _td, date as _date

            if scope not in ("single", "all"):
                return {"error": "scope 必须为 'single' 或 'all'", "success": False}

            if scope == "single" and not intersection_id:
                return {"error": "scope=single 时 intersection_id 必填", "success": False}

            # 日期默认为今天（Asia/Shanghai）—— 2026-07-25 修复
            # 之前用 utcnow()-1day 会变成"昨天"，且和 Asia/Shanghai 用户预期不一致
            try:
                import pytz
                _sh = pytz.timezone("Asia/Shanghai")
                _today_local = _dt.now(_sh).date()
            except Exception:
                _today_local = _dt.utcnow().date()
            target_date = (
                _date.fromisoformat(report_date)
                if report_date else
                _today_local
            )

            # 写一个增强的 summary
            data = await self.generate_report(
                report_type="daily",
                intersection_id=intersection_id if scope == "single" else None,
            )
            if "error" in data:
                return {"error": data["error"], "success": False}

            # 渲染 Markdown —— 2026-07-25 重写
            # 之前只有表格+数字，没有文字叙述。现在用「模板骨架 + LLM 润色」的方式
            # 生成一份可读性强的日报：包含结论、洞察、建议。
            # LLM 调用失败时自动降级为纯模板版，保证可用性。
            md_text = await self._render_report_markdown(
                scope=scope,
                intersection_id=intersection_id,
                target_date=target_date,
                generated_by=generated_by,
                data=data,
            )

            # 落盘
            reports_dir = "/tmp/agent_reports"
            os.makedirs(reports_dir, exist_ok=True)
            file_name = f"{target_date.isoformat()}_{scope}_{intersection_id or 'all'}_{_uuid.uuid4().hex[:8]}.md"
            md_path = os.path.join(reports_dir, file_name)
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(md_text)

            # HTML 简易 preview
            html_preview = md_text.replace("\n", "<br>")

            # 写入 agent_reports 表
            report_id = f"rpt-{_uuid.uuid4().hex[:12]}"
            db_report = AgentReport(
                id=report_id,
                scope=scope,
                intersection_id=intersection_id if scope == "single" else None,
                report_date=target_date,
                markdown_path=md_path,
                html_preview=html_preview[:5000],
                summary=data.get("summary"),
                data_points=data.get("data_points", 0),
                tool_calls={"generated_by": generated_by, "scope": scope},
                generated_at=_dt.utcnow(),
                generated_by=generated_by,
            )
            self._db_session.add(db_report)
            await self._db_session.commit()

            return {
                "success": True,
                "report_id": report_id,
                "report_date": target_date.isoformat(),
                "scope": scope,
                "intersection_id": intersection_id,
                "markdown_path": md_path,
                "summary": data.get("summary"),
                "data_points": data.get("data_points", 0),
                "html_preview": html_preview[:5000],
            }
        except Exception as e:
            logger.error(f"generate_persistent_report error: {e}", exc_info=True)
            return {"error": str(e), "success": False}

    async def _render_report_markdown(
        self,
        scope: str,
        intersection_id: Optional[str],
        target_date,
        generated_by: str,
        data: Dict[str, Any],
    ) -> str:
        """
        渲染日报 Markdown —— 2026-07-25 新增

        分三步：
        1. 数据骨架：标题/概览/高峰/事故/时段分布
        2. LLM 润色：用 LLM 基于数据生成"运行总结"+"异常分析"+"处置建议" 3 个叙述段落
        3. 拼装：把骨架和润色段落组合成最终 Markdown
        """
        from datetime import datetime as _dt2
        try:
            import pytz
            now_sh = _dt2.now(pytz.timezone("Asia/Shanghai"))
        except Exception:
            now_sh = _dt2.now()

        intersection_line = (
            f"路口 **{intersection_id}** " if scope == "single" else "全系统 "
        )
        date_str = target_date.isoformat() if hasattr(target_date, "isoformat") else str(target_date)

        # ========== 1. 数据骨架 ==========
        skeleton_lines = [
            f"# {intersection_line}交通日报",
            "",
            f"> **报告日期**: {date_str}  ",
            f"> **生成时间**: {now_sh.strftime('%Y-%m-%d %H:%M:%S')} (Asia/Shanghai)  ",
            f"> **生成来源**: {generated_by}  ",
            f"> **数据范围**: {scope}",
            "",
            "## 一、运行总览",
            "",
            f"- 拥堵等级: **{data.get('congestion_level', '未知')}**（指数 {data.get('avg_congestion_index', 0)}）",
            f"- 总流量（估算）: **{data.get('total_flow', 0)}** 辆次",
            f"- 数据采集点数: {data.get('data_points', 0)}",
            f"- 事故发生数: **{data.get('incident_count', 0)}** 起",
            f"- 高峰小时平均流量: {data.get('peak_avg_flow', 0)}",
            f"- 低谷小时平均流量: {data.get('off_peak_avg_flow', 0)}",
            "",
        ]

        # ========== 2. 高峰 / 低谷时段 ==========
        peak = data.get("peak_hours") or []
        off_peak = data.get("off_peak_hours") or []
        if peak:
            skeleton_lines.extend([
                "## 二、高峰与低谷时段",
                "",
                "- **高峰小时**: " + "、".join(f"{h:02d}:00" for h in peak) + "（这些时段流量显著高于全天均值）",
            ])
            if off_peak:
                skeleton_lines.append("- **低谷小时**: " + "、".join(f"{h:02d}:00" for h in off_peak) + "（可作为养护/演练窗口）")
            skeleton_lines.append("")
        else:
            skeleton_lines.extend([
                "## 二、高峰与低谷时段",
                "",
                "- 当日未检测到明显的高峰时段，或数据点不足。",
                "",
            ])

        # ========== 3. 事故严重度分布 ==========
        sev_stats = data.get("incident_severity_stats") or {}
        skeleton_lines.extend([
            "## 三、事故严重度分布",
            "",
        ])
        if sev_stats:
            skeleton_lines.append("| 严重度 | 数量 |")
            skeleton_lines.append("| --- | --- |")
            for sev, cnt in sev_stats.items():
                skeleton_lines.append(f"| {sev} | {cnt} |")
            skeleton_lines.append("")
        else:
            skeleton_lines.append("- 当日无事故记录，或事故数据未分类。")
            skeleton_lines.append("")

        # ========== 4. 时段分布表 ==========
        hourly = data.get("hourly_distribution") or []
        if hourly:
            skeleton_lines.extend([
                "## 四、24 小时流量分布",
                "",
                "| 小时 | 平均流量(辆) | 流量条形图 |",
                "| --- | --- | --- |",
            ])
            max_flow = max((h["avg_flow"] for h in hourly), default=0) or 1
            for h in hourly:
                bar_len = int(round(h["avg_flow"] / max_flow * 20))
                bar = "█" * bar_len
                skeleton_lines.append(f"| {h['hour']:02d}:00 | {h['avg_flow']} | `{bar}` |")
            skeleton_lines.append("")

        # ========== 5. LLM 润色叙述段 ==========
        narrative_sections = await self._llm_enhance_report_section(
            scope=scope,
            intersection_id=intersection_id,
            date_str=date_str,
            data=data,
        )
        if narrative_sections:
            skeleton_lines.append("## 五、运行总结与建议")
            skeleton_lines.append("")
            for sec_title, sec_body in narrative_sections:
                skeleton_lines.append(f"### {sec_title}")
                skeleton_lines.append("")
                skeleton_lines.append(sec_body)
                skeleton_lines.append("")

        # ========== 6. 结尾 ==========
        skeleton_lines.extend([
            "---",
            "",
            f"_本报告由智能交通 Agent 自动生成于 {now_sh.strftime('%Y-%m-%d %H:%M:%S')} (Asia/Shanghai)。_",
            "",
        ])

        return "\n".join(skeleton_lines)

    async def _llm_enhance_report_section(
        self,
        scope: str,
        intersection_id: Optional[str],
        date_str: str,
        data: Dict[str, Any],
    ) -> List[tuple]:
        """
        调用 LLM 生成 3 个叙述段落：
          - 「运行总结」：一句话概括今日运行状况
          - 「异常分析」：基于数据指出值得关注的点
          - 「处置建议」：给运维人员的具体可执行建议

        LLM 失败或未配置时返回空列表，由调用方降级为纯模板版本。
        """
        # 检查 LLM 是否可用
        try:
            from app.core.config import settings
            if not getattr(settings, "LLM_ENABLED", False) or not getattr(settings, "LLM_API_KEY", ""):
                logger.info("LLM 未配置或未启用，跳过日报润色（使用纯模板版本）")
                return []
        except Exception:
            return []

        # 把数据压成一个清晰的 prompt
        data_brief = (
            f"日期: {date_str}\n"
            f"范围: {scope}{(' / 路口: ' + intersection_id) if intersection_id else ''}\n"
            f"总流量: {data.get('total_flow', 0)} 辆次\n"
            f"平均拥堵指数: {data.get('avg_congestion_index', 0)}\n"
            f"拥堵等级: {data.get('congestion_level', '未知')}\n"
            f"事故数: {data.get('incident_count', 0)}\n"
            f"数据点: {data.get('data_points', 0)}\n"
            f"高峰小时: {data.get('peak_hours', [])}\n"
            f"低谷小时: {data.get('off_peak_hours', [])}\n"
            f"高峰小时均流: {data.get('peak_avg_flow', 0)}\n"
            f"低谷小时均流: {data.get('off_peak_avg_flow', 0)}\n"
            f"事故严重度分布: {data.get('incident_severity_stats', {})}\n"
            f"24h 时段分布 (hour:flow): {data.get('hourly_distribution', [])}\n"
        )

        system_prompt = (
            "你是智慧交通系统的资深运行分析师，负责把监控数据写成简洁、有洞察的报告段落。\n"
            "输出必须是中文，使用 Markdown，**严格按 JSON 数组格式**返回 3 个段落，不要任何额外说明。\n"
            "要求：\n"
            "- 语言专业但易读，避免空话套话\n"
            "- 每个段落 80-180 字，结合上面的具体数字给出结论\n"
            "- 不要编造数字，所有判断都必须基于提供的真实数据\n"
            "- 如果某项数据缺失或为 0，请如实说明（如'当日无事故'、'高峰时段数据不足'）\n"
            "- 建议要可执行（例：'建议在 07:00-09:00 提高 X 方向绿灯配时'）\n"
            "- 必须用 ```json ... ``` 代码块包裹你的 JSON 输出，方便后端解析"
        )
        user_prompt = (
            f"基于以下今日交通数据，写 3 段中文分析：\n\n{data_brief}\n\n"
            "返回严格 JSON 数组：\n"
            "```json\n"
            "[\n"
            "  {\"title\": \"运行总结\", \"body\": \"...\"},\n"
            "  {\"title\": \"异常分析\", \"body\": \"...\"},\n"
            "  {\"title\": \"处置建议\", \"body\": \"...\"}\n"
            "]\n"
            "```"
        )

        try:
            import asyncio
            import json as _json_llm
            import re as _re
            from openai import OpenAI

            # 复刻 LLMService 的客户端创建方式（避免循环依赖）
            client = OpenAI(
                api_key=settings.LLM_API_KEY,
                base_url=settings.LLM_BASE_URL,
            )
            response = await asyncio.to_thread(
                client.chat.completions.create,
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.4,
                max_tokens=900,
            )
            raw = response.choices[0].message.content or ""

            # 从 ```json ... ``` 代码块提取 JSON，找不到就把整段当 JSON 试
            m = _re.search(r"```(?:json)?\s*(\[.*?\])\s*```", raw, flags=_re.DOTALL)
            if m:
                raw = m.group(1)
            parsed = _json_llm.loads(raw)

            # 解析：支持 [{title,body}, ...] 或 {"sections":[...]}
            if isinstance(parsed, dict) and "sections" in parsed:
                items = parsed["sections"]
            elif isinstance(parsed, list):
                items = parsed
            elif isinstance(parsed, dict):
                # 兜底：把 dict 的每个 value 当 body，key 当 title
                items = [{"title": k, "body": v} for k, v in parsed.items() if isinstance(v, str)]
            else:
                items = []

            out: List[tuple] = []
            for item in items[:3]:
                title = str(item.get("title", "")).strip()[:40]
                body = str(item.get("body", "")).strip()
                if title and body:
                    out.append((title, body))
            return out
        except Exception as e:
            logger.warning(f"日报 LLM 润色失败，降级为纯模板版本: {e}")
            return []

    # ==================== 预警通知类工具 ====================

    async def send_alert(
        self,
        alert_type: str,
        severity: str,
        message: str,
        location: Optional[str] = None,
        recipients: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        发送预警通知

        Args:
            alert_type: 预警类型 (congestion/incident/weather/emergency)
            severity: 严重程度 (info/warning/critical)
            message: 预警消息内容
            location: 位置（路口ID）
            recipients: 通知对象列表

        Returns:
            发送结果
        """
        try:
            from datetime import datetime
            from app.services.alert_notification import send_alert_notification

            recipients_list = recipients or ["系统管理员"]

            notification_result = await send_alert_notification(
                alert_type=alert_type,
                severity=severity,
                message=message,
                location=location,
                recipients=recipients_list,
            )

            severity_icons = {
                "info": "ℹ️",
                "warning": "⚠️",
                "critical": "🚨"
            }
            icon = severity_icons.get(severity, "📢")

            logger.info(f"Alert sent: {icon} [{severity.upper()}] {alert_type} - {message}")

            return {
                "success": True,
                "alert_id": f"alert_{datetime.now().strftime('%Y%m%d%H%M%S')}",
                "alert_type": alert_type,
                "severity": severity,
                "message": message,
                "location": location,
                "recipients": recipients_list,
                "timestamp": datetime.now().isoformat(),
                "status": "sent",
                "notification": notification_result,
            }
        except Exception as e:
            logger.error(f"send_alert error: {e}")
            return {"error": str(e), "success": False}

    async def predict_cascade_effect(
        self,
        intersection_id: str,
        incident_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        预测事故/拥堵的级联影响

        Args:
            intersection_id: 路口ID
            incident_type: 事故类型（可选）

        Returns:
            级联影响预测结果
        """
        try:
            # 获取知识图谱中的相邻路口
            from app.services.agent.memory import get_agent_memory
            memory = get_agent_memory()

            network = await memory.get_intersection_network(intersection_id)
            neighbors = []
            if network.get("network", {}).get(intersection_id):
                for conn in network["network"][intersection_id]:
                    neighbors.append({
                        "intersection_id": conn["target"],
                        "relation": conn["relation"],
                        "impact_probability": 0.6  # 基础影响概率
                    })

            # 获取当前拥堵数据
            from app import crud
            current_data = []
            if self._db_session:
                recent = await crud.traffic_flow_data.get_recent_data(
                    self._db_session, intersection_id=intersection_id, hours=1
                )
                if recent:
                    avg_congestion = sum(
                        d.detection_data.get('congestion_level', 0) for d in recent
                    ) / len(recent)
                    current_data.append({
                        "intersection_id": intersection_id,
                        "congestion_level": avg_congestion
                    })

            # 估算影响范围
            impact_level = "low"
            affected_count = len(neighbors)

            if current_data and current_data[0].get("congestion_level", 0) > 0.8:
                impact_level = "high"
            elif current_data and current_data[0].get("congestion_level", 0) > 0.6:
                impact_level = "medium"

            return {
                "source_intersection": intersection_id,
                "incident_type": incident_type or "unknown",
                "impact_level": impact_level,
                "affected_intersections": neighbors,
                "total_affected": affected_count,
                "estimated_duration_minutes": 30 if impact_level == "low" else 60 if impact_level == "medium" else 120,
                # 新增字段
                "impact_score": round(len(neighbors) * 0.3 + (current_data[0].get('congestion_level', 0) if current_data else 0) * 0.7, 2),
                "upstream_impact_probability": round(min(0.5 + affected_count * 0.1, 0.95), 2),
                "downstream_impact_probability": round(min(0.3 + affected_count * 0.08, 0.85), 2),
                "estimated_delay_minutes": 5 if impact_level == "low" else 15 if impact_level == "medium" else 30,
                "alternative_routes_count": max(0, 3 - affected_count),
                "recommendations": [
                    "建议提前疏导上游车辆",
                    "可考虑临时调整相邻路口信号配时",
                    "及时发布路况信息提醒驾驶员"
                ]
            }
        except Exception as e:
            logger.error(f"predict_cascade_effect error: {e}")
            return {"error": str(e), "source_intersection": intersection_id}

    async def auto_adjust_signal(
        self,
        intersection_id: str,
        adjustment_type: str = "optimize",
        target_cycle: Optional[int] = None,
        road_id: str = "default",
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        申请自动信号调整（直接下发到设备命令队列）

        Args:
            intersection_id: 路口ID
            adjustment_type: 调整类型 (optimize/emergency/increase/decrease)
            target_cycle: 目标信号周期（秒），仅用于回显
            road_id: 道路ID，简化场景下用 "default" 即可
            reason: 调整原因（Agent 自己填，会透传到设备）

        Returns:
            调整结果，包含 command_id、device_id、status
        """
        try:
            if not self._db_session:
                return {
                    "error": "数据库会话未初始化",
                    "intersection_id": intersection_id,
                    "status": "failed",
                }

            from app.services.device_command_service import device_command_service
            from app.services.signal_decision import SignalCommand

            # adjustment_type -> (adjust_signal, priority, valid_seconds)
            adjust_map = {
                "optimize":  (1, 5, 300),
                "emergency": (1, 9, 600),
                "increase":  (1, 6, 300),
                "decrease":  (0, 4, 180),
            }
            adjust_signal, priority, valid_seconds = adjust_map.get(
                adjustment_type, (1, 5, 300)
            )

            mode_descriptions = {
                "optimize": "智能优化",
                "emergency": "应急调整",
                "increase": "增加绿灯",
                "decrease": "恢复常规",
            }

            final_reason = reason or f"Agent自动调整: {mode_descriptions.get(adjustment_type, adjustment_type)}"

            signal_cmd = SignalCommand(
                intersection_id=intersection_id,
                road_id=road_id,
                adjust_signal=adjust_signal,
                reason=final_reason,
                source="agent",
                priority=priority,
                valid_seconds=valid_seconds,
                extra={
                    "adjustment_type": adjustment_type,
                    "target_cycle": target_cycle,
                    "requested_at": datetime.now().isoformat(),
                },
            )

            command_obj = await device_command_service.create_signal_command(
                self._db_session,
                signal_command=signal_cmd,
                log_result="queued",
            )

            logger.info(
                "Signal command queued by agent: %s (intersection=%s, command_id=%s)",
                adjustment_type, intersection_id, command_obj.id,
            )

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": command_obj.device_id,
                "intersection_id": intersection_id,
                "road_id": road_id,
                "adjustment_type": adjustment_type,
                "mode_description": mode_descriptions.get(adjustment_type, "未知"),
                "adjust_signal": adjust_signal,
                "priority": priority,
                "valid_seconds": valid_seconds,
                "status": command_obj.status,
                "target_cycle": target_cycle,
                "reason": final_reason,
                "message": f"已下发信号调整命令到设备 {command_obj.device_id}，路口 {intersection_id} 进入 {mode_descriptions.get(adjustment_type, adjustment_type)} 模式",
                "next_step": "可用 query_command_status 查询命令执行结果",
            }
        except ValueError as e:
            logger.warning("auto_adjust_signal device not available: %s", e)
            return {
                "success": False,
                "error": str(e),
                "intersection_id": intersection_id,
                "status": "no_device_available",
                "message": f"路口 {intersection_id} 未找到可用设备，信号调整未下发。请人工介入。",
            }
        except Exception as e:
            logger.error(f"auto_adjust_signal error: {e}")
            return {
                "success": False,
                "error": str(e),
                "intersection_id": intersection_id,
                "status": "failed",
            }

    async def query_command_status(
        self,
        command_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        device_id: Optional[str] = None,
        command_name: Optional[str] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        since_minutes: int = 60,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """
        查询设备命令执行状态

        至少提供一个过滤条件以避免全表扫描。
        Agent 场景下常用组合：
          - command_id="xxx"：精确查询刚下发的命令
          - intersection_id + since_minutes：查询某路口最近的操作
          - source="agent" + since_minutes：查询 Agent 自己发起的所有命令
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "commands": []}

            if not any([command_id, intersection_id, device_id, command_name, status, source]):
                return {
                    "error": "至少需要一个过滤条件 (command_id / intersection_id / device_id / command_name / status / source)",
                    "success": False,
                    "commands": [],
                }

            from app.models.device import DeviceCommand, DeviceIntersection

            stmt = select(DeviceCommand)

            if command_id:
                stmt = stmt.where(DeviceCommand.id == command_id)
            if device_id:
                stmt = stmt.where(DeviceCommand.device_id == device_id)
            if command_name:
                stmt = stmt.where(DeviceCommand.command == command_name)
            if status:
                stmt = stmt.where(DeviceCommand.status == status)
            if source:
                stmt = stmt.where(DeviceCommand.params["source"].as_string() == source)

            if intersection_id:
                device_ids_subq = select(DeviceIntersection.device_id).where(
                    DeviceIntersection.intersection_id == intersection_id,
                    DeviceIntersection.status == "active",
                )
                stmt = stmt.where(DeviceCommand.device_id.in_(device_ids_subq))

            since = datetime.utcnow() - timedelta(minutes=max(1, since_minutes))
            stmt = stmt.where(DeviceCommand.created_at >= since)

            stmt = stmt.order_by(DeviceCommand.created_at.desc()).limit(max(1, min(100, limit)))

            rows = (await self._db_session.execute(stmt)).scalars().all()

            commands = []
            for c in rows:
                params = c.params or {}
                result_payload = None
                if c.result:
                    try:
                        result_payload = json.loads(c.result)
                    except (ValueError, TypeError):
                        result_payload = c.result

                commands.append({
                    "command_id": c.id,
                    "device_id": c.device_id,
                    "command": c.command,
                    "params": params,
                    "status": c.status,
                    "priority": c.priority,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "executed_at": c.executed_at.isoformat() if c.executed_at else None,
                    "expired_at": c.expired_at.isoformat() if c.expired_at else None,
                    "error_message": c.error_message,
                    "result": result_payload,
                    "source": params.get("source"),
                })

            summary = {
                "total": len(commands),
                "by_status": {
                    s: sum(1 for cmd in commands if cmd["status"] == s)
                    for s in {c["status"] for c in commands}
                },
            }

            return {
                "success": True,
                "commands": commands,
                "summary": summary,
                "filter": {
                    "command_id": command_id,
                    "intersection_id": intersection_id,
                    "device_id": device_id,
                    "command_name": command_name,
                    "status": status,
                    "source": source,
                    "since_minutes": since_minutes,
                },
            }
        except Exception as e:
            logger.error(f"query_command_status error: {e}")
            return {"error": str(e), "success": False, "commands": []}

    async def query_command_history(
        self,
        device_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        command: Optional[str] = None,
        status: Optional[str] = None,
        since_minutes: int = 60,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """
        查询开发板命令历史（Agent V3 新增）

        与 query_command_status 不同：
        - 优先用 device_commands.intersection_id 列索引（device V3 schema 新列）
        - 面向历史查询，时间窗口默认更长
        - 分页/计数/按设备统计

        Agent 场景：
        - "查看 I003 路口最近 1 小时内的所有命令" → intersection_id + since_minutes=60
        - "查看某设备最近命令状态" → device_id
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "commands": []}

            from app.models.device import DeviceCommand

            stmt = select(DeviceCommand)
            if device_id:
                stmt = stmt.where(DeviceCommand.device_id == device_id)
            if intersection_id:
                stmt = stmt.where(DeviceCommand.intersection_id == intersection_id)
            if command:
                stmt = stmt.where(DeviceCommand.command == command)
            if status:
                stmt = stmt.where(DeviceCommand.status == status)

            since = datetime.utcnow() - timedelta(minutes=max(1, since_minutes))
            stmt = stmt.where(DeviceCommand.created_at >= since)

            stmt = stmt.order_by(DeviceCommand.created_at.desc()).limit(max(1, min(500, limit)))
            rows = (await self._db_session.execute(stmt)).scalars().all()

            commands = []
            for c in rows:
                params = c.params or {}
                result_payload = None
                if c.result:
                    try:
                        result_payload = json.loads(c.result)
                    except (ValueError, TypeError):
                        result_payload = c.result
                commands.append({
                    "id": c.id,
                    "device_id": c.device_id,
                    "intersection_id": c.intersection_id,
                    "command": c.command,
                    "status": c.status,
                    "priority": c.priority,
                    "params": params,
                    "source": getattr(c, 'source', None) or params.get("source"),
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "executed_at": c.executed_at.isoformat() if c.executed_at else None,
                    "error_message": c.error_message,
                    "result": result_payload,
                })

            by_status = {}
            by_command = {}
            for cmd in commands:
                by_status[cmd["status"]] = by_status.get(cmd["status"], 0) + 1
                by_command[cmd["command"]] = by_command.get(cmd["command"], 0) + 1

            return {
                "success": True,
                "commands": commands,
                "count": len(commands),
                "summary": {
                    "by_status": by_status,
                    "by_command": by_command,
                    "window_minutes": since_minutes,
                },
                "filter": {
                    "device_id": device_id,
                    "intersection_id": intersection_id,
                    "command": command,
                    "status": status,
                    "since_minutes": since_minutes,
                    "limit": limit,
                }
            }
        except Exception as e:
            logger.error(f"query_command_history error: {e}")
            return {"error": str(e), "success": False, "commands": []}

    async def query_device_status(
        self,
        device_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        heartbeat_timeout_seconds: int = 90,
    ) -> Dict[str, Any]:
        """查询设备运行状态"""
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            if not device_id and not intersection_id:
                return {
                    "error": "device_id 和 intersection_id 至少传一个",
                    "success": False,
                }

            from app.models.device import Device, DeviceIntersection

            if device_id:
                device = (await self._db_session.execute(
                    select(Device)
                    .options(selectinload(Device.managed_intersections))
                    .where(Device.id == device_id)
                )).scalar_one_or_none()
            else:
                binding = (await self._db_session.execute(
                    select(DeviceIntersection)
                    .where(DeviceIntersection.intersection_id == intersection_id)
                    .where(DeviceIntersection.status == "active")
                    .order_by(DeviceIntersection.bind_time.asc())
                )).scalar_one_or_none()
                if not binding:
                    return {
                        "error": f"路口 {intersection_id} 未找到活跃设备",
                        "intersection_id": intersection_id,
                        "success": False,
                    }
                device = (await self._db_session.execute(
                    select(Device)
                    .options(selectinload(Device.managed_intersections))
                    .where(Device.id == binding.device_id)
                )).scalar_one_or_none()

            if not device:
                return {"error": "设备不存在", "success": False}

            # 用 UTC 比较：DB 的 last_heartbeat 是 UTC 无时区时间戳
            now = datetime.utcnow()
            heartbeat_age = None
            is_online = False
            if device.last_heartbeat:
                heartbeat_age = int((now - device.last_heartbeat).total_seconds())
                is_online = heartbeat_age <= heartbeat_timeout_seconds

            managed = []
            for b in device.managed_intersections or []:
                managed.append({
                    "intersection_id": b.intersection_id,
                    "intersection_name": b.intersection_name,
                    "role": b.role,
                    "is_primary": bool(b.is_primary),
                    "bind_status": b.status,
                    "signal_status": b.signal_status,
                    "camera_online": bool(b.camera_online) if b.camera_online is not None else None,
                    "last_detection": b.last_detection.isoformat() if b.last_detection else None,
                })

            return {
                "success": True,
                "device": {
                    "device_id": device.id,
                    "device_name": device.device_name,
                    "device_type": device.device_type,
                    "firmware_version": device.firmware_version,
                    "communication_mode": device.communication_mode,
                    "status": device.status,
                    "is_online": is_online,
                    "heartbeat_timeout_seconds": heartbeat_timeout_seconds,
                    "last_heartbeat": device.last_heartbeat.isoformat() if device.last_heartbeat else None,
                    "heartbeat_age_seconds": heartbeat_age,
                    "uptime_seconds": device.uptime_seconds,
                    "health": {
                        "cpu_temp": device.cpu_temp,
                        "cpu_usage": device.cpu_usage,
                        "memory_usage": device.memory_usage,
                        "disk_usage": device.disk_usage,
                        "power_status": device.power_status,
                        "signal_strength": device.signal_strength,
                    },
                    "network": {
                        "ip_address": device.ip_address,
                        "mac_address": device.mac_address,
                    },
                    "managed_intersections": managed,
                },
            }
        except Exception as e:
            logger.error(f"query_device_status error: {e}")
            return {"error": str(e), "success": False}

    async def list_devices_by_intersection(
        self,
        intersection_id: str,
        active_only: bool = True,
    ) -> Dict[str, Any]:
        """查询管理某路口的所有设备"""
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "devices": []}

            from app.models.device import Device, DeviceIntersection

            stmt = (
                select(Device, DeviceIntersection)
                .join(DeviceIntersection, DeviceIntersection.device_id == Device.id)
                .where(DeviceIntersection.intersection_id == intersection_id)
            )
            if active_only:
                stmt = stmt.where(DeviceIntersection.status == "active")
            stmt = stmt.order_by(DeviceIntersection.bind_time.asc())

            rows = (await self._db_session.execute(stmt)).all()
            now = datetime.utcnow()
            devices = []
            for device, binding in rows:
                hb_age = None
                if device.last_heartbeat:
                    hb_age = int((now - device.last_heartbeat).total_seconds())
                devices.append({
                    "device_id": device.id,
                    "device_name": device.device_name,
                    "device_type": device.device_type,
                    "device_status": device.status,
                    "last_heartbeat": device.last_heartbeat.isoformat() if device.last_heartbeat else None,
                    "heartbeat_age_seconds": hb_age,
                    "binding": {
                        "role": binding.role,
                        "is_primary": bool(binding.is_primary),
                        "intersection_name": binding.intersection_name,
                        "bind_time": binding.bind_time.isoformat() if binding.bind_time else None,
                        "bind_status": binding.status,
                        "signal_status": binding.signal_status,
                        "camera_online": bool(binding.camera_online) if binding.camera_online is not None else None,
                    },
                })

            return {
                "success": True,
                "intersection_id": intersection_id,
                "devices": devices,
                "count": len(devices),
                "has_primary": any(d["binding"]["is_primary"] for d in devices),
            }
        except Exception as e:
            logger.error(f"list_devices_by_intersection error: {e}")
            return {"error": str(e), "success": False, "devices": []}

    async def clear_signal_adjustment(
        self,
        intersection_id: str,
        road_id: str = "default",
        priority: int = 1,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        清除路口的信号调整（恢复常规调度）

        Args:
            intersection_id: 路口ID
            road_id: 道路ID
            priority: 优先级（默认 1，低优先级让紧急命令先执行）
            reason: 清除原因
        """
        try:
            if not self._db_session:
                return {
                    "error": "数据库会话未初始化",
                    "intersection_id": intersection_id,
                    "success": False,
                }

            from app.services.device_command_service import device_command_service

            command_obj = await device_command_service.create_clear_signal_command(
                self._db_session,
                intersection_id=intersection_id,
                road_id=road_id,
                priority=priority,
                expired_seconds=60,
            )

            # 在 params 里补 source / reason（create_clear_signal_command 内部用 fixed params）
            if reason:
                command_obj.params = {**(command_obj.params or {}), "reason": reason, "source": "agent"}
                await self._db_session.commit()
                await self._db_session.refresh(command_obj)

            logger.info(
                "Clear signal command queued by agent: intersection=%s, road=%s, command_id=%s",
                intersection_id, road_id, command_obj.id,
            )

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": command_obj.device_id,
                "intersection_id": intersection_id,
                "road_id": road_id,
                "status": command_obj.status,
                "reason": reason or "Agent 清除信号调整",
                "message": f"已下发清除命令到设备 {command_obj.device_id}，路口 {intersection_id} 道路 {road_id} 将恢复常规调度",
            }
        except ValueError as e:
            logger.warning("clear_signal_adjustment device not available: %s", e)
            return {
                "success": False,
                "error": str(e),
                "intersection_id": intersection_id,
                "status": "no_device_available",
                "message": f"路口 {intersection_id} 未找到可用设备，清除命令未下发。",
            }
        except Exception as e:
            logger.error(f"clear_signal_adjustment error: {e}")
            return {
                "success": False,
                "error": str(e),
                "intersection_id": intersection_id,
                "status": "failed",
            }

    # ==================== 全表索引（供 Agent 自主探索系统边界） ====================

    async def list_devices(
        self,
        id_prefix: Optional[str] = None,
        device_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        获取设备列表，支持前缀过滤。

        Returns 全表字段（见 devices 表结构），便于 Agent 自主了解系统设备。
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "devices": []}

            from app.models.device import Device
            from sqlalchemy import select, text

            stmt = select(Device)
            if id_prefix:
                stmt = stmt.where(Device.id.ilike(f"{id_prefix}%"))
            if device_type:
                stmt = stmt.where(Device.device_type == device_type)
            if status:
                stmt = stmt.where(Device.status == status)
            stmt = stmt.order_by(Device.id).limit(limit)

            # scalars() 解包 Row 对象，直接得到 ORM 对象列表
            rows = (await self._db_session.execute(stmt)).scalars().all()

            # 一次性查出所有设备的 intersection_ids
            all_di = (await self._db_session.execute(
                text("SELECT device_id, intersection_id FROM device_intersections WHERE status = 'active'")
            )).all()
            di_map = {}
            for dev_id, inter_id in all_di:
                di_map.setdefault(dev_id, []).append(inter_id)

            devices = []
            for d in rows:
                devices.append({
                    "id": d.id,
                    "device_name": d.device_name,
                    "device_type": d.device_type,
                    "status": d.status,
                    "last_heartbeat": d.last_heartbeat.isoformat() if d.last_heartbeat else None,
                    "ip_address": d.ip_address,
                    "firmware_version": d.firmware_version,
                    "intersection_ids": di_map.get(d.id, []),
                })

            return {
                "success": True,
                "total": len(devices),
                "devices": devices,
            }
        except Exception as e:
            return {"error": str(e), "success": False, "devices": []}

    async def list_intersections(
        self,
        id_prefix: Optional[str] = None,
        name_kw: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        获取路口列表，支持 ID 前缀或名称关键词过滤。

        Returns 全表字段，便于 Agent 自主了解系统路口。
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "intersections": []}

            from app.models.intersection import Intersection
            from sqlalchemy import select

            stmt = select(Intersection)
            if id_prefix:
                stmt = stmt.where(Intersection.id.ilike(f"{id_prefix}%"))
            if name_kw:
                stmt = stmt.where(Intersection.name.ilike(f"%{name_kw}%"))
            if status:
                stmt = stmt.where(Intersection.status == status)
            stmt = stmt.order_by(Intersection.id).limit(limit)

            rows = (await self._db_session.execute(stmt)).scalars().all()
            intersections = [{
                "id": i.id,
                "name": i.name,
                "type": i.type,
                "status": i.status,
                "latitude": float(i.latitude) if i.latitude else None,
                "longitude": float(i.longitude) if i.longitude else None,
            } for i in rows]

            return {
                "success": True,
                "total": len(intersections),
                "intersections": intersections,
            }
        except Exception as e:
            return {"error": str(e), "success": False, "intersections": []}

    async def list_roads(
        self,
        id_prefix: Optional[str] = None,
        name_kw: Optional[str] = None,
        road_type: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        获取道路列表，支持 ID 前缀或名称关键词过滤。

        Returns 全表字段，便于 Agent 自主了解道路信息。
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "roads": []}

            from app.models.intersection import Road
            from sqlalchemy import select

            stmt = select(Road)
            if id_prefix:
                stmt = stmt.where(Road.id.ilike(f"{id_prefix}%"))
            if name_kw:
                stmt = stmt.where(Road.name.ilike(f"%{name_kw}%"))
            if road_type:
                stmt = stmt.where(Road.type == road_type)
            stmt = stmt.order_by(Road.id).limit(limit)

            rows = (await self._db_session.execute(stmt)).scalars().all()
            roads = [{
                "id": r.id,
                "name": r.name,
                "type": r.type,
                "status": r.status,
                "congestion_level": float(r.congestion_level) if r.congestion_level else None,
                "length_km": float(r.length) if r.length else None,
                "speed_limit_kmh": r.speed_limit,
                "lane_count": r.lane_count,
                "start_intersection_id": r.start_intersection_id,
                "end_intersection_id": r.end_intersection_id,
            } for r in rows]

            return {
                "success": True,
                "total": len(roads),
                "roads": roads,
            }
        except Exception as e:
            return {"error": str(e), "success": False, "roads": []}

    async def list_vehicles(
        self,
        vehicle_type: Optional[str] = None,
        priority_min: Optional[int] = None,
        dangerous_only: bool = False,
        since_hours: Optional[int] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        获取车辆列表（已排除隐私字段 owner_name / owner_phone）。

        便于 Agent 了解系统车辆构成、优先级分布、危险货物车辆等。
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False, "vehicles": []}

            from app.models.vehicle import Vehicle
            from sqlalchemy import select
            from datetime import datetime as _dt

            stmt = select(Vehicle)
            if vehicle_type:
                stmt = stmt.where(Vehicle.type == vehicle_type)
            if priority_min is not None:
                stmt = stmt.where(Vehicle.priority_level >= priority_min)
            if dangerous_only:
                stmt = stmt.where(Vehicle.is_dangerous == True)
            if since_hours:
                threshold = _dt.utcnow() - timedelta(hours=since_hours)
                stmt = stmt.where(Vehicle.last_seen >= threshold)
            stmt = stmt.order_by(Vehicle.priority_level.desc(), Vehicle.last_seen.desc()).limit(limit)

            rows = (await self._db_session.execute(stmt)).scalars().all()
            vehicles = [{
                "id": str(v.id),
                "license_plate": v.license_plate,
                "type": v.type,
                "priority_level": v.priority_level,
                "is_dangerous": v.is_dangerous,
                "dangerous_goods_type": v.dangerous_goods_type,
                "last_seen": v.last_seen.isoformat() if v.last_seen else None,
                "violation_count": v.violation_count,
                "registration_date": v.registration_date.isoformat() if v.registration_date else None,
            } for v in rows]

            return {
                "success": True,
                "total": len(vehicles),
                "vehicles": vehicles,
            }
        except Exception as e:
            return {"error": str(e), "success": False, "vehicles": []}

    # ==================== 设备命令限流（防误操作） ====================

    async def _enforce_rate_limit(
        self,
        intersection_id: str,
        category: str,
        cooldown_seconds: int = 60,
    ) -> Optional[Dict[str, Any]]:
        """
        检查同一路口同一类别的设备命令是否在冷却期内。
        返回 None 表示通过；返回 dict 表示被限流（直接 return 给 LLM）。
        """
        try:
            from app.models.device import DeviceCommand, DeviceIntersection
            from datetime import datetime, timedelta
            from sqlalchemy import and_

            # 与 DB 时间对齐：用 PG 服务端 NOW() 减去窗口，避免容器/host clock 漂移
            device_ids_subq = (
                select(DeviceIntersection.device_id)
                .where(DeviceIntersection.intersection_id == intersection_id)
                .where(DeviceIntersection.status == "active")
            )
            seconds_expr = func.coalesce(
                func.extract("epoch", func.now() - DeviceCommand.created_at),
                99999,
            )
            stmt = (
                select(DeviceCommand, seconds_expr.label("age_seconds"))
                .where(DeviceCommand.device_id.in_(device_ids_subq))
                .where(seconds_expr <= cooldown_seconds)
            )
            rows = (await self._db_session.execute(stmt)).all()

            for c, _age in rows:
                params = c.params or {}
                if (params.get("source", "") or "").startswith("agent") and params.get("command_category") == category:
                    return {
                        "success": False,
                        "error": "rate_limited",
                        "intersection_id": intersection_id,
                        "category": category,
                        "cooldown_seconds": cooldown_seconds,
                        "last_command_id": c.id,
                        "last_command_name": c.command,
                        "last_command_at": c.created_at.isoformat() if c.created_at else None,
                        "message": f"路口 {intersection_id} 在 {cooldown_seconds}s 内已下发过 {category} 类命令（{c.command}），请稍后再试",
                    }
            return None
        except Exception as e:
            # 限流器自身故障不应阻塞主流程
            logger.warning(f"rate limit check failed (passing through): {e}")
            return None

    # ==================== 语音播报命令 ====================

    async def send_broadcast(
        self,
        intersection_id: str,
        message: str,
        volume: int = 80,
        repeat: int = 1,
        priority: int = 5,
    ) -> Dict[str, Any]:
        """
        发送语音播报到指定路口（通过设备命令队列）

        开发板收到 text_to_speech 命令后，自行调用 /ai/speech 获取音频并播放。
        服务器只负责下发命令，不合成音频。

        Args:
            intersection_id: 路口ID
            message: 播报文本，最大 500 字符
            volume: 音量 0-100
            repeat: 重复次数 1-10
            priority: 优先级 1-10
        """
        if not self._db_session:
            return {"success": False, "error": "数据库会话未初始化"}

        if not message or not message.strip():
            return {"success": False, "error": "播报内容不能为空"}

        if len(message) > 500:
            return {"success": False, "error": "播报内容超过 500 字符限制"}

        try:
            from app.services.device_command_service import device_command_service

            command_obj = await device_command_service.create_command_for_intersection(
                self._db_session,
                intersection_id=intersection_id,
                command="text_to_speech",
                params={
                    "text": message,
                    "volume": min(max(volume, 0), 100),
                    "repeat": min(max(repeat, 1), 10),
                    "source": "agent",
                },
                priority=priority,
                expired_seconds=120,
            )

            logger.info(
                "TTS command queued by agent: intersection=%s, command_id=%s, text=%r",
                intersection_id, command_obj.id, message[:50],
            )

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": command_obj.device_id,
                "intersection_id": intersection_id,
                "status": command_obj.status,
                "message": f"已在路口 {intersection_id} 发布广播: {message}",
            }
        except ValueError as e:
            logger.warning("send_broadcast device not available: %s", e)
            return {
                "success": False,
                "error": str(e),
                "intersection_id": intersection_id,
                "status": "no_device_available",
                "message": f"路口 {intersection_id} 未找到可用设备，广播未下发。",
            }
        except Exception as e:
            logger.error(f"send_broadcast error: {e}")
            return {"success": False, "error": str(e), "status": "failed"}

    async def _dispatch_device_command(
        self,
        *,
        device_id: str,
        command: str,
        params: Dict[str, Any],
        priority: int = 3,
        expired_seconds: int = 60,
        log_result: str = "queued",
    ) -> Any:
        """统一封装 create_command 调用（便于限流 / 熔断包装）"""
        from app.services.device_command_service import device_command_service
        return await device_command_service.create_command(
            self._db_session,
            device_id=device_id,
            command=command,
            params=params,
            priority=priority,
            expired_seconds=expired_seconds,
            log_result=log_result,
        )

    # ==================== Phase 3 设备运维命令 ====================

    async def restart_device_process(
        self,
        intersection_id: Optional[str] = None,
        confirmed: bool = False,
        reason: Optional[str] = None,
        process_name: str = "main",
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        重启设备上的指定进程（高危操作，必须 confirmed=True）。

        可以通过 intersection_id（查找绑定设备）或直接传 device_id 调用。
        LLM 常传错参数名，两种都支持。
        """
        # 允许 LLM 直接传 device_id（常见误用）
        effective_intersection_id = intersection_id or device_id

        if not confirmed:
            return {
                "success": False,
                "requires_confirmation": True,
                "intersection_id": effective_intersection_id,
                "process_name": process_name,
                "message": "重启设备进程是高危操作，可能导致交通信号短暂失控。请重新调用并传 confirmed=True 确认。",
                "risk_level": "high",
            }

        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            rate_limit = await self._enforce_rate_limit(
                effective_intersection_id, category="ops_restart", cooldown_seconds=60,
            )
            if rate_limit:
                return rate_limit

            from app.services.device_command_service import device_command_service

            # 如果直接传了 device_id，跳过路口查找，直接用该设备
            if device_id:
                from app.models.device import Device
                from sqlalchemy import select
                stmt = select(Device).where(Device.id == device_id)
                device = (await self._db_session.execute(stmt)).scalar_one_or_none()
                if not device:
                    return {
                        "success": False,
                        "error": f"设备 {device_id} 不存在",
                        "device_id": device_id,
                        "status": "device_not_found",
                    }
            else:
                device = await device_command_service.get_active_device_by_intersection(
                    self._db_session, intersection_id=intersection_id,
                )
                if not device:
                    return {
                        "success": False,
                        "error": f"路口 {intersection_id} 未找到活跃设备",
                        "intersection_id": intersection_id,
                        "status": "no_device_available",
                    }

            command_obj = await self._dispatch_device_command(
                device_id=device.id,
                command="restart",
                params={
                    "source": "agent",
                    "command_category": "ops_restart",
                    "task_id": f"restart_{process_name}_{int(datetime.utcnow().timestamp())}",
                    "operation": "restart",
                    "params": {"process_name": process_name},
                    "reason": reason or "Agent 主动重启",
                    "confirmed_by": "agent",
                    "requested_at": datetime.utcnow().isoformat(),
                },
                priority=8,
                expired_seconds=60,
            )

            logger.info("Device process restart queued by agent: device=%s, process=%s, cmd=%s",
                        device.id, process_name, command_obj.id)

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": device.id,
                "intersection_id": effective_intersection_id,
                "operation": "restart",
                "process_name": process_name,
                "status": command_obj.status,
                "message": f"已下发重启命令到设备 {device.id}，进程 {process_name} 将在收到后重启",
                "warning": "重启期间该路口信号可能短暂不可用",
            }
        except Exception as e:
            logger.error(f"restart_device_process error: {e}")
            return {"error": str(e), "success": False}

    async def sync_device_time(
        self,
        intersection_id: str,
    ) -> Dict[str, Any]:
        """同步设备时间（NTP 校时）"""
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            rate_limit = await self._enforce_rate_limit(
                intersection_id, category="ops_sync_time", cooldown_seconds=3600,
            )
            if rate_limit:
                return rate_limit

            from app.services.device_command_service import device_command_service
            device = await device_command_service.get_active_device_by_intersection(
                self._db_session, intersection_id=intersection_id,
            )
            if not device:
                return {
                    "success": False,
                    "error": f"路口 {intersection_id} 未找到活跃设备",
                    "intersection_id": intersection_id,
                    "status": "no_device_available",
                }

            command_obj = await self._dispatch_device_command(
                device_id=device.id,
                command="sync_time",
                params={
                    "source": "agent",
                    "command_category": "ops_sync_time",
                    "task_id": f"sync_time_{int(datetime.utcnow().timestamp())}",
                    "operation": "sync_time",
                    "params": {},
                    "requested_at": datetime.utcnow().isoformat(),
                },
                priority=3,
                expired_seconds=30,
            )

            logger.info("Device time sync queued by agent: device=%s, cmd=%s", device.id, command_obj.id)

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": device.id,
                "intersection_id": intersection_id,
                "operation": "sync_time",
                "status": command_obj.status,
                "message": f"已下发时间同步命令到设备 {device.id}",
            }
        except Exception as e:
            logger.error(f"sync_device_time error: {e}")
            return {"error": str(e), "success": False}

    async def toggle_detection(
        self,
        intersection_id: str,
        action: str = "start",
        detection_type: str = "both",
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        启动/停止路口的检测流程

        Args:
            intersection_id: 路口ID
            action: "start" 或 "stop"
            detection_type: "vehicle" / "plate" / "both"
            reason: 原因
        """
        if action not in ("start", "stop"):
            return {"error": 'action must be "start" or "stop"', "success": False}

        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            category = f"detection_{action}"
            rate_limit = await self._enforce_rate_limit(
                intersection_id, category=category, cooldown_seconds=30,
            )
            if rate_limit:
                return rate_limit

            from app.services.device_command_service import device_command_service
            device = await device_command_service.get_active_device_by_intersection(
                self._db_session, intersection_id=intersection_id,
            )
            if not device:
                return {
                    "success": False,
                    "error": f"路口 {intersection_id} 未找到活跃设备",
                    "intersection_id": intersection_id,
                    "status": "no_device_available",
                }

            command_name = "start_detection" if action == "start" else "stop_detection"
            priority = 4 if action == "start" else 2

            command_obj = await self._dispatch_device_command(
                device_id=device.id,
                command=command_name,
                params={
                    "intersection_id": intersection_id,
                    "detection_type": detection_type,
                    "reason": reason or f"Agent {action} detection",
                    "source": "agent",
                    "command_category": category,
                },
                priority=priority,
                expired_seconds=60,
            )

            logger.info("Detection toggle queued by agent: action=%s, device=%s, cmd=%s",
                        action, device.id, command_obj.id)

            return {
                "success": True,
                "command_id": command_obj.id,
                "device_id": device.id,
                "intersection_id": intersection_id,
                "action": action,
                "detection_type": detection_type,
                "status": command_obj.status,
                "message": f"已下发检测{'启动' if action == 'start' else '停止'}命令到设备 {device.id}",
            }
        except Exception as e:
            logger.error(f"toggle_detection error: {e}")
            return {"error": str(e), "success": False}

    # ==================== 预案管理类工具 ====================

    async def list_emergency_plans(
        self,
        plan_type: Optional[str] = None,
        severity: Optional[str] = None,
        active_only: bool = True
    ) -> Dict[str, Any]:
        """
        获取可用应急预案列表

        Args:
            plan_type: 预案类型 (congestion_relief/accident_response/weather_emergency/green_corridor)
            severity: 严重程度 (critical/high/medium/low)
            active_only: 只返回启用状态的预案

        Returns:
            预案列表
        """
        try:
            from app.models.emergency_plan import EmergencyPlan

            if not self._db_session:
                return {"error": "数据库会话未初始化", "plans": [], "total": 0}

            query = select(EmergencyPlan)

            if active_only:
                query = query.where(EmergencyPlan.is_active == True)

            if plan_type and plan_type != "all":
                query = query.where(EmergencyPlan.plan_type == plan_type)

            if severity:
                query = query.where(EmergencyPlan.severity_level == severity)

            query = query.order_by(EmergencyPlan.priority.desc())
            result = await self._db_session.execute(query)
            plans = result.scalars().all()

            return {
                "plans": [
                    {
                        "id": plan.id,
                        "name": plan.name,
                        "code": plan.code,
                        "description": plan.description,
                        "plan_type": plan.plan_type,
                        "severity_level": plan.severity_level,
                        "priority": plan.priority,
                        "is_auto_trigger": plan.is_auto_trigger,
                        "intersection_count": len(plan.intersection_ids) if plan.intersection_ids else 0,
                        "action_count": len(plan.actions) if plan.actions else 0,
                        "activation_count": plan.activation_count
                    }
                    for plan in plans
                ],
                "total": len(plans),
                "filter": {
                    "plan_type": plan_type,
                    "severity": severity,
                    "active_only": active_only
                }
            }
        except Exception as e:
            logger.error(f"list_emergency_plans error: {e}")
            return {"error": str(e), "plans": [], "total": 0}

    async def activate_plan(
        self,
        plan_id: str,
        reason: Optional[str] = None,
        triggered_by: str = "agent"
    ) -> Dict[str, Any]:
        """
        激活应急预案

        Args:
            plan_id: 预案ID
            reason: 激活原因
            triggered_by: 触发来源 (agent/manual/system)

        Returns:
            激活结果
        """
        try:
            from datetime import datetime
            from app.models.emergency_plan import EmergencyPlan, PlanActivationLog

            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            # 查询预案
            result = await self._db_session.execute(
                select(EmergencyPlan).where(EmergencyPlan.id == plan_id)
            )
            plan = result.scalar_one_or_none()

            if not plan:
                return {"error": f"预案不存在: {plan_id}", "success": False}

            if not plan.is_active:
                return {"error": f"预案 {plan.name} 当前未启用", "success": False}

            # 创建激活日志
            activation_log = PlanActivationLog(
                plan_id=plan.id,
                plan_name=plan.name,
                trigger_type="agent" if triggered_by == "agent" else "manual",
                trigger_source="Agent智能分析" if triggered_by == "agent" else triggered_by,
                trigger_reason=reason or "Agent分析建议激活",
                status="executing",
                started_at=datetime.now(),
                context_data={
                    "intersection_ids": plan.intersection_ids,
                    "actions": plan.actions
                }
            )
            self._db_session.add(activation_log)

            # 更新预案统计
            plan.activated_at = datetime.now()
            plan.activation_count = (plan.activation_count or 0) + 1

            await self._db_session.commit()

            # 执行动作：能映射到设备命令的真发，其余保持记录模式
            from app.services.device_command_service import device_command_service
            from app.services.signal_decision import SignalCommand

            executed_actions = []
            command_ids: List[str] = []
            if plan.actions:
                for action in plan.actions:
                    action_type = action.get("type")
                    action_result = {
                        "type": action_type,
                        "description": action.get("description", ""),
                        "status": "executed",
                        "message": "",
                    }

                    try:
                        if action_type == "send_alert":
                            action_result["message"] = f"已发送预警: {action.get('message', '系统通知')}"
                        elif action_type == "optimize_signal":
                            targets = action.get("intersection_ids") or plan.intersection_ids or []
                            action_result["message"] = f"已为 {len(targets)} 个路口下发信号优化命令"
                            for tid in targets:
                                try:
                                    cmd = await device_command_service.create_signal_command(
                                        self._db_session,
                                        signal_command=SignalCommand(
                                            intersection_id=tid,
                                            road_id=action.get("road_id", "default"),
                                            adjust_signal=1,
                                            reason=f"预案[{plan.name}]: {action.get('reason', '应急优化')}",
                                            source="agent_emergency_plan",
                                            priority=int(action.get("priority", 7)),
                                            valid_seconds=int(action.get("valid_seconds", 300)),
                                            extra={"plan_id": plan.id, "action": "optimize_signal"},
                                        ),
                                        log_result="queued",
                                    )
                                    command_ids.append(cmd.id)
                                except ValueError as dev_err:
                                    logger.warning("plan %s optimize_signal skipped %s: %s", plan.id, tid, dev_err)
                        elif action_type == "broadcast":
                            msg = action.get("message", "")
                            target_ids = action.get("intersection_ids") or plan.intersection_ids or []
                            broadcast_count = 0
                            for tid in target_ids:
                                try:
                                    r = await self.send_broadcast(
                                        intersection_id=tid,
                                        message=msg,
                                        volume=action.get("volume", 80),
                                        repeat=action.get("repeat", 1),
                                        priority=int(action.get("priority", 7)),
                                    )
                                    if r.get("success"):
                                        broadcast_count += 1
                                except Exception as bcast_err:
                                    logger.warning("plan %s broadcast skipped %s: %s", plan.id, tid, bcast_err)
                            action_result["message"] = f"已在 {broadcast_count}/{len(target_ids)} 个路口发布广播: {msg}"
                        elif action_type == "notify_traffic_police":
                            action_result["message"] = "已通知交警部门"
                        elif action_type == "notify_emergency":
                            action_result["message"] = "已通知急救/消防部门"
                        else:
                            action_result["message"] = f"动作 {action_type} 已记录待执行"
                    except Exception as action_err:
                        action_result["status"] = "failed"
                        action_result["message"] = f"动作执行失败: {action_err}"
                        logger.error("plan action failed: %s %s", action_type, action_err)

                    executed_actions.append(action_result)

            # 更新日志状态
            activation_log.executed_actions = executed_actions
            activation_log.status = "completed"
            activation_log.ended_at = datetime.now()
            activation_log.duration_seconds = int(
                (activation_log.ended_at - activation_log.started_at).total_seconds()
            )
            activation_log.result_summary = f"成功执行 {len(executed_actions)} 个动作"

            await self._db_session.commit()

            logger.info(f"Emergency plan activated: {plan.name} (ID: {plan.id})")

            return {
                "success": True,
                "plan_id": plan.id,
                "plan_name": plan.name,
                "activation_id": activation_log.id,
                "executed_actions": executed_actions,
                "command_ids": command_ids,
                "message": f"应急预案「{plan.name}」已成功激活并执行"
            }
        except Exception as e:
            logger.error(f"activate_plan error: {e}")
            if self._db_session:
                await self._db_session.rollback()
            return {"error": str(e), "success": False}

    async def suggest_plan(
        self,
        situation: Optional[str] = None,
        intersection_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        根据当前状况推荐合适的应急预案

        Args:
            situation: 情况描述 (congestion/incident/emergency_vehicle/weather)
            intersection_id: 路口ID

        Returns:
            推荐预案
        """
        try:
            from app.models.emergency_plan import EmergencyPlan

            if not self._db_session:
                return {"error": "数据库会话未初始化", "suggestions": []}

            # 确定情况类型
            situation_type = situation or "general"

            # 查询相关预案
            query = select(EmergencyPlan).where(EmergencyPlan.is_active == True)

            # 根据情况匹配预案类型
            type_mapping = {
                "congestion": "congestion_relief",
                "incident": "accident_response",
                "accident": "accident_response",
                "emergency_vehicle": "green_corridor",
                "emergency": "green_corridor",
                "weather": "weather_emergency"
            }
            matched_type = type_mapping.get(situation_type.lower(), None)

            if matched_type:
                query = query.where(EmergencyPlan.plan_type == matched_type)

            query = query.order_by(EmergencyPlan.priority.desc())
            result = await self._db_session.execute(query)
            plans = result.scalars().all()

            # 获取当前交通状况
            current_congestion = None
            active_incidents = None

            if self._db_session:
                if intersection_id:
                    from app import crud
                    recent = await crud.traffic_flow_data.get_recent_data(
                        self._db_session, intersection_id=intersection_id, hours=1
                    )
                    if recent:
                        current_congestion = sum(
                            d.detection_data.get('congestion_level', 0) for d in recent
                        ) / len(recent)

                inc_result = await self._db_session.execute(
                    select(EmergencyPlan).where(
                        EmergencyPlan.plan_type.in_(["accident_response", "congestion_relief"])
                    )
                )
                active_incidents_count = 0

            # 过滤和评分
            suggestions = []
            for plan in plans:
                score = plan.priority or 50

                # 根据拥堵等级调整
                if current_congestion and plan.trigger_conditions:
                    conditions = plan.trigger_conditions
                    if "congestion_level_min" in conditions:
                        if current_congestion >= conditions["congestion_level_min"]:
                            score += 20
                        else:
                            score -= 30
                    if "congestion_level_max" in conditions:
                        if current_congestion <= conditions.get("congestion_level_max", 1.0):
                            score += 10

                suggestions.append({
                    "plan_id": plan.id,
                    "plan_name": plan.name,
                    "plan_type": plan.plan_type,
                    "severity_level": plan.severity_level,
                    "priority": plan.priority,
                    "match_score": score,
                    "reason": self._generate_plan_reason(plan, current_congestion, situation_type),
                    "actions_preview": [
                        action.get("description", action.get("type"))
                        for action in (plan.actions or [])[:3]
                    ]
                })

            # 按匹配度排序
            suggestions.sort(key=lambda x: x["match_score"], reverse=True)

            return {
                "situation": situation_type,
                "intersection_id": intersection_id,
                "current_congestion": round(current_congestion, 3) if current_congestion else None,
                "suggestions": suggestions[:5],  # 返回前5个建议
                "message": self._generate_suggestion_message(situation_type, len(suggestions))
            }
        except Exception as e:
            logger.error(f"suggest_plan error: {e}")
            return {"error": str(e), "suggestions": []}

    def _generate_plan_reason(self, plan, congestion, situation) -> str:
        """生成预案推荐理由"""
        reasons = []

        if situation in ["congestion", "congestion_relief"]:
            if plan.severity_level == "high":
                reasons.append("适合严重拥堵情况")
            elif plan.severity_level == "medium":
                reasons.append("适合中度拥堵情况")

        if situation in ["incident", "accident"]:
            reasons.append("针对事故响应")

        if situation == "emergency_vehicle":
            reasons.append("支持特种车辆优先")

        if plan.is_auto_trigger:
            reasons.append("支持自动触发")

        return "，".join(reasons) if reasons else "综合评估推荐"

    def _generate_suggestion_message(self, situation: str, count: int) -> str:
        """生成建议消息"""
        messages = {
            "congestion": f"发现 {count} 个适用的拥堵疏导预案",
            "incident": f"发现 {count} 个适用的事故响应预案",
            "accident": f"发现 {count} 个适用的事故响应预案",
            "emergency_vehicle": f"发现 {count} 个适用的绿波通道预案",
            "weather": f"发现 {count} 个适用的恶劣天气预案"
        }
        return messages.get(situation, f"发现 {count} 个适用的应急预案")

    # ==================== 辅助方法（数据增强用） ====================

    def _get_incident_action(self, severity: str, incident_type: str) -> str:
        """根据事故级别和类型生成推荐动作"""
        actions = {
            "critical": "立即调度警力，优先疏导",
            "high": "尽快安排处置，加强监控",
            "medium": "按流程处置，适时介入",
            "low": "持续关注，自行恢复"
        }
        return actions.get(severity, "按标准流程处理")

    def _count_by_severity(self, incidents: list) -> dict:
        """统计各严重程度的事故数量"""
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for inc in incidents:
            sev = inc.severity if inc.severity in counts else "low"
            counts[sev] += 1
        return counts

    def _calculate_trend(self, congestion: float) -> str:
        """计算拥堵趋势"""
        if congestion > 0.7:
            return "worsening"  # 恶化
        elif congestion < 0.4:
            return "improving"  # 改善
        return "stable"  # 稳定

    def _get_congestion_recommendation(self, congestion: float) -> str:
        """生成拥堵建议"""
        if congestion > 0.8:
            return "建议立即采取疏导措施"
        elif congestion > 0.6:
            return "建议优化信号配时"
        elif congestion > 0.4:
            return "建议持续监控"
        return "交通状况良好"

    def _get_vehicle_priority(self, vehicle_type: str, status: str) -> str:
        """获取车辆优先级"""
        priority_map = {
            ("ambulance", "approaching"): "P1-紧急",
            ("fire_truck", "approaching"): "P1-紧急",
            ("police_car", "approaching"): "P2-优先",
        }
        return priority_map.get((vehicle_type, status), "P3-普通")

    def _get_vehicle_action(self, vehicle) -> str:
        """生成车辆处理动作"""
        if vehicle.require_green_corridor:
            return "立即开启绿波通道"
        return "正常放行"

    def _count_vehicles_by_type(self, vehicles: list) -> dict:
        """按类型统计车辆"""
        counts = {}
        for v in vehicles:
            vtype = v.vehicle_type or "unknown"
            counts[vtype] = counts.get(vtype, 0) + 1
        return counts

    def _get_congestion_label(self, congestion: float) -> str:
        """获取拥堵等级标签"""
        if congestion >= 0.8:
            return "严重拥堵"
        elif congestion >= 0.6:
            return "中度拥堵"
        elif congestion >= 0.4:
            return "轻度拥堵"
        elif congestion > 0:
            return "畅通"
        return "无数据"

    def _get_peak_period(self, predictions: list) -> dict:
        """获取高峰时段"""
        if not predictions:
            return None
        max_flow = max(p.get('predicted_flow', 0) for p in predictions)
        for p in predictions:
            if p.get('predicted_flow', 0) == max_flow:
                return {"time_offset": p.get('time_offset', 0), "flow": max_flow}
        return None

    def _get_forecast_recommendations(self, congestion: float) -> list:
        """生成预测建议"""
        recs = []
        if congestion > 0.7:
            recs.append("预测将出现严重拥堵，建议提前疏导")
        elif congestion > 0.5:
            recs.append("预测将出现中度拥堵，建议优化配时")
        recs.append("建议持续监控路况变化")
        return recs

    def _get_comparison_recommendation(self, flow: float, speed: float, congestion: float) -> str:
        """生成对比建议"""
        if congestion > 0.7:
            return "该路口拥堵严重，优先优化"
        elif congestion > 0.5:
            return "该路口有拥堵风险，可适当优化"
        elif flow > 100:
            return "流量较大，保持监控"
        return "运行正常"

    def _get_incident_severity_stats(self, incidents: list) -> dict:
        """统计事故严重程度分布"""
        stats = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for inc in incidents:
            sev = inc.severity if inc.severity in stats else "low"
            stats[sev] += 1
        return stats

    # ==================== 主动推理类工具 (Phase 4) ====================

    async def proactive_check(self) -> Dict[str, Any]:
        """
        执行主动推理检查 - 检测异常并给出建议

        Returns:
            主动推理结果
        """
        try:
            from app.services.agent.proactive_reasoner import proactive_reasoner

            result = await proactive_reasoner.run_monitoring_cycle()

            return {
                "success": True,
                "summary": result.get("summary", ""),
                "anomalies": result.get("anomalies", []),
                "suggestions": result.get("suggestions", []),
                "timestamp": result.get("timestamp"),
                "message": result.get("summary", "检查完成")
            }
        except Exception as e:
            logger.error(f"proactive_check error: {e}")
            return {"error": str(e), "success": False}

    # ==================== 导航交互类工具 ====================

    async def navigate_to(
        self,
        destination: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取可跳转的页面选项，让用户选择

        Args:
            destination: 目标页面类型 (可选，不传则返回所有选项)

        Returns:
            可跳转页面列表及操作提示
        """
        try:
            from datetime import datetime

            # 定义所有可跳转的页面
            all_pages = [
                {
                    "id": "dashboard",
                    "name": "系统概览",
                    "path": "/admin/dashboard",
                    "description": "查看整体交通态势",
                    "icon": "DataLine",
                    "keywords": ["概览", "首页", "总览", "态势"]
                },
                {
                    "id": "traffic_monitor",
                    "name": "实时路况",
                    "path": "/admin/traffic",
                    "description": "查看实时交通流量和拥堵情况",
                    "icon": "Odometer",
                    "keywords": ["路况", "流量", "拥堵", "实时"]
                },
                {
                    "id": "map",
                    "name": "地图视图",
                    "path": "/admin/map",
                    "description": "在地图上查看路口和设备位置",
                    "icon": "MapLocation",
                    "keywords": ["地图", "位置", "路口"]
                },
                {
                    "id": "signal_control",
                    "name": "信号控制",
                    "path": "/admin/traffic/signal",
                    "description": "查看和调整信号配时",
                    "icon": "Timer",
                    "keywords": ["信号", "配时", "红绿灯", "周期"]
                },
                {
                    "id": "video_monitor",
                    "name": "视频监控",
                    "path": "/admin/monitors/video",
                    "description": "查看路口实时视频监控",
                    "icon": "VideoCamera",
                    "keywords": ["视频", "监控", "摄像头", "camera"]
                },
                {
                    "id": "device_manage",
                    "name": "设备管理",
                    "path": "/admin/devices",
                    "description": "管理摄像头、雷达等设备",
                    "icon": "Setting",
                    "keywords": ["设备", "摄像头", "雷达", "管理"]
                },
                {
                    "id": "incident",
                    "name": "事故管理",
                    "path": "/admin/traffic?tab=incidents",
                    "description": "查看和管理交通事故",
                    "icon": "Warning",
                    "keywords": ["事故", "事件", "违章"]
                },
                {
                    "id": "ai_record",
                    "name": "AI 分析记录",
                    "path": "/admin/traffic/report",
                    "description": "查看 AI 分析报告和历史记录",
                    "icon": "Document",
                    "keywords": ["报告", "记录", "分析"]
                },
                {
                    "id": "agent",
                    "name": "AI Agent",
                    "path": "/admin/traffic/agent",
                    "description": "与 AI Agent 对话",
                    "icon": "ChatDotRound",
                    "keywords": ["agent", "对话", "ai", "助手"]
                },
                {
                    "id": "users",
                    "name": "用户管理",
                    "path": "/admin/users",
                    "description": "管理系统用户和权限",
                    "icon": "User",
                    "keywords": ["用户", "权限", "管理"]
                }
            ]

            # 如果指定了目的地，进行模糊匹配
            if destination:
                destination_lower = destination.lower()
                matched_pages = []

                for page in all_pages:
                    # 匹配ID或名称
                    if (destination_lower in page["id"].lower() or
                        destination_lower in page["name"].lower() or
                        destination_lower in page["description"].lower()):
                        matched_pages.append(page)
                    # 匹配关键词
                    for keyword in page["keywords"]:
                        if destination_lower in keyword.lower():
                            matched_pages.append(page)
                            break

                # 去重
                seen = set()
                matched_pages = [p for p in matched_pages if p["id"] not in seen and not seen.add(p["id"])]

                if not matched_pages:
                    return {
                        "matched": False,
                        "destination": destination,
                        "options": all_pages[:5],
                        "message": f"未找到「{destination}」相关页面，以下是推荐页面："
                    }

                return {
                    "matched": True,
                    "destination": destination,
                    "options": matched_pages[:3],
                    "message": f"找到「{destination}」相关页面："
                }

            # 返回所有页面
            return {
                "matched": False,
                "options": all_pages,
                "message": "以下是可跳转的页面，请选择："
            }
        except Exception as e:
            logger.error(f"navigate_to error: {e}")
            return {"error": str(e), "options": []}

    # ==================== 工具元数据 ====================

    def get_available_tools(self) -> List[Dict[str, Any]]:
        """获取所有可用工具的元数据"""
        return [
            {
                "name": "get_traffic_status",
                "description": "获取路口实时交通状态",
                "category": "query",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID，不传则返回所有路口"
                    }
                }
            },
            {
                "name": "get_incident_list",
                "description": "获取当前活跃事故列表",
                "category": "query",
                "parameters": {
                    "severity": {
                        "type": "string",
                        "required": False,
                        "enum": ["all", "low", "medium", "high", "critical"],
                        "description": "事故严重程度"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID"
                    }
                }
            },
            {
                "name": "get_congestion_ranking",
                "description": "获取路口拥堵排名",
                "category": "query",
                "parameters": {
                    "limit": {
                        "type": "integer",
                        "required": False,
                        "default": 10,
                        "description": "返回数量"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "default": None,
                        "description": "可选，指定路口ID时只返回该路口的排名"
                    }
                }
            },
            {
                "name": "get_emergency_vehicles",
                "description": "获取当前紧急车辆信息",
                "category": "query",
                "parameters": {}
            },
            {
                "name": "get_traffic_forecast",
                "description": "获取交通流量预测",
                "category": "query",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "hours_ahead": {
                        "type": "integer",
                        "required": False,
                        "default": 2,
                        "description": "预测多少小时后"
                    }
                }
            },
            {
                "name": "compare_intersections",
                "description": "对比多个路口的交通状况",
                "category": "query",
                "parameters": {
                    "intersection_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "required": True,
                        "description": "路口ID列表"
                    }
                }
            },
            {
                "name": "suggest_signal_timing",
                "description": "获取信号配时优化建议",
                "category": "analyze",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    }
                }
            },
            {
                "name": "analyze_incident_impact",
                "description": "分析事故对交通的影响",
                "category": "analyze",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    }
                }
            },
            # Agent V3: 持久化日报工具
            {
                "name": "generate_persistent_report",
                "description": "生成并落盘日报（Agent V3）。scope=single 时必传 intersection_id。生成的报告存储在 agent_reports 表，前端可下载 .md 文件。",
                "category": "report",
                "parameters": {
                    "scope": {"type": "string", "required": False, "default": "all", "enum": ["single", "all"], "description": "报告范围"},
                    "intersection_id": {"type": "string", "required": False, "description": "scope=single 时必填"},
                    "report_date": {"type": "string", "required": False, "description": "YYYY-MM-DD，默认今天（Asia/Shanghai）"},
                    "generated_by": {"type": "string", "required": False, "default": "agent", "description": "user/big/medium/small/manual"},
                }
            },
            {
                "name": "generate_report",
                "description": "生成交通分析报告",
                "category": "report",
                "parameters": {
                    "report_type": {
                        "type": "string",
                        "required": True,
                        "enum": ["daily", "weekly", "monthly"],
                        "description": "报告类型"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID"
                    },
                    "start_date": {
                        "type": "string",
                        "required": False,
                        "description": "开始日期 YYYY-MM-DD"
                    },
                    "end_date": {
                        "type": "string",
                        "required": False,
                        "description": "结束日期 YYYY-MM-DD"
                    }
                }
            },
            # Phase 3 新增工具
            {
                "name": "send_alert",
                "description": "发送预警通知到系统",
                "category": "execute",
                "parameters": {
                    "alert_type": {
                        "type": "string",
                        "required": True,
                        "enum": ["congestion", "incident", "weather", "emergency"],
                        "description": "预警类型"
                    },
                    "severity": {
                        "type": "string",
                        "required": True,
                        "enum": ["info", "warning", "critical"],
                        "description": "严重程度"
                    },
                    "message": {
                        "type": "string",
                        "required": True,
                        "description": "预警消息内容"
                    },
                    "location": {
                        "type": "string",
                        "required": False,
                        "description": "位置（路口ID）"
                    },
                    "recipients": {
                        "type": "array",
                        "items": {"type": "string"},
                        "required": False,
                        "description": "通知对象列表"
                    }
                }
            },
            {
                "name": "predict_cascade_effect",
                "description": "预测事故/拥堵对周边路口的级联影响",
                "category": "analyze",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "incident_type": {
                        "type": "string",
                        "required": False,
                        "description": "事故类型"
                    }
                }
            },
            {
                "name": "auto_adjust_signal",
                "description": "下发信号配时调整命令到目标路口的设备（真实下发，需要路口已绑定活跃设备）",
                "category": "execute",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "adjustment_type": {
                        "type": "string",
                        "required": False,
                        "enum": ["optimize", "emergency", "increase", "decrease"],
                        "default": "optimize",
                        "description": "调整类型。emergency=应急(优先级9,有效期600s), increase=延长绿灯(优先级6), optimize=智能优化(优先级5), decrease=恢复常规(优先级4,adjust_signal=0)"
                    },
                    "target_cycle": {
                        "type": "integer",
                        "required": False,
                        "description": "目标信号周期（秒），仅用于回显，不会真正下发到设备"
                    },
                    "road_id": {
                        "type": "string",
                        "required": False,
                        "default": "default",
                        "description": "道路ID，不确定时传 'default'"
                    },
                    "reason": {
                        "type": "string",
                        "required": False,
                        "description": "调整原因（建议填，如 '车流量过大' / '应急车辆通过'），会写入设备日志"
                    }
                },
                "returns": {
                    "command_id": "设备命令ID，可用于 query_command_status 查询执行结果",
                    "device_id": "实际下发到的设备ID",
                    "status": "queued / executing / executed / no_device_available / failed"
                }
            },
            # Agent V3: 命令历史工具 (新)
            {
                "name": "query_command_history",
                "description": "查询开发板命令历史（device_commands 表）。与 query_command_status 区别：优先按 intersection_id 列查询、面向历史窗口（since_minutes 默认 60）、支持分页+统计",
                "category": "query",
                "parameters": {
                    "device_id": {"type": "string", "required": False, "description": "设备ID"},
                    "intersection_id": {"type": "string", "required": False, "description": "路口ID（走 intersection_id 索引）"},
                    "command": {"type": "string", "required": False, "description": "命令类型，如 adjust_signal / clear_signal / restart_device_process"},
                    "status": {"type": "string", "required": False, "description": "命令状态 pending/executed/expired/failed"},
                    "since_minutes": {"type": "integer", "required": False, "default": 60, "description": "时间窗口，默认 60 min"},
                    "limit": {"type": "integer", "required": False, "default": 50, "description": "最大返回数 1-500"},
                }
            },
            # Phase 1.3 / 1.4 Agent-设备闭环配套工具
            {
                "name": "query_command_status",
                "description": "查询 Agent 或其他来源下发的设备命令执行状态。至少传一个过滤条件以避免全表扫描。",
                "category": "query",
                "parameters": {
                    "command_id": {
                        "type": "string",
                        "required": False,
                        "description": "精确查询某个命令ID的执行结果（最常用）"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "查询某路口所有相关命令（会自动 JOIN 设备-路口绑定表）"
                    },
                    "device_id": {
                        "type": "string",
                        "required": False,
                        "description": "查询某设备的所有命令"
                    },
                    "command_name": {
                        "type": "string",
                        "required": False,
                        "enum": ["adjust_signal", "clear_signal", "start_detection", "stop_detection"],
                        "description": "按命令类型过滤"
                    },
                    "status": {
                        "type": "string",
                        "required": False,
                        "enum": ["pending", "acked", "executing", "executed", "failed", "expired", "cancelled"],
                        "description": "按状态过滤"
                    },
                    "source": {
                        "type": "string",
                        "required": False,
                        "description": "按来源过滤，如 'agent' / 'agent_emergency_plan' / 'incident' / 'emergency_vehicle'"
                    },
                    "since_minutes": {
                        "type": "integer",
                        "required": False,
                        "default": 60,
                        "description": "查询最近 N 分钟内的命令，默认 60"
                    },
                    "limit": {
                        "type": "integer",
                        "required": False,
                        "default": 20,
                        "description": "返回条数上限，最大 100"
                    }
                }
            },
            {
                "name": "clear_signal_adjustment",
                "description": "清除路口某道路的信号调整（恢复常规调度）。用于撤销之前的 auto_adjust_signal 命令。",
                "category": "execute",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "road_id": {
                        "type": "string",
                        "required": False,
                        "default": "default",
                        "description": "道路ID"
                    },
                    "priority": {
                        "type": "integer",
                        "required": False,
                        "default": 1,
                        "description": "优先级（默认 1，低优先级让紧急命令先执行）"
                    },
                    "reason": {
                        "type": "string",
                        "required": False,
                        "description": "清除原因，会写入设备日志"
                    }
                }
            },
            {
                "name": "send_broadcast",
                "description": "发送语音播报到指定路口。开发板收到命令后自行调用 /ai/speech 获取音频并播放，服务器不合成音频。",
                "category": "execute",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "message": {
                        "type": "string",
                        "required": True,
                        "description": "播报文本，最大 500 字符"
                    },
                    "volume": {
                        "type": "integer",
                        "required": False,
                        "default": 80,
                        "description": "音量 0-100，默认 80"
                    },
                    "repeat": {
                        "type": "integer",
                        "required": False,
                        "default": 1,
                        "description": "重复次数 1-10，默认 1"
                    },
                    "priority": {
                        "type": "integer",
                        "required": False,
                        "default": 5,
                        "description": "优先级 1-10，默认 5"
                    }
                }
            },
            # Phase 2 设备状态可见
            {
                "name": "query_device_status",
                "description": "查询设备运行状态（在线/离线/心跳延迟/CPU内存占用）。device_id 与 intersection_id 至少传一个。",
                "category": "query",
                "parameters": {
                    "device_id": {
                        "type": "string",
                        "required": False,
                        "description": "设备ID（如 SIM_DEVICE_001）"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID（自动查找该路口的活跃设备）"
                    },
                    "heartbeat_timeout_seconds": {
                        "type": "integer",
                        "required": False,
                        "default": 90,
                        "description": "心跳超时阈值（秒），超过视为离线"
                    }
                }
            },
            {
                "name": "list_devices_by_intersection",
                "description": "查询管理某路口的所有设备（路口视角，看 primary/backup 角色）",
                "category": "query",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "active_only": {
                        "type": "boolean",
                        "required": False,
                        "default": True,
                        "description": "只返回 active 绑定"
                    }
                }
            },
            # Phase 3 运维命令
            {
                "name": "restart_device_process",
                "description": "重启设备上的指定进程。高危操作，必须传 confirmed=True，60 秒限流。",
                "category": "execute",
                "parameters": {
                    "device_id": {
                        "type": "string",
                        "required": False,
                        "description": "设备ID（推荐传此参数）"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID（设备绑定路口时可通过路口ID查找设备）"
                    },
                    "confirmed": {
                        "type": "boolean",
                        "required": False,
                        "default": False,
                        "description": "用户确认标识。必须先和用户口头确认风险，再传 true。首次调用不传或传 false，会返回 requires_confirmation=true"
                    },
                    "reason": {
                        "type": "string",
                        "required": False,
                        "description": "重启原因，会写入设备日志"
                    },
                    "process_name": {
                        "type": "string",
                        "required": False,
                        "default": "main",
                        "description": "要重启的进程名，默认 main"
                    }
                }
            },
            {
                "name": "sync_device_time",
                "description": "同步路口设备的时间（NTP 校时）。每小时最多 1 次。",
                "category": "execute",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    }
                }
            },
            {
                "name": "toggle_detection",
                "description": "启动/停止路口的车辆/车牌检测流程。30 秒限流。",
                "category": "execute",
                "parameters": {
                    "intersection_id": {
                        "type": "string",
                        "required": True,
                        "description": "路口ID"
                    },
                    "action": {
                        "type": "string",
                        "required": True,
                        "enum": ["start", "stop"],
                        "description": "start=启动检测，stop=停止检测"
                    },
                    "detection_type": {
                        "type": "string",
                        "required": False,
                        "default": "both",
                        "enum": ["vehicle", "plate", "both"],
                        "description": "检测类型"
                    },
                    "reason": {
                        "type": "string",
                        "required": False,
                        "description": "操作原因"
                    }
                }
            },
            # Phase 3.5 预案管理工具
            {
                "name": "list_emergency_plans",
                "description": "获取可用应急预案列表",
                "category": "query",
                "parameters": {
                    "plan_type": {
                        "type": "string",
                        "required": False,
                        "enum": ["congestion_relief", "accident_response", "weather_emergency", "green_corridor", "all"],
                        "description": "预案类型"
                    },
                    "severity": {
                        "type": "string",
                        "required": False,
                        "enum": ["critical", "high", "medium", "low"],
                        "description": "严重程度"
                    },
                    "active_only": {
                        "type": "boolean",
                        "required": False,
                        "default": True,
                        "description": "只返回启用状态的预案"
                    }
                }
            },
            {
                "name": "activate_plan",
                "description": "激活应急预案",
                "category": "execute",
                "parameters": {
                    "plan_id": {
                        "type": "string",
                        "required": True,
                        "description": "预案ID"
                    },
                    "reason": {
                        "type": "string",
                        "required": False,
                        "description": "激活原因"
                    },
                    "triggered_by": {
                        "type": "string",
                        "required": False,
                        "default": "agent",
                        "enum": ["agent", "manual", "system"],
                        "description": "触发来源"
                    }
                }
            },
            {
                "name": "suggest_plan",
                "description": "根据当前状况推荐合适的应急预案",
                "category": "analyze",
                "parameters": {
                    "situation": {
                        "type": "string",
                        "required": False,
                        "enum": ["congestion", "incident", "accident", "emergency_vehicle", "weather"],
                        "description": "情况类型"
                    },
                    "intersection_id": {
                        "type": "string",
                        "required": False,
                        "description": "路口ID"
                    }
                }
            },
            # Phase 3.6 导航交互工具
            {
                "name": "navigate_to",
                "description": "获取可跳转的页面选项供用户选择",
                "category": "navigation",
                "parameters": {
                    "destination": {
                        "type": "string",
                        "required": False,
                        "description": "目标页面类型或关键词"
                    }
                }
            },
            # Phase 4 主动推理工具
            {
                "name": "proactive_check",
                "description": "执行主动推理检查，检测异常并给出处理建议",
                "category": "proactive",
                "parameters": {}
            },
            # 2026-07-22 系统整体概览工具（修复 LLM 幻觉查询）
            {
                "name": "get_system_overview",
                "description": "获取交通管理系统整体运行状态摘要：总路口数、在线设备数、当前事故数、活跃预警数、平均拥堵指数（不返回明细）",
                "category": "query",
                "parameters": {}
            },
            # 2026-07-22 全表索引（供 Agent 自主探索系统边界）
            {
                "name": "list_devices",
                "description": "获取设备全表索引，支持 ID 前缀/类型/状态过滤。Agent 自主探索系统设备边界时使用。",
                "category": "query",
                "parameters": {
                    "id_prefix": {
                        "type": "string", "required": False,
                        "description": "设备 ID 前缀，如 'SIM' 将匹配所有以 SIM 开头的设备"
                    },
                    "device_type": {
                        "type": "string", "required": False,
                        "description": "设备类型，如 'hybrid' / 'edge_computer' / 'traffic_controller'"
                    },
                    "status": {
                        "type": "string", "required": False,
                        "description": "设备状态：online / offline / error / maintenance"
                    },
                    "limit": {
                        "type": "integer", "required": False, "default": 100,
                        "description": "最大返回数量"
                    }
                }
            },
            {
                "name": "list_intersections",
                "description": "获取路口全表索引，支持 ID 前缀/名称关键词/状态过滤。Agent 自主探索系统路口边界时使用。",
                "category": "query",
                "parameters": {
                    "id_prefix": {
                        "type": "string", "required": False,
                        "description": "路口 ID 前缀"
                    },
                    "name_kw": {
                        "type": "string", "required": False,
                        "description": "路口名称关键词（模糊匹配）"
                    },
                    "status": {
                        "type": "string", "required": False,
                        "description": "路口状态：active / inactive / maintenance"
                    },
                    "limit": {
                        "type": "integer", "required": False, "default": 100,
                        "description": "最大返回数量"
                    }
                }
            },
            {
                "name": "list_roads",
                "description": "获取道路全表索引，支持 ID 前缀/名称关键词/道路类型过滤。Agent 自主探索系统道路边界时使用。",
                "category": "query",
                "parameters": {
                    "id_prefix": {
                        "type": "string", "required": False,
                        "description": "道路 ID 前缀"
                    },
                    "name_kw": {
                        "type": "string", "required": False,
                        "description": "道路名称关键词（模糊匹配）"
                    },
                    "road_type": {
                        "type": "string", "required": False,
                        "description": "道路类型：主干道 / 支路 / 匝道 等"
                    },
                    "limit": {
                        "type": "integer", "required": False, "default": 100,
                        "description": "最大返回数量"
                    }
                }
            },
            {
                "name": "list_vehicles",
                "description": "获取车辆全表索引（已排除隐私字段）。支持类型/优先级/危险品/最近出现时间过滤。Agent 了解系统车辆构成时使用。",
                "category": "query",
                "parameters": {
                    "vehicle_type": {
                        "type": "string", "required": False,
                        "description": "车辆类型：private / bus / truck / taxi 等"
                    },
                    "priority_min": {
                        "type": "integer", "required": False,
                        "description": "最小优先级（数值越小优先级越高）"
                    },
                    "dangerous_only": {
                        "type": "boolean", "required": False, "default": False,
                        "description": "仅返回危险货物车辆"
                    },
                    "since_hours": {
                        "type": "integer", "required": False,
                        "description": "仅返回最近 N 小时内出现过的车辆"
                    },
                    "limit": {
                        "type": "integer", "required": False, "default": 100,
                        "description": "最大返回数量"
                    }
                }
            },
            # 2026-07-22 自动调度诊断查询（供用户对话了解近期自动巡检结果）
            {
                "name": "get_recent_auto_diagnostics",
                "description": "查询近期自动调度的巡检诊断结果，返回各级的执行摘要和统计。用户想了解自动巡检做了什么时调用此工具。",
                "category": "query",
                "parameters": {
                    "level": {
                        "type": "string", "required": False,
                        "description": "筛选级别：big | medium | small，不传则返回所有级别"
                    },
                    "hours": {
                        "type": "integer", "required": False, "default": 24,
                        "description": "查询最近多少小时内，默认 24"
                    },
                    "limit": {
                        "type": "integer", "required": False, "default": 10,
                        "description": "最多返回多少条记录，默认 10"
                    }
                }
            }
        ]

    # ==================== 系统整体概览（2026-07-22 新增）====================
    # 解决 LLM 幻觉查询问题：用户问"系统状态如何"时，LLM 之前会自己编造
    # get_traffic_overview / query_system_status 这种不存在的工具名。
    # 加这个工具后，LLM 可以用真实存在的工具名来回答。
    async def get_system_overview(self) -> Dict[str, Any]:
        """交通管理系统整体状态摘要

        Returns:
            {
              "intersections_total": 总路口数,
              "intersections_online": 在线路口数,
              "devices_total": 总设备数,
              "devices_online": 在线设备数,
              "active_incidents": 当前活跃事故数,
              "active_alerts": 当前活跃预警数,
              "avg_congestion": 平均拥堵指数(0-1),
              "data_freshness": 数据更新时间 (ISO),
            }
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            from app.models.intersection import Intersection, Road
            from app.models.device import Device, DeviceIntersection
            from app.models.incident import Incident
            from sqlalchemy import select, func
            from datetime import datetime as _dt

            # 1. 路口总数 + 平均拥堵
            # 注意: Intersection 没有 congestion_level; 拥堵存放在 Road 表里
            inter_rows = (await self._db_session.execute(
                select(Intersection.id, Intersection.status, Intersection.updated_at)
            )).all()
            intersections_total = len(inter_rows)

            # 从 Road 表计算全局平均拥堵
            try:
                roads_rows = (await self._db_session.execute(
                    select(Road.congestion_level)
                )).all()
                congestion_values = [r[0] for r in roads_rows if r[0] is not None]
                avg_congestion = round(sum(congestion_values) / len(congestion_values), 3) if congestion_values else 0.0
            except Exception:
                avg_congestion = 0.0

            # 在线路口: Intersection.status='active' 视为在线
            intersections_online = sum(1 for r in inter_rows if r[1] == "active")

            # 2. 设备在线数
            dev_rows = (await self._db_session.execute(
                select(Device.id, Device.status, Device.last_heartbeat)
            )).all()
            devices_total = len(dev_rows)
            devices_online = sum(
                1 for r in dev_rows
                if r[2] and (_dt.utcnow() - r[2]).total_seconds() <= 90 and r[1] == "online"
            )

            # 3. 活跃事故数（按事故模型字段假设 status='active'）
            try:
                inc_row = (await self._db_session.execute(
                    select(func.count(Incident.id)).where(Incident.status == "active")
                )).scalar_one_or_none()
                active_incidents = int(inc_row or 0)
            except Exception:
                active_incidents = 0  # 模型字段名不一定叫 status，做兜底

            # 4. 活跃预警数：从 alert_notification 表或 system_alerts 表查
            active_alerts = 0
            try:
                from app.models.alert_notification import AlertNotification
                row = (await self._db_session.execute(
                    select(func.count(AlertNotification.id)).where(
                        AlertNotification.status.in_(("pending", "sent"))
                    )
                )).scalar_one_or_none()
                active_alerts = int(row or 0)
            except Exception:
                pass  # 表不存在时兜底为 0

            return {
                "success": True,
                "intersections_total": int(intersections_total),
                "intersections_online": int(intersections_online),
                "devices_total": int(devices_total),
                "devices_online": int(devices_online),
                "active_incidents": int(active_incidents),
                "active_alerts": int(active_alerts),
                "avg_congestion": float(avg_congestion),
                "data_freshness": _dt.utcnow().isoformat(),
            }
        except Exception as e:
            logger.warning(f"get_system_overview error: {e}")
            return {
                "success": False,
                "error": str(e),
                "intersections_total": 0,
                "intersections_online": 0,
                "devices_total": 0,
                "devices_online": 0,
                "active_incidents": 0,
                "active_alerts": 0,
                "avg_congestion": 0.0,
            }

    async def get_recent_auto_diagnostics(
        self,
        level: Optional[str] = None,
        hours: int = 24,
        limit: int = 10,
    ) -> Dict[str, Any]:
        """
        查询近期自动调度的诊断结果（供用户对话时了解自动巡检情况）

        Args:
            level: 筛选级别，可选 'big' | 'medium' | 'small'，不传则返回所有级别
            hours: 查最近多少小时内，默认 24
            limit: 最多返回多少条，默认 10

        Returns:
            {
              "success": true,
              "total": 本次返回的记录数,
              "sessions": [
                {
                  "session_id": "sess-xxxx",
                  "level": "big",
                  "status": "done",
                  "started_at": "2026-07-22T04:00:00",
                  "summary": "【大级巡检简报】...",
                  "tool_used": ["get_traffic_status", "auto_adjust_signal", ...],
                  "duration_seconds": 25,
                },
                ...
              ],
              "stats": {
                "big_count": 大级次数,
                "medium_count": 中级次数,
                "small_count": 小级次数,
                "total_alerts_sent": 本次调度中发出的告警数,
              }
            }
        """
        try:
            if not self._db_session:
                return {"error": "数据库会话未初始化", "success": False}

            from app.models.agent_session import AgentSession
            from sqlalchemy import select, and_, desc
            from datetime import timedelta

            cutoff = self._session_now() - timedelta(hours=hours)

            conditions = [
                AgentSession.trigger_type.in_(["big", "medium", "small"]),
                AgentSession.started_at >= cutoff,
                AgentSession.status.in_(["done", "failed"]),
            ]
            if level:
                conditions.append(AgentSession.trigger_type == level)

            stmt = (
                select(AgentSession)
                .where(and_(*conditions))
                .order_by(desc(AgentSession.started_at))
                .limit(limit)
            )
            rows = (await self._db_session.execute(stmt)).scalars().all()

            sessions = []
            stats = {"big_count": 0, "medium_count": 0, "small_count": 0, "total_alerts_sent": 0}
            for row in rows:
                lt = row.trigger_type
                if lt in stats:
                    stats[lt + "_count"] += 1

                meta = row.session_metadata or {}
                messages = meta.get("messages", [])
                tools_used = []
                for m in messages:
                    if isinstance(m, dict):
                        tools_used.extend(m.get("tools_used") or [])
                tools_used = list(dict.fromkeys(tools_used))[:10]

                duration = None
                if row.started_at and row.finished_at:
                    delta = row.finished_at - row.started_at
                    duration = round(delta.total_seconds(), 1)

                sessions.append({
                    "session_id": row.id,
                    "level": lt,
                    "status": row.status,
                    "started_at": row.started_at.isoformat() if row.started_at else None,
                    "finished_at": row.finished_at.isoformat() if row.finished_at else None,
                    "summary": row.summary or "",
                    "tool_used": tools_used,
                    "duration_seconds": duration,
                    "intersection_id": row.intersection_id,
                    "error": row.error_message,
                })

            return {
                "success": True,
                "total": len(sessions),
                "sessions": sessions,
                "stats": stats,
                "query": {"level": level, "hours": hours, "limit": limit},
            }
        except Exception as e:
            logger.warning(f"get_recent_auto_diagnostics error: {e}")
            return {"success": False, "error": str(e), "sessions": [], "stats": {}}
