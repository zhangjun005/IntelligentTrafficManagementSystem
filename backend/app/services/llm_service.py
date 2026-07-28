"""
LLM 智能决策服务
基于 Sophnet API (Qwen3-Next-80B-A3B-Instruct)
"""
import asyncio
import json
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMService:
    """LLM 服务类"""

    def __init__(self):
        self.client = None
        self.model = settings.LLM_MODEL
        self.cloud_enabled = settings.LLM_ENABLED and bool(settings.LLM_API_KEY)
        self.edge_enabled = settings.EDGE_LLM_ENABLED
        self.enabled = self.cloud_enabled or self.edge_enabled

        if self.cloud_enabled:
            try:
                from openai import OpenAI
                self.client = OpenAI(
                    api_key=settings.LLM_API_KEY,
                    base_url=settings.LLM_BASE_URL
                )
                logger.info(f"LLM Service initialized with model: {self.model}")
            except ImportError:
                logger.warning("OpenAI SDK not installed. LLM features will be disabled.")
                self.cloud_enabled = False
                self.enabled = self.edge_enabled
            except Exception as e:
                logger.error(f"Failed to initialize LLM client: {e}")
                self.cloud_enabled = False
                self.enabled = self.edge_enabled

    # ========== 数据获取方法 ==========

    async def _get_traffic_status(self, intersection_id: Optional[str], db: AsyncSession) -> Dict:
        """获取交通状态"""
        try:
            from app.models.intersection import Intersection

            query = select(Intersection).order_by(Intersection.id)
            if intersection_id:
                query = query.where(Intersection.id == intersection_id)

            result = await db.execute(query)
            intersections = result.scalars().all()

            status_list = []
            for intersection in intersections:
                status_list.append({
                    "id": str(intersection.id),
                    "name": intersection.name,
                    "type": intersection.type,
                    "location": {
                        "lat": float(intersection.latitude) if intersection.latitude else None,
                        "lng": float(intersection.longitude) if intersection.longitude else None
                    }
                })

            return {"intersections": status_list, "total": len(status_list)}
        except Exception as e:
            logger.error(f"Error getting traffic status: {e}")
            return {"error": str(e), "intersections": [], "total": 0}

    async def _get_active_incidents(self, db: AsyncSession) -> Dict:
        """获取活跃事故"""
        try:
            from app.models.incident import Incident

            result = await db.execute(
                select(Incident).where(Incident.status.in_(["active", "acknowledged", "resolving"]))
            )
            incidents = result.scalars().all()

            return {
                "incidents": [
                    {
                        "id": str(inc.id),
                        "type": inc.incident_type,
                        "severity": inc.severity,
                        "status": inc.status,
                        "impact_level": inc.impact_level,
                        "intersection_id": str(inc.intersection_id) if inc.intersection_id else None
                    }
                    for inc in incidents
                ],
                "total": len(incidents)
            }
        except Exception as e:
            logger.error(f"Error getting active incidents: {e}")
            return {"error": str(e), "incidents": [], "total": 0}

    async def _get_traffic_forecast(self, intersection_id: str, hours_ahead: int, db: AsyncSession) -> Dict:
        """获取交通预测"""
        try:
            from app.services.prediction_hybrid import traffic_predictor
            from app import crud

            # 获取最近的车流数据
            flow_data = await crud.traffic_flow_data.get_recent_data(
                db, intersection_id=intersection_id, hours=1
            )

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
                )
                avg_flow = sum(p.get('predicted_flow', 0) for p in predictions) / len(predictions) if predictions else 50
                avg_congestion = sum(p.get('congestion_level', 0) for p in predictions) / len(predictions) if predictions else 0.5
            else:
                avg_flow = 50
                avg_congestion = 0.5

            return {
                "intersection_id": str(intersection_id),
                "hours_ahead": hours_ahead,
                "predicted_congestion": avg_congestion,
                "confidence": 0.8,
                "message": "基于历史数据预测"
            }
        except Exception as e:
            logger.error(f"Error getting traffic forecast: {e}")
            return {
                "intersection_id": str(intersection_id),
                "hours_ahead": hours_ahead,
                "predicted_congestion": 0.5,
                "confidence": 0.5,
                "error": str(e)
            }

    async def _get_emergency_vehicles(self, db: AsyncSession) -> Dict:
        """获取紧急车辆"""
        try:
            from app.models.emergency_vehicle import EmergencyVehicle

            result = await db.execute(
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
                        "require_green_corridor": v.require_green_corridor
                    }
                    for v in vehicles
                ],
                "total": len(vehicles)
            }
        except Exception as e:
            logger.error(f"Error getting emergency vehicles: {e}")
            return {"error": str(e), "vehicles": [], "total": 0}

    async def _get_congestion_ranking(self, limit: int, db: AsyncSession) -> Dict:
        """获取拥堵排名"""
        try:
            from sqlalchemy import text

            # 使用正确的字段名 congestion_level
            result = await db.execute(
                text("""
                    SELECT intersection_id, 
                           AVG((detection_data->>'congestion_level')::float) as avg_congestion
                    FROM traffic_flow_data 
                    WHERE detection_data->>'congestion_level' IS NOT NULL
                    GROUP BY intersection_id 
                    ORDER BY avg_congestion DESC 
                    LIMIT :limit
                """),
                {"limit": limit}
            )
            rankings = result.fetchall()

            return {
                "ranking": [
                    {
                        "rank": idx + 1,
                        "intersection_id": str(r.intersection_id),
                        "congestion_index": float(r.avg_congestion) if r.avg_congestion else 0.0
                    }
                    for idx, r in enumerate(rankings)
                ],
                "limit": limit
            }
        except Exception as e:
            logger.error(f"Error getting congestion ranking: {e}")
            return {"error": str(e), "ranking": [], "limit": limit}

    async def _get_all_context_data(self, db: AsyncSession, intersection_id: Optional[str] = None) -> Dict[str, Any]:
        """获取所有上下文数据"""
        traffic = await self._get_traffic_status(intersection_id, db)
        incidents = await self._get_active_incidents(db)
        emergency = await self._get_emergency_vehicles(db)
        congestion = await self._get_congestion_ranking(10, db)

        return {
            "traffic_status": traffic,
            "active_incidents": incidents,
            "emergency_vehicles": emergency,
            "congestion_ranking": congestion
        }

    # ========== 核心查询方法 ==========

    @staticmethod
    def prefer_edge(user_query: str) -> bool:
        simple_intents = ("你好", "您好", "你是谁", "能做什么", "帮助", "谢谢", "再见")
        return len(user_query) <= 32 and any(intent in user_query for intent in simple_intents)

    @staticmethod
    def _edge_messages(
        user_query: str,
        context_data: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, str]]:
        system_prompt = "你是交通系统的板端助手。回答要简短准确。缺少实时数据时直接说明。"
        if context_data:
            context = json.dumps(context_data, ensure_ascii=False, separators=(",", ":"))
            system_prompt += f"\n交通数据摘要：{context[:600]}"
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_query},
        ]

    async def query_edge(
        self,
        user_query: str,
        context_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from app.services.mqtt_gateway import request_edge_llm

        result = await request_edge_llm(
            device_id=settings.EDGE_LLM_DEVICE_ID,
            messages=self._edge_messages(user_query, context_data),
            timeout=settings.EDGE_LLM_TIMEOUT,
            max_tokens=settings.EDGE_LLM_MAX_TOKENS,
            temperature=min(settings.LLM_TEMPERATURE, 0.5),
        )
        if not result.get("success") or not result.get("answer"):
            raise RuntimeError(result.get("error", "板端LLM未返回结果"))
        usage = result.get("usage", {})
        usage["provider"] = "edge"
        return {"answer": result["answer"], "sources": ["edge_llm"], "usage": usage}

    async def _query_cloud(
        self,
        messages: List[Dict[str, str]],
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not self.client:
            raise RuntimeError("云端LLM未配置")
        response = await asyncio.to_thread(
            self.client.chat.completions.create,
            model=self.model,
            messages=messages,
            max_tokens=max_tokens or settings.LLM_MAX_TOKENS,
            temperature=settings.LLM_TEMPERATURE,
        )
        usage = response.usage
        return {
            "answer": response.choices[0].message.content,
            "sources": ["traffic_status", "active_incidents", "emergency_vehicles", "congestion_ranking"],
            "usage": {
                "input_tokens": usage.prompt_tokens if usage else 0,
                "output_tokens": usage.completion_tokens if usage else 0,
                "provider": "cloud",
            },
        }

    async def query_brief(self, user_query: str) -> Dict[str, Any]:
        """低延迟语音问答，不加载交通数据库上下文。"""
        if not self.enabled:
            return {"answer": "语音问答暂不可用", "sources": [], "usage": {}}

        messages = [
            {
                "role": "system",
                "content": "你是智慧交通板端助手。用中文直接回答，不超过30字。",
            },
            {"role": "user", "content": user_query},
        ]
        try:
            if self.cloud_enabled:
                result = await self._query_cloud(messages, max_tokens=32)
            else:
                result = await self.query_edge(user_query)
            result["sources"] = ["voice_llm"]
            return result
        except Exception as exc:
            logger.error(f"Voice LLM query failed: {exc}")
            return {"answer": "语音问答暂不可用", "sources": [], "usage": {}}

    async def query(self, user_query: str, intersection_id: Optional[str], db: AsyncSession) -> Dict[str, Any]:
        """处理自然语言查询"""
        if not self.enabled:
            return {
                "answer": "LLM 功能未启用，请联系管理员配置 LLM API Key。",
                "sources": [],
                "usage": {}
            }

        try:
            if self.edge_enabled and self.prefer_edge(user_query):
                try:
                    return await self.query_edge(user_query)
                except Exception as exc:
                    logger.warning(f"Edge LLM unavailable, falling back to cloud: {exc}")
                    if not self.cloud_enabled:
                        raise

            context_data = await self._get_all_context_data(db, intersection_id)

            system_prompt = """你是一个专业的智能交通系统助手，负责回答用户关于交通状况的查询。

当前系统数据：
{context_data}

请根据上述数据，回答用户的交通相关问题。
如果数据为空或无法获取，请如实说明。
回答要简洁、专业，使用中文。"""

            messages = [
                {"role": "system", "content": system_prompt.format(context_data=json.dumps(context_data, ensure_ascii=False))},
                {"role": "user", "content": user_query},
            ]

            if self.cloud_enabled:
                try:
                    return await self._query_cloud(messages)
                except Exception as cloud_exc:
                    if self.edge_enabled:
                        logger.warning(f"Cloud LLM unavailable, trying edge: {cloud_exc}")
                        return await self.query_edge(user_query, context_data)
                    raise

            return await self.query_edge(user_query, context_data)

        except Exception as e:
            logger.error(f"Error in LLM query: {e}")
            return {
                "answer": f"查询出错: {str(e)}。请稍后重试或联系管理员。",
                "sources": [],
                "usage": {}
            }

    # ========== 报告生成方法 ==========

    async def generate_report(
        self,
        report_type: str,
        intersection_id: Optional[str],
        start_date: str,
        end_date: str,
        include_forecast: bool,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """生成交通分析报告"""
        if not self.cloud_enabled:
            return {
                "report": "LLM 功能未启用，无法生成报告。",
                "report_type": report_type,
                "period": f"{start_date} 至 {end_date}",
                "summary": {}
            }

        try:
            from app.models.vehicle import TrafficFlowData
            from app.models.incident import Incident
            from datetime import datetime, timedelta

            # Convert string dates to datetime for proper comparison
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)  # Include the entire end day

            query = select(TrafficFlowData)
            if intersection_id:
                query = query.where(TrafficFlowData.intersection_id == intersection_id)
            query = query.where(TrafficFlowData.timestamp >= start_dt)
            query = query.where(TrafficFlowData.timestamp < end_dt)

            result = await db.execute(query)
            records = result.scalars().all()

            incident_query = select(Incident)
            if intersection_id:
                incident_query = incident_query.where(Incident.intersection_id == intersection_id)
            incident_query = incident_query.where(Incident.start_time >= start_dt)
            incident_query = incident_query.where(Incident.start_time < end_dt)

            inc_result = await db.execute(incident_query)
            incidents = inc_result.scalars().all()

            traffic_data = {
                "total_records": len(records),
                "date_range": {"start": start_date, "end": end_date},
                "intersection_id": intersection_id,
                "incidents_count": len(incidents)
            }

            type_labels = {
                "daily": "日报",
                "weekly": "周报",
                "monthly": "月报"
            }

            system_prompt = f"""你是一个专业的智能交通数据分析助手，负责生成{type_labels.get(report_type, '报告')}。

数据概要：
{json.dumps(traffic_data, ensure_ascii=False, indent=2)}

请生成一份详细的交通分析报告，包括：
1. 交通流量概况
2. 拥堵情况分析
3. 事故统计与影响
4. 优化建议

报告使用 Markdown 格式，结构清晰，使用中文。"""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"请生成 {start_date} 至 {end_date} 的交通{type_labels.get(report_type, '报告')}。"}
                ],
                max_tokens=settings.LLM_MAX_TOKENS * 2,
                temperature=settings.LLM_TEMPERATURE
            )

            return {
                "report": response.choices[0].message.content,
                "report_type": report_type,
                "period": f"{start_date} 至 {end_date}",
                "summary": {
                    "total_records": len(records),
                    "incidents_count": len(incidents)
                }
            }

        except Exception as e:
            logger.error(f"Error generating report: {e}")
            return {
                "report": f"报告生成出错: {str(e)}。请稍后重试。",
                "report_type": report_type,
                "period": f"{start_date} 至 {end_date}",
                "summary": {}
            }
