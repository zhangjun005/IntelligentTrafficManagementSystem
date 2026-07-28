"""
Agent 智能决策系统 API 路由
基于 ReAct (Reasoning + Acting) 推理框架
"""
import json
import logging
import time
import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.agent import (
    AgentQueryRequest, AgentQueryResponse,
    SessionInitRequest, SessionInitResponse,
    SessionEndRequest, SessionEndResponse,
    ReasoningHistoryResponse,
    ToolsListResponse, ToolDefinition,
    AgentSettingsResponse
)
from app.services.agent import (
    get_agent_executor, ToolRegistry, get_reasoning_chain_manager
)
from app.services.llm_service import LLMService
from app.core.deps import get_db
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["AI Agent"])


def get_tool_registry(db: AsyncSession = Depends(get_db)) -> ToolRegistry:
    """获取工具注册表"""
    registry = ToolRegistry()
    registry.set_db_session(db)
    return registry


def get_reasoning_manager():
    """获取推理链管理器"""
    return get_reasoning_chain_manager()


@router.post("/query", response_model=AgentQueryResponse)
async def agent_query(
    request: AgentQueryRequest,
    db: AsyncSession = Depends(get_db),
    registry: ToolRegistry = Depends(get_tool_registry)
):
    """
    🌐 Agent 智能查询入口

    基于 ReAct 推理框架，支持多步推理和工具调用。

    工作流程：
    1. 思考 (Thought): 分析用户问题
    2. 行动 (Action): 调用合适的工具
    3. 观察 (Observation): 分析工具返回结果
    4. 重复直到得出结论

    支持的查询类型：
    - 交通状态查询："现在哪个路口最堵？"
    - 事故分析："事故对交通有什么影响？"
    - 预测查询："预测一下今晚的交通情况"
    - 信号优化："如何优化信号配时？"
    - 综合分析："分析一下今天的交通状况"
    """
    try:
        if settings.EDGE_LLM_ENABLED:
            edge_llm = LLMService()
            if edge_llm.prefer_edge(request.query):
                started_at = time.monotonic()
                try:
                    result = await edge_llm.query_edge(request.query)
                    return AgentQueryResponse(
                        answer=result["answer"],
                        session_id=request.session_id or str(uuid.uuid4()),
                        confidence=0.8,
                        reasoning_steps=[],
                        sources=result.get("sources", ["edge_llm"]),
                        tools_used=[],
                        duration_ms=int((time.monotonic() - started_at) * 1000),
                        options=[],
                        data_summary={"provider": "edge"},
                    )
                except Exception as exc:
                    logger.warning(f"Edge LLM unavailable, using cloud agent: {exc}")

        executor = get_agent_executor()
        executor.tool_registry = registry

        result = await executor.execute(
            user_query=request.query,
            session_id=request.session_id,
            intersection_id=request.intersection_id,
            show_reasoning=request.show_reasoning,
            max_steps=request.max_steps
        )

        return result

    except Exception as e:
        logger.error(f"Agent query error: {e}")
        raise HTTPException(status_code=500, detail=f"Agent 执行出错: {str(e)}")


@router.post("/query/stream")
async def agent_query_stream(
    request: AgentQueryRequest,
    db: AsyncSession = Depends(get_db),
    registry: ToolRegistry = Depends(get_tool_registry)
):
    """
    🌊 Agent 智能查询（流式 SSE）

    与 /query 行为相同，但通过 Server-Sent Events 实时推送：
      - thinking / action / observation / step_done（ReAct 中间步骤）
      - token（最终答案的 LLM 流式 token）
      - done（含 answer / sources / options / data_summary）
    """
    executor = get_agent_executor()
    executor.tool_registry = registry

    async def event_gen():
        try:
            async for ev in executor.stream_execute(
                user_query=request.query,
                session_id=request.session_id,
                intersection_id=request.intersection_id,
                trigger_type="user",
                max_steps=request.max_steps,
            ):
                import logging
                _log_ep = logging.getLogger("uvicorn.access")
                _log_ep.info(f"[SSE EVENT V1] event={ev.get('event')} keys={list((ev.get('data') or {}).keys())}")
                payload = f"event: {ev['event']}\ndata: {json.dumps(jsonable_encoder(ev['data']), ensure_ascii=False)}\n\n"
                yield payload
        except Exception as e:
            logger.error(f"Stream error: {e}")
            err_payload = f"event: error\ndata: {json.dumps({'message': str(e)}, ensure_ascii=False, default=str)}\n\n"
            yield err_payload

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/session/init", response_model=SessionInitResponse)
async def init_session(
    request: SessionInitRequest = None,
    manager = Depends(get_reasoning_manager)
):
    """
    📝 初始化 Agent 会话

    创建新的会话，获取 session_id 用于后续请求。
    """
    try:
        manager_instance = manager

        intersection_id = request.intersection_id if request else None
        context = request.context if request else None

        result = manager_instance.create_session(
            intersection_id=intersection_id,
            context=context
        )

        return SessionInitResponse(**result)

    except Exception as e:
        logger.error(f"Session init error: {e}")
        raise HTTPException(status_code=500, detail=f"会话创建失败: {str(e)}")


@router.post("/session/end", response_model=SessionEndResponse)
async def end_session(
    request: SessionEndRequest,
    manager = Depends(get_reasoning_manager)
):
    """
    🔚 结束 Agent 会话

    清理会话资源，可选择保存记忆摘要。
    """
    try:
        manager_instance = manager

        result = manager_instance.end_session(
            session_id=request.session_id,
            save_memory=request.save_memory
        )

        return SessionEndResponse(**result)

    except Exception as e:
        logger.error(f"Session end error: {e}")
        raise HTTPException(status_code=500, detail=f"会话结束失败: {str(e)}")


@router.get("/reasoning/{session_id}", response_model=ReasoningHistoryResponse)
async def get_reasoning_history(
    session_id: str,
    manager = Depends(get_reasoning_manager)
):
    """
    📜 获取推理历史

    查看 Agent 的完整推理过程。
    """
    try:
        manager_instance = manager

        steps = manager_instance.get_reasoning_chain(session_id)

        if not steps:
            # 尝试从执行器获取
            session = manager_instance.get_session(session_id)
            if not session:
                raise HTTPException(status_code=404, detail="会话不存在")

        return ReasoningHistoryResponse(
            session_id=session_id,
            steps=steps,
            total_steps=len(steps)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get reasoning history error: {e}")
        raise HTTPException(status_code=500, detail=f"获取推理历史失败: {str(e)}")


@router.get("/tools", response_model=ToolsListResponse)
async def get_available_tools(
    registry: ToolRegistry = Depends(get_tool_registry)
):
    """
    🛠️ 获取可用工具列表

    返回 Agent 可调用的所有工具。
    """
    try:
        tools = registry.get_available_tools()

        tool_definitions = [
            ToolDefinition(
                name=t["name"],
                description=t["description"],
                parameters=t["parameters"],
                category=t["category"]
            )
            for t in tools
        ]

        return ToolsListResponse(
            tools=tool_definitions,
            total=len(tool_definitions)
        )

    except Exception as e:
        logger.error(f"Get tools error: {e}")
        raise HTTPException(status_code=500, detail=f"获取工具列表失败: {str(e)}")


@router.get("/settings", response_model=AgentSettingsResponse)
async def get_agent_settings():
    """
    ⚙️ 获取 Agent 配置信息
    """
    return AgentSettingsResponse(
        enabled=settings.LLM_ENABLED and bool(settings.LLM_API_KEY),
        model=settings.LLM_MODEL if settings.LLM_ENABLED else None,
        max_steps=10,
        capabilities=[
            "多步推理分析",
            "实时交通状态查询",
            "拥堵排名分析",
            "事故影响评估",
            "交通流量预测",
            "信号配时优化建议",
            "多路口对比分析",
            "报告生成",
            "智能预警通知"
        ],
        features={
            "reasoning_chain": True,
            "tool_calling": True,
            "session_management": True,
            "memory": True,  # Phase 2 已实现
            "proactive_reasoning": True,  # Phase 4 已实现
            "emergency_plans": True,  # Phase 3.5 已实现
            "navigation": True  # Phase 3.6 已实现
        }
    )


@router.get("/proactive/status", response_model=dict)
async def get_proactive_status():
    """
    🚨 获取主动推理状态
    Phase 4: 主动推理状态接口
    """
    try:
        from app.services.agent.proactive_reasoner import proactive_reasoner

        status = await proactive_reasoner.get_status_summary()
        return status

    except Exception as e:
        logger.error(f"Proactive status error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


from pydantic import BaseModel, Field
from typing import Optional as _Opt


class ProactiveAckRequest(BaseModel):
    key: str = Field(..., description="告警唯一 key，对应 anomaly.key")
    note: _Opt[str] = Field(None, description="确认备注，可选")


@router.post("/proactive/ack", response_model=dict)
async def ack_proactive_alert(request: ProactiveAckRequest):
    """
    ✅ 确认主动推理告警

    Agent 处理完告警建议后调用，避免 1 小时内重复提醒。
    返回:
      - new_ack=true  → 首次确认
      - new_ack=false → 重复确认（已 ack 过，不计入统计）
    """
    try:
        from app.services.agent.proactive_reasoner import proactive_reasoner

        new_ack = proactive_reasoner.ack_anomaly(request.key)
        logger.info(
            "Proactive alert ack: key=%s, new=%s, note=%s",
            request.key, new_ack, request.note,
        )
        return {
            "success": True,
            "key": request.key,
            "new_ack": new_ack,
            "message": "告警已确认" if new_ack else "告警之前已确认，重复 ack",
        }
    except Exception as e:
        logger.error(f"Proactive ack error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== Agent V3: 流式 + 手动触发 + 会话管理 ====================

from typing import Optional as _Optional
from datetime import datetime as _dt
from sqlalchemy import select as _sel, and_ as _and
from app.models.agent_session import AgentSession as _AgentSessionModel


@router.post("/v3/stream")
async def agent_v3_stream(
    request: AgentQueryRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    🤖 Agent V3 流式接口（基于 stream_execute）

    完全重写：
    - SSE 事件：init / thinking / action / observation / token / done / error
    - 不依赖 Edge LLM
    - 落 agent_sessions 表
    """
    executor = get_agent_executor()
    registry = ToolRegistry()
    registry.set_db_session(db)
    # 关键修复 2026-07-22: v1 老 endpoint 把 registry 传给 executor 时漏了，导致
    # executor._execute_tool lazy 创建的新 ToolRegistry 没有 db_session，
    # 工具返回「数据库会话未初始化」或工具找不到。
    executor.tool_registry = registry

    session_id = request.session_id or f"sess-{uuid.uuid4().hex[:16]}"
    # 统一 Asia/Shanghai naive datetime（与其他 endpoint 保持一致）
    import pytz as _pytz
    started_at = _dt.now(_pytz.timezone("Asia/Shanghai")).replace(tzinfo=None)

    # 先插 session（防重复：同一 session_id 重复请求时 skip，而非抛 500）
    from sqlalchemy.dialects.postgresql import insert as _pg_insert
    stmt = _pg_insert(_AgentSessionModel).values(
        id=session_id,
        trigger_type="user",
        priority=1,
        intersection_id=request.intersection_id,
        user_query=request.query,
        status="running",
        started_at=started_at,
    ).on_conflict_do_nothing(index_elements=["id"])
    await db.execute(stmt)
    await db.commit()

    async def event_gen():
        final_answer = None
        steps_total = 0
        tokens_used = 0
        reasoning_steps = []
        try:
            async for ev in executor.stream_execute(
                user_query=request.query,
                session_id=session_id,
                intersection_id=request.intersection_id,
                trigger_type="user",
                max_steps=request.max_steps,
            ):
                et = ev.get("event")
                import logging
                _log_ep = logging.getLogger("uvicorn.access")
                _log_ep.info(f"[SSE EVENT] event={et} data_keys={list((ev.get('data') or {}).keys())}")
                if et == "done":
                    data = ev.get("data", {})
                    final_answer = data.get("answer")
                    steps_total = data.get("steps_total", 0)
                    tokens_used = data.get("tokens_used", 0)
                    reasoning_steps = data.get("reasoning_steps", []) or []
                payload = f"event: {ev['event']}\ndata: {json.dumps(jsonable_encoder(ev['data']), ensure_ascii=False)}\n\n"
                yield payload

            # 流结束后写 DB（不在 executor 内部了，endpoint 层可靠执行）
            from app.db.session import async_session_factory as _async_session_factory
            from sqlalchemy.dialects.postgresql import insert as _pg_insert
            from app.models.agent_session import AgentSession
            from sqlalchemy import select as _sel2
            now_ts = _dt.now(_pytz.timezone("Asia/Shanghai")).replace(tzinfo=None)

            def _serialize(v):
                if hasattr(v, "value") and isinstance(v, __import__("enum").Enum):
                    return v.value
                if isinstance(v, dict):
                    return {kk: _serialize(vv) for kk, vv in v.items()}
                if isinstance(v, list):
                    return [_serialize(item) for item in v]
                return v

            assistant_msg = {
                "role": "assistant",
                "content": final_answer or "",
                "timestamp": now_ts.isoformat(),
                "steps": _serialize(reasoning_steps),
                "tools_used": list(set(s.get("action") or s.get("tool_name") for s in reasoning_steps if s.get("action") or s.get("tool_name"))),
                "duration_ms": int((now_ts - started_at).total_seconds() * 1000) if final_answer else None,
            }

            async with _async_session_factory() as sdb:
                stmt = _sel2(AgentSession).where(AgentSession.id == session_id)
                sess = (await sdb.execute(stmt)).scalar_one_or_none()
                if sess:
                    meta = dict(sess.session_metadata or {})
                    msgs = list(meta.get("messages", []))
                    # 已有 user msg，追加 assistant msg
                    if not any(m.get("role") == "assistant" for m in msgs):
                        msgs.append(assistant_msg)
                    meta["messages"] = msgs
                    meta["updated_at"] = now_ts.isoformat()
                    sess.session_metadata = meta
                    sess.status = "done"
                    sess.finished_at = now_ts
                    sess.duration_ms = int((now_ts - started_at).total_seconds() * 1000) if final_answer else None
                    sess.steps_total = steps_total
                    sess.summary = (final_answer or "")[:200] if final_answer else None
                    await sdb.commit()
        except Exception as e:
            logger.error(f"agent_v3_stream error: {e}", exc_info=True)
            yield f"event: error\ndata: {json.dumps({'message': str(e)}, ensure_ascii=False, default=str)}\n\n"
            try:
                from app.db.session import async_session_factory as _async_session_factory
                from app.models.agent_session import AgentSession
                from sqlalchemy import select as _sel2
                async with _async_session_factory() as sdb:
                    stmt = _sel2(AgentSession).where(AgentSession.id == session_id)
                    obj = (await sdb.execute(stmt)).scalar_one_or_none()
                    if obj:
                        obj.status = "failed"
                        obj.error_message = str(e)[:500]
                        obj.finished_at = _dt.now(_pytz.timezone("Asia/Shanghai")).replace(tzinfo=None)
                        await sdb.commit()
            except Exception:
                pass

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/v3/trigger")
async def agent_v3_trigger(
    level: str,
    query: _Optional[str] = None,
    background_tasks: BackgroundTasks = None,
):
    """
    🤖 Agent V3 手动触发（前端按钮用）

    - level: 'big' / 'medium' / 'small' / 'manual'
    - query: 可选的用户输入

    返回: { session_id }
    """
    try:
        from app.services.agent.agent_scheduler import agent_scheduler
        if level not in ('big', 'medium', 'small', 'manual'):
            raise HTTPException(status_code=400, detail=f"不支持的 level: {level}")
        session_id = await agent_scheduler.trigger_manual(
            level, query, background_tasks=background_tasks
        )
        return {"success": True, "session_id": session_id, "level": level}
    except Exception as e:
        logger.error(f"agent_v3_trigger error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/v3/sessions")
async def agent_v3_list_sessions(
    limit: int = 50,
    trigger_type: _Optional[str] = None,
    status: _Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """列出最近的 agent_sessions（前端左侧历史列表）"""
    try:
        stmt = _sel(_AgentSessionModel)
        if trigger_type:
            stmt = stmt.where(_AgentSessionModel.trigger_type == trigger_type)
        if status:
            stmt = stmt.where(_AgentSessionModel.status == status)
        stmt = stmt.order_by(_AgentSessionModel.started_at.desc()).limit(max(1, min(200, limit)))
        rows = (await db.execute(stmt)).scalars().all()
        return {
            "success": True,
            "count": len(rows),
            "sessions": [s.to_dict() for s in rows]
        }
    except Exception as e:
        logger.error(f"agent_v3_list_sessions error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/v3/sessions/{session_id}")
async def agent_v3_get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取单个 session 详情（包含 messages 数组：user/assistant/step 详情）

    messages 数组从 agent_sessions.session_metadata['messages'] 读出，
    包含按时间顺序的 user/assistant 消息，每条 assistant 消息带完整 reasoning_steps。
    """
    stmt = _sel(_AgentSessionModel).where(_AgentSessionModel.id == session_id)
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="session 不存在")

    data = obj.to_dict()
    meta = data.get("session_metadata") or {}
    messages = meta.get("messages", [])

    # 兼容老 session（v3.1 之前可能没 messages 字段）：用 summary 构造一条 assistant 消息
    if not messages and data.get("summary"):
        messages = [{
            "role": "assistant",
            "content": data["summary"],
            "timestamp": data.get("finished_at") or data.get("started_at"),
            "steps": [],
            "tools_used": [],
            "legacy": True,
        }]
    if not messages and data.get("user_query"):
        messages = [{
            "role": "user",
            "content": data["user_query"],
            "timestamp": data.get("started_at"),
        }]

    data["messages"] = messages
    data["message_count"] = len(messages)
    return data


@router.get("/v3/scheduler/status")
async def agent_v3_scheduler_status(db: AsyncSession = Depends(get_db)):
    """
    🤖 Agent V3 调度器状态

    返回：
      - started: 是否已启动
      - cron_specs: 各 level 的 cron 表达式（硬编码常量）
      - next_runs: 各 level 下次运行时刻（Asia/Shanghai）
      - running_tasks: 当前正在跑的 task 数
      - active_session_count: 当前未完成的 session 数
      - now_local: 当前服务器时间（Asia/Shanghai）

    用途：前端用 popover / status 指示器展示"调度器在不在跑、下次啥时候跑"
    """
    try:
        from app.services.agent.agent_scheduler import agent_scheduler

        # 把 datetime 转 ISO 字符串（带时区）
        next_runs_iso = {}
        if agent_scheduler._next_runs:
            for level, dt in agent_scheduler._next_runs.items():
                if dt is None:
                    next_runs_iso[level] = None
                else:
                    # dt 是 tz-aware Asia/Shanghai
                    next_runs_iso[level] = dt.isoformat()

        # 算还有多久（秒）
        from datetime import datetime as _now_dt
        import pytz as _pytz
        tz = _pytz.timezone("Asia/Shanghai")
        now_local = _now_dt.now(tz)
        next_runs_in_sec = {}
        if agent_scheduler._next_runs:
            for level, dt in agent_scheduler._next_runs.items():
                if dt is None:
                    next_runs_in_sec[level] = None
                else:
                    delta = (dt - now_local).total_seconds()
                    next_runs_in_sec[level] = int(delta)

        # 查活跃 session（status='running'）
        cnt_stmt = _sel(
            _AgentSessionModel
        ).where(_AgentSessionModel.status == "running")
        active_count = len((await db.execute(cnt_stmt)).scalars().all())

        # 最近 7 个 big（供 popover 展示）
        stmt_bigs = _sel(_AgentSessionModel).where(
            _AgentSessionModel.trigger_type == "big"
        ).order_by(_AgentSessionModel.started_at.desc()).limit(7)
        recent_bigs = (await db.execute(stmt_bigs)).scalars().all()

        return {
            "success": True,
            "started": bool(agent_scheduler._started),
            "cron_specs": {
                "big": agent_scheduler.BIG_CRON,
                "medium": agent_scheduler.MEDIUM_CRON,
                "small": agent_scheduler.SMALL_CRON,
                "cleanup": agent_scheduler.CLEANUP_CRON,
            },
            "next_runs": next_runs_iso,
            "next_runs_in_sec": next_runs_in_sec,
            "running_tasks": len(agent_scheduler._running_tasks),
            "active_session_count": active_count,
            "recent_bigs": [b.to_dict() for b in recent_bigs],
            "now_local": now_local.isoformat(),
            "tz": "Asia/Shanghai",
        }
    except Exception as e:
        logger.error(f"agent_v3_scheduler_status error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/v3/grouped")
async def agent_v3_grouped(db: AsyncSession = Depends(get_db)):
    """
    分组返回（前端左侧历史展示用）

    新结构（2026-07-22）：
    - 取最近 7 个 big session（按 started_at desc）
    - 每个 big 下 cascade 该 big 之后、下个 big 之前的所有 medium
    - 每个 medium 下 cascade 该 medium 之后、下个 medium（或下个 big）之前的所有 small

    结构：
    {
      "success": true,
      "bigs": [
        {
          "id": "sess-xxx",
          "started_at": "2026-07-22T04:00:00",
          "status": "done",
          "summary": "...",
          "mediums": [
            {
              "id": "sess-yyy",
              "started_at": "2026-07-22T05:00:00",
              "status": "done",
              "summary": "...",
              "smalls": [
                { "id": "sess-zzz", "started_at": "...", ... }
              ]
            }
          ]
        }
      ]
    }
    """
    try:
        # 取最近 7 个 big
        stmt_bigs = _sel(_AgentSessionModel).where(
            _AgentSessionModel.trigger_type == "big"
        ).order_by(_AgentSessionModel.started_at.desc()).limit(7)
        bigs_desc = (await db.execute(stmt_bigs)).scalars().all()

        if not bigs_desc:
            return {"success": True, "bigs": []}

        # 关键：把 bigs 升序排，这样 bigs[i+1].started_at > bigs[i].started_at
        # 任意 medium/small 落在 (big.started_at, next_big.started_at] 区间 → 属于该 big
        bigs = sorted(bigs_desc, key=lambda s: s.started_at)

        async def fetch_mediums_between(start_at, end_at):
            """取 (start_at, end_at] 之间的所有 medium"""
            stmt = _sel(_AgentSessionModel).where(
                _and(
                    _AgentSessionModel.trigger_type == "medium",
                    _AgentSessionModel.started_at > start_at,
                    _AgentSessionModel.started_at <= end_at,
                )
            ).order_by(_AgentSessionModel.started_at.asc())
            return (await db.execute(stmt)).scalars().all()

        async def fetch_smalls_between(start_at, end_at):
            """取 (start_at, end_at] 之间的所有 small"""
            stmt = _sel(_AgentSessionModel).where(
                _and(
                    _AgentSessionModel.trigger_type == "small",
                    _AgentSessionModel.started_at > start_at,
                    _AgentSessionModel.started_at <= end_at,
                )
            ).order_by(_AgentSessionModel.started_at.asc())
            return (await db.execute(stmt)).scalars().all()

        result_bigs = []
        for i, big in enumerate(bigs):
            next_big_at = bigs[i + 1].started_at if i + 1 < len(bigs) else big.started_at.replace(year=2100)

            # 该 big 之后、直到下个 big 之前的所有 medium
            mediums = await fetch_mediums_between(big.started_at, next_big_at)

            big_obj = big.to_dict()
            big_obj["mediums"] = []

            if mediums:
                for j, medium in enumerate(mediums):
                    next_med_at = mediums[j + 1].started_at if j + 1 < len(mediums) else next_big_at
                    smalls = await fetch_smalls_between(medium.started_at, next_med_at)
                    med_obj = medium.to_dict()
                    med_obj["smalls"] = [s.to_dict() for s in smalls]
                    big_obj["mediums"].append(med_obj)
            else:
                # big 之后没有 medium，直接取 big 到 next_big 之间的 small
                smalls = await fetch_smalls_between(big.started_at, next_big_at)
                # 这些 small 归到这个"隐式 medium"里（结构兼容，前端渲染时处理）
                if smalls:
                    fake_med = {
                        "id": None,
                        "started_at": big.started_at.isoformat(),
                        "status": "done",
                        "summary": None,
                        "is_implicit": True,
                        "smalls": [s.to_dict() for s in smalls],
                    }
                    big_obj["mediums"].append(fake_med)

            result_bigs.append(big_obj)

        # 返回时按 desc 倒序，新的在前
        result_bigs.sort(key=lambda b: b.get("started_at") or "", reverse=True)
        return {"success": True, "bigs": result_bigs}
    except Exception as e:
        logger.error(f"agent_v3_grouped error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== Agent V3: 日报管理 ====================

import os as _os
from fastapi.responses import FileResponse as _FileResponse
from app.models.agent_report import AgentReport as _AgentReportModel


@router.get("/v3/reports")
async def agent_v3_list_reports(
    limit: int = 50,
    scope: _Optional[str] = None,
    intersection_id: _Optional[str] = None,
    report_date: _Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """日报列表（前端 ReportManagement 页用）"""
    try:
        from datetime import date as _date
        stmt = _sel(_AgentReportModel)
        if scope:
            stmt = stmt.where(_AgentReportModel.scope == scope)
        if intersection_id:
            stmt = stmt.where(_AgentReportModel.intersection_id == intersection_id)
        if report_date:
            try:
                d = _date.fromisoformat(report_date)
                stmt = stmt.where(_AgentReportModel.report_date == d)
            except ValueError:
                pass
        stmt = stmt.order_by(_AgentReportModel.report_date.desc()).limit(max(1, min(200, limit)))
        rows = (await db.execute(stmt)).scalars().all()
        return {
            "success": True,
            "count": len(rows),
            "reports": [r.to_dict() for r in rows]
        }
    except Exception as e:
        logger.error(f"agent_v3_list_reports error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/v3/reports/{report_id}/download")
async def agent_v3_download_report(
    report_id: str,
    db: AsyncSession = Depends(get_db),
):
    """下载 .md 报告"""
    stmt = _sel(_AgentReportModel).where(_AgentReportModel.id == report_id)
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="报告不存在")
    if not _os.path.exists(obj.markdown_path):
        raise HTTPException(status_code=404, detail=f"文件不存在: {obj.markdown_path}")
    file_name = f"{obj.report_date.isoformat()}_{obj.scope}_{obj.intersection_id or 'all'}.md"
    return _FileResponse(
        obj.markdown_path,
        media_type="text/markdown",
        filename=file_name,
    )


@router.get("/v3/reports/{report_id}/preview")
async def agent_v3_preview_report(
    report_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取报告文本内容（前端预览用）"""
    stmt = _sel(_AgentReportModel).where(_AgentReportModel.id == report_id)
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="报告不存在")
    if not _os.path.exists(obj.markdown_path):
        return {"success": True, "content": obj.html_preview or "", "missing_file": True}
    try:
        with open(obj.markdown_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        content = obj.html_preview or ""
    return {"success": True, "content": content, "filename": obj.markdown_path}


@router.post("/v3/approve")
async def agent_v3_approve(
    approval_token: str,
    approved: bool,
):
    """
    🔐 工具调用审批接口

    前端收到 waiting_approval 事件后，用户点 Allow 或 Reject，
    前端调本接口将结果注入 executor 的 future，唤醒协程继续执行。

    参数（query）：
    - approval_token: 等待中的审批 token
    - approved: true=允许执行，false=拒绝

    返回：
    - success: 是否找到并处理了该 token
    """
    try:
        logger.info(f"[APPROVE] received: token={approval_token} approved={approved}")
        from app.services.agent.agent_executor import get_agent_executor
        executor = get_agent_executor()
        futures = getattr(executor, "_approval_futures", {})
        if approval_token in futures:
            logger.info(f"[APPROVE] token found in futures, calling resolve_approval")
            executor.resolve_approval(approval_token, approved)
            return {"success": True, "approved": approved, "token": approval_token}
        else:
            logger.warning(f"[APPROVE] token NOT found in futures. current keys: {list(futures.keys())}")
            return {"success": False, "approved": approved, "token": approval_token, "error": "token not found or already resolved"}
    except Exception as e:
        logger.error(f"agent_v3_approve error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/v3/reports/{report_id}")
async def agent_v3_delete_report(
    report_id: str,
    db: AsyncSession = Depends(get_db),
):
    """删除报告（DB 行 + 文件）"""
    stmt = _sel(_AgentReportModel).where(_AgentReportModel.id == report_id)
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="报告不存在")
    md_path = obj.markdown_path
    await db.delete(obj)
    await db.commit()
    if md_path and _os.path.exists(md_path):
        try:
            _os.remove(md_path)
        except OSError:
            pass
    return {"success": True, "deleted_id": report_id}
