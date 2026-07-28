"""
Edge Agent REST 端点

供 Cloud Agent 通过 REST 调用 Edge 自治能力；
供前端通过 SSE 拉取 Edge 事件流。
"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.edge import EdgeAgentRegistry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/edge", tags=["Edge Agent"])


class CloudCommandRequest(BaseModel):
    intersection_id: str
    action: str
    risk_level: Optional[str] = "low"
    confirmed: bool = False
    args: Dict[str, Any] = {}


class HeartbeatEvent(BaseModel):
    intersection_id: str
    device_id: Optional[str] = None
    ts: Optional[float] = None


class FlowUpdateEvent(BaseModel):
    intersection_id: str
    road_id: str
    flow: float


@router.post("/command")
async def execute_cloud_command(req: CloudCommandRequest):
    """
    Cloud → Edge 下发命令
    """
    agent = EdgeAgentRegistry.get_or_create(req.intersection_id)
    result = await agent.on_cloud_command({
        "action": req.action,
        "risk_level": req.risk_level,
        "confirmed": req.confirmed,
        **req.args,
    })
    return {"status": "ok", "result": result}


@router.post("/heartbeat")
async def on_heartbeat(req: HeartbeatEvent):
    """设备心跳回调（设备管理链路调用）"""
    agent = EdgeAgentRegistry.get_or_create(req.intersection_id, req.device_id)
    await agent.on_heartbeat(req.device_id, req.ts)
    return {"status": "ok"}


@router.post("/heartbeat-timeout")
async def simulate_heartbeat_timeout(req: HeartbeatEvent):
    """测试用：模拟心跳超时"""
    agent = EdgeAgentRegistry.get_or_create(req.intersection_id, req.device_id)
    await agent.on_heartbeat_timeout()
    return {"status": "ok", "action": "fallback_phase"}


@router.post("/flow-update")
async def on_flow_update(req: FlowUpdateEvent):
    """流量更新回调"""
    agent = EdgeAgentRegistry.get_or_create(req.intersection_id)
    await agent.on_flow_update(req.road_id, req.flow)
    return {"status": "ok"}


@router.post("/flow-spike")
async def simulate_flow_spike(req: FlowUpdateEvent):
    """测试用：模拟流量突增"""
    agent = EdgeAgentRegistry.get_or_create(req.intersection_id)
    await agent.on_flow_spike(req.road_id, req.flow)
    return {"status": "ok", "action": "extend_phase"}


@router.get("/snapshot")
async def all_snapshots(intersection_id: Optional[str] = Query(None)):
    """查看 Edge 状态快照"""
    if intersection_id:
        agent = EdgeAgentRegistry.get_or_create(intersection_id)
        return [agent.snapshot()]
    return EdgeAgentRegistry.all_snapshots()


@router.get("/events/recent")
async def recent_events(limit: int = Query(50, le=200),
                       intersection_id: Optional[str] = Query(None)):
    """最近 Edge 事件（拉模式）"""
    return EdgeAgentRegistry.recent_events(limit, intersection_id)


@router.get("/events/stream")
async def events_stream():
    """Edge 事件 SSE 流（推模式，前端实时订阅）"""
    queue: asyncio.Queue = asyncio.Queue()

    async def put(ev: Dict[str, Any]):
        await queue.put(ev)

    EdgeAgentRegistry.subscribe(put)

    async def gen():
        try:
            while True:
                ev = await queue.get()
                yield f"event: {ev.get('type', 'message')}\n"
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
