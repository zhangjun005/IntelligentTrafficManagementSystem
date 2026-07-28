"""
Agent V3 调度器

负责：
1. 注册 3 个 cron 任务（大 / 中 / 小）触发 Agent
2. 互斥逻辑 C：大 tick 后 60 min 内小 tick 不发；中 tick 后 10 min 内小 tick 不发
3. 按 system_prompts 表加载 prompt
4. 调度会话落 agent_sessions 表
5. 调用 stream_execute 流式执行
6. 完成/失败后更新 session + 生成 summary
7. 每天 04:30 清理过期（agent_sessions 7 天 / agent_reports 30 天）

启动方式（main.py lifespan）：
    from app.services.agent.agent_scheduler import agent_scheduler
    await agent_scheduler.start()
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from sqlalchemy import select, delete, and_

logger = logging.getLogger(__name__)


class AgentScheduler:
    """Agent 三档调度器

    触发时间硬编码（2026-07-22 决定改回代码常量，不再走 .env 或 system_prompts）：
        - big:    每日 04:00（业务默认；一般跑日报）
        - medium: 每小时 00 分
        - small:  每 10 分钟
        - cleanup: 每日 04:30 清理过期 session/report
    要改时间直接改下面 4 个常量。
    """

    # ============ 触发时间（硬编码）============
    BIG_CRON = "0 4 * * *"        # 每日 04:00（业务默认：日报窗口）
    MEDIUM_CRON = "0 * * * *"     # 每小时 00 分
    SMALL_CRON = "*/10 * * * *"   # 每 10 分钟
    CLEANUP_CRON = "30 4 * * *"   # 每日 04:30 清理过期

    # 互斥规则（C 方案）
    SMALL_SKIP_AFTER_BIG_MINUTES = 60
    SMALL_SKIP_AFTER_MEDIUM_MINUTES = 10

    # 单个 tick 最大运行时长（超过视为死亡，允许后续触发）
    TICK_TIMEOUT_MINUTES = 30

    # 触发历史保留
    SESSION_RETENTION_DAYS = 7
    REPORT_RETENTION_DAYS = 30

    def __init__(self):
        self._started = False
        self._scheduler = None
        self._running_tasks = set()

    async def start(self):
        """启动调度器（在 lifespan 中调用）

        实现说明（2026-07-22 改）：
        不再使用 APScheduler（它在 worker thread 跑 job，导致 asyncpg 连到「别的 loop」，
        每次 tick 都报 RuntimeError: got Future attached to a different loop）。
        改用纯 asyncio 自循环：每 30s 检查一次各 level 是否到达 cron 时间。
        4 个 cron 都是简单形式（m h * * * 或 */10 * * * *），所以直接解析匹配，不用引入 croniter。
        """
        if self._started:
            logger.warning("AgentScheduler already started")
            return

        try:
            import pytz

            tz = pytz.timezone("Asia/Shanghai")
            self._tz = tz

            # 解析 cron 到 (minute, hour) 元组；只支持 4 种我们用到的形式：
            #   "M H * * *"      → (M, H)   每天 H:M
            #   "*/N * * * *"    → ('*/N', '*')  每 N 分钟（* 不限定小时）
            #   "* * * * *"      → ('*', '*')  每分钟（保留作为兜底）
            self._cron_specs = {
                "big":    self._parse_cron(self.BIG_CRON),
                "medium": self._parse_cron(self.MEDIUM_CRON),
                "small":  self._parse_cron(self.SMALL_CRON),
                "cleanup": self._parse_cron(self.CLEANUP_CRON),
            }

            # 计算每个 level 下次触发时间
            now = self._now()
            self._next_runs = {
                level: self._next_cron_after(spec, now)
                for level, spec in self._cron_specs.items()
            }
            # _session_now 是方法，会调用 self._now()，不要覆盖！
            # 之前错误地写成 self._session_now = now，导致 'datetime.datetime' object is not callable
            self._loop_task = asyncio.create_task(self._scheduler_loop())
            self._started = True
            logger.info(
                "AgentScheduler started (simple asyncio loop), next_runs: "
                + ", ".join(f"{k}={v.strftime('%H:%M:%S')}" for k, v in self._next_runs.items())
            )
        except Exception as e:
            logger.error(f"AgentScheduler start failed: {e}", exc_info=True)
            self._started = False

    def _now(self):
        # 惰性初始化时区（防止 start() 未调用时 trigger_manual 就报错）
        if not hasattr(self, "_tz") or self._tz is None:
            import pytz
            self._tz = pytz.timezone("Asia/Shanghai")
        from datetime import datetime as _dt
        return _dt.now(self._tz)

    def _session_now(self):
        """当前时刻 Asia/Shanghai naive datetime，用于写入 session 表（DB 存 naive）"""
        return self._now().replace(tzinfo=None)

    def _parse_cron(self, cron: str):
        """把 cron 解析成 spec 元组，支持的格式：
        - "M H * * *"      → ('at', M, H)        每天 H:M 触发
        - "*/N * * * *"    → ('every_min', N)    每 N 分钟
        - "* * * * *"      → ('every_min', 1)    每分钟
        - "M * * * *"      → ('every_hour', M)   每小时 M 分
        """
        parts = cron.strip().split()
        if len(parts) != 5:
            raise ValueError(f"unsupported cron: {cron}")
        minute, hour = parts[0], parts[1]
        if minute == "*" and hour == "*":
            return ("every_min", 1)
        if minute.startswith("*/") and hour == "*":
            return ("every_min", int(minute[2:]))
        if minute.isdigit() and hour.isdigit():
            return ("at", int(minute), int(hour))
        if minute.isdigit() and hour == "*":
            return ("every_hour", int(minute))
        raise ValueError(f"unsupported cron: {cron}")

    def _next_cron_after(self, spec, after_dt):
        """计算 spec 下次触发时间（不含 after_dt 本身）"""
        from datetime import timedelta
        spec_type = spec[0]
        if spec_type == "at":
            _, m, h = spec
            target = after_dt.replace(hour=h, minute=m, second=0, microsecond=0)
            if target <= after_dt:
                target += timedelta(days=1)
            return target
        if spec_type == "every_min":
            n = spec[1]
            seconds_into_minute = after_dt.second + after_dt.microsecond / 1e6
            base = after_dt.replace(second=0, microsecond=0)
            elapsed_min = (base.minute // n) * n
            cand = base.replace(minute=elapsed_min)
            if cand <= after_dt:
                cand += timedelta(minutes=n)
            return cand
        if spec_type == "every_hour":
            m = spec[1]
            target = after_dt.replace(minute=m, second=0, microsecond=0)
            if target <= after_dt:
                target += timedelta(hours=1)
            return target
        raise ValueError(f"unknown spec: {spec}")

    async def _scheduler_loop(self):
        """调度主循环：每 30s 扫描一次，到点触发 tick"""
        try:
            while self._started:
                try:
                    await asyncio.sleep(30)
                    if not self._started:
                        break

                    now = self._now()
                    for level in ("big", "medium", "small", "cleanup"):
                        next_run = self._next_runs.get(level)
                        if next_run and now >= next_run:
                            # 重新计算下次时间（关键：拿 now，不是 next_run）
                            self._next_runs[level] = self._next_cron_after(
                                self._cron_specs[level], now
                            )

                            logger.info(f"[{level}] scheduler tick @ {now.strftime('%H:%M:%S')}")
                            if level == "cleanup":
                                asyncio.create_task(self._safe_run_cleanup())
                            else:
                                asyncio.create_task(self._safe_run_tick(level))
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"scheduler_loop iteration error: {e}", exc_info=True)
        except asyncio.CancelledError:
            pass

    async def _safe_run_tick(self, level: str):
        """包装 _tick，吃异常以免污染 loop"""
        try:
            await self._tick(level)
        except Exception as e:
            logger.error(f"[{level}] safe_run_tick error: {e}", exc_info=True)

    async def _safe_run_cleanup(self):
        try:
            await self._cleanup_expired()
        except Exception as e:
            logger.error(f"cleanup safe_run error: {e}", exc_info=True)

    async def stop(self):
        """停止调度器（在 lifespan 中关闭）"""
        if not self._started:
            return
        try:
            self._started = False
            if self._loop_task:
                self._loop_task.cancel()
                try:
                    await self._loop_task
                except asyncio.CancelledError:
                    pass
                self._loop_task = None
            logger.info("AgentScheduler stopped")
        except Exception as e:
            logger.error(f"AgentScheduler stop error: {e}")

    async def _tick(self, level: str):
        """单次 tick：互斥检查 → 加 session → stream 执行 → 收尾"""
        try:
            from app.db.session import async_session_factory

            async with async_session_factory() as db:
                # 0. 清理同一 level 同时在跑的任务（防止并发）
                active = await self._get_active_sessions(db, level=level, limit=1)
                if active:
                    # 进一步判断是否"死亡"（超过 TICK_TIMEOUT_MINUTES）
                    stale = await self._get_active_sessions(
                        db, level=level, limit=1, stale_minutes=self.TICK_TIMEOUT_MINUTES
                    )
                    if stale:
                        # 标记死亡 session 为 failed
                        for dead in stale:
                            dead.status = "failed"
                            dead.finished_at = self._session_now()
                            dead.error_message = f"Stale session terminated by scheduler (> {self.TICK_TIMEOUT_MINUTES} min)"
                        await db.commit()
                        logger.warning(f"[{level}] terminated {len(stale)} stale sessions")
                    else:
                        logger.info(f"[{level}] already running (fresh), skip")
                        return

                # 1. 互斥检查（C 方案）
                if await self._should_skip(db, level):
                    logger.info(f"[{level}] skipped by mutex")
                    return

                # 2. 加载 prompt
                prompt_template = await self._load_prompt(db, level)
                if not prompt_template:
                    logger.warning(f"[{level}] no prompt template, skip")
                    return

                # 3. 大级：自动生成全路口日报（强制）
                # medium 视情况，small 不强制

                # 4. 插 session (running)
                session_id = f"sess-{uuid.uuid4().hex[:16]}"
                from app.models.agent_session import AgentSession

                intersection_id = None
                if level == "small":
                    intersection_id = await self._pick_hot_intersection(db)

                priority_map = {"big": 2, "medium": 3, "small": 4}
                session = AgentSession(
                    id=session_id,
                    trigger_type=level,
                    priority=priority_map.get(level, 5),
                    intersection_id=intersection_id,
                    auto_prompt=prompt_template,
                    status="running",
                    started_at=self._session_now(),
                )
                db.add(session)
                await db.commit()

                logger.info(f"[{level}] session {session_id} started (intersection={intersection_id})")

            # 5. 调 executor 跑（不持有 db session）
            summary, reasoning_steps = await self._execute_in_fresh_session(
                session_id=session_id,
                level=level,
                prompt=prompt_template,
                intersection_id=intersection_id,
            )

            # 6. 写回 session 状态（含 reasoning_steps）
            async with async_session_factory() as db:
                stmt = select(AgentSession).where(AgentSession.id == session_id)
                sess = (await db.execute(stmt)).scalar_one_or_none()
                if sess:
                    now = self._session_now()

                    def _serialize(v):
                        if hasattr(v, "value") and isinstance(v, __import__("enum").Enum):
                            return v.value
                        if isinstance(v, dict):
                            return {kk: _serialize(vv) for kk, vv in v.items()}
                        if isinstance(v, list):
                            return [_serialize(item) for item in v]
                        return v

                    meta = dict(sess.session_metadata or {})
                    msgs = list(meta.get("messages", []))
                    if not any(m.get("role") == "assistant" for m in msgs):
                        msgs.append({
                            "role": "assistant",
                            "content": summary or "",
                            "timestamp": now.isoformat(),
                            "steps": _serialize(reasoning_steps or []),
                            "tools_used": list(set(
                                s.get("action") or s.get("tool_name")
                                for s in (reasoning_steps or [])
                                if s.get("action") or s.get("tool_name")
                            )),
                        })
                    meta.update({"level": level, "auto_run": True})
                    meta["messages"] = msgs
                    meta["updated_at"] = now.isoformat()
                    sess.status = "done"
                    sess.finished_at = now
                    sess.summary = summary
                    sess.session_metadata = meta
                    await db.commit()

            # 7. 大级自动生成全路口日报（如果 agent 没主动调）
            # 括号修复: 原来是 `level == "big" and not summary or "report" not in (summary or "").lower()`，
            # 由于 and 优先级高于 or，中/小 tick 只要 summary 不含 "report" 也会触发误生成
            is_big_tick = (level == "big")
            agent_did_report = is_big_tick and summary and "report" in summary.lower()
            if is_big_tick and not agent_did_report:
                try:
                    await self._auto_generate_big_report(level)
                except Exception as e:
                    logger.error(f"Big auto report error: {e}")

        except Exception as e:
            logger.error(f"[{level}] tick error: {e}", exc_info=True)
            # 更新 session 状态为 failed
            try:
                from app.db.session import async_session_factory
                async with async_session_factory() as db:
                    stmt = select(AgentSession).where(
                        and_(
                            AgentSession.trigger_type == level,
                            AgentSession.status == "running"
                        )
                    ).order_by(AgentSession.started_at.desc()).limit(1)
                    sess = (await db.execute(stmt)).scalar_one_or_none()
                    if sess:
                        sess.status = "failed"
                        sess.error_message = str(e)[:500]
                        sess.finished_at = self._session_now()
                        await db.commit()
            except Exception:
                pass

    async def _should_skip(self, db, level: str) -> bool:
        """
        互斥规则 C：
        - small 时：60 min 内有大 tick 则 skip；10 min 内有 medium tick 则 skip
        - 大 / 中 不互斥，永远跑
        """
        if level != "small":
            return False

        from app.models.agent_session import AgentSession

        now = self._session_now()

        # 大 tick 在过去 60 min 内？
        big_ago = now - timedelta(minutes=self.SMALL_SKIP_AFTER_BIG_MINUTES)
        stmt_big = select(AgentSession).where(
            and_(
                AgentSession.trigger_type == "big",
                AgentSession.started_at >= big_ago,
                AgentSession.status.in_(["running", "done"]),
            )
        ).limit(1)
        if (await db.execute(stmt_big)).scalar_one_or_none():
            logger.info("small skip: big tick within 60 min")
            return True

        # medium tick 在过去 10 min 内？
        med_ago = now - timedelta(minutes=self.SMALL_SKIP_AFTER_MEDIUM_MINUTES)
        stmt_med = select(AgentSession).where(
            and_(
                AgentSession.trigger_type == "medium",
                AgentSession.started_at >= med_ago,
                AgentSession.status.in_(["running", "done"]),
            )
        ).limit(1)
        if (await db.execute(stmt_med)).scalar_one_or_none():
            logger.info("small skip: medium tick within 10 min")
            return True

        return False

    async def _get_active_sessions(self, db, level: str, limit: int = 1, stale_minutes: int = None):
        """查询正在执行的同 level session
        stale_minutes: 如果设置，只查询运行时长超过该值的 session（用于识别"死亡"的 session）
        """
        from app.models.agent_session import AgentSession

        if stale_minutes is not None:
            from datetime import timedelta
            cutoff = self._session_now() - timedelta(minutes=stale_minutes)
            stmt = select(AgentSession).where(
                and_(
                    AgentSession.trigger_type == level,
                    AgentSession.status == "running",
                    AgentSession.started_at < cutoff,
                )
            ).order_by(AgentSession.started_at.asc()).limit(limit)
        else:
            stmt = select(AgentSession).where(
                and_(
                    AgentSession.trigger_type == level,
                    AgentSession.status == "running"
                )
            ).limit(limit)
        return (await db.execute(stmt)).scalars().all()

    async def _load_prompt(self, db, level: str) -> Optional[str]:
        """从 system_prompts 表加载 prompt 模板"""
        from app.models.system_prompt import SystemPrompt
        stmt = select(SystemPrompt).where(
            and_(
                SystemPrompt.prompt_key == level,
                SystemPrompt.enabled == True,
            )
        )
        prompt_obj = (await db.execute(stmt)).scalar_one_or_none()
        return prompt_obj.content if prompt_obj else None

    async def _pick_hot_intersection(self, db) -> Optional[str]:
        """小 tick：找 1 个最拥堵的路口"""
        try:
            from app.models.intersection import Intersection
            from app.models.vehicle import TrafficFlowData
            from sqlalchemy import desc

            stmt = (
                select(Intersection.id, TrafficFlowData.detection_data)
                .join(TrafficFlowData, TrafficFlowData.intersection_id == Intersection.id)
                .where(Intersection.status == "active")
                .order_by(desc(TrafficFlowData.timestamp))
                .limit(20)
            )
            rows = (await db.execute(stmt)).all()

            scored = []
            for intersection_id, det in rows:
                if isinstance(det, dict):
                    c = float(det.get("congestion_level", 0))
                else:
                    c = 0
                scored.append((c, intersection_id))
            scored.sort(reverse=True)
            return scored[0][1] if scored else None
        except Exception as e:
            logger.warning(f"pick_hot_intersection failed: {e}")
            return None

    async def _execute_in_fresh_session(
        self,
        session_id: str,
        level: str,
        prompt: str,
        intersection_id: Optional[str]
    ) -> tuple:
        """调 AgentExecutor.stream_execute 跑。

        2026-07-22 修复：
        - 之前 scheduler 调用 executor.stream_execute 时没有注入带 db_session 的 tool_registry，
          导致工具调用时返回「数据库会话未初始化」。
        - 返回 (answer, reasoning_steps) 元组，供 _mark_session_done 持久化 assistant message。
        """
        from app.services.agent.agent_executor import get_agent_executor
        from app.services.agent.tool_registry import ToolRegistry
        from app.db.session import async_session_factory

        executor = get_agent_executor()

        last_answer = None
        reasoning_steps = []
        prev_registry = executor.tool_registry
        try:
            async with async_session_factory() as db:
                executor.tool_registry = ToolRegistry()
                executor.tool_registry.set_db_session(db)

                async for event in executor.stream_execute(
                    user_query=prompt,
                    session_id=session_id,
                    intersection_id=intersection_id,
                    trigger_type=level,
                    max_steps=15,
                ):
                    et = event.get("event")
                    if et == "done":
                        data = event.get("data", {})
                        last_answer = data.get("answer")
                        reasoning_steps = data.get("reasoning_steps", []) or []
                    elif et == "error":
                        logger.warning(f"[{level}] event error: {event.get('data')}")
        except Exception as e:
            logger.error(f"execute_in_fresh sess={session_id} error: {e}", exc_info=True)
        finally:
            executor.tool_registry = prev_registry

        return last_answer, reasoning_steps

    async def _auto_generate_big_report(self, level: str):
        """大 tick 后兜底：自动生成全路口日报（如果 Agent 没主动调）"""
        # 双保险：即使调度器误传 level，也只允许 big 调用
        if level != "big":
            logger.warning(
                f"_auto_generate_big_report called with level={level!r}, "
                f"this should only happen for big ticks. Aborting."
            )
            return
        try:
            from app.services.agent.tool_registry import ToolRegistry
            from app.db.session import async_session_factory

            async with async_session_factory() as db:
                registry = ToolRegistry()
                registry.set_db_session(db)
                res = await registry.generate_persistent_report(
                    scope="all",
                    report_date=self._now().date().isoformat(),  # 2026-07-25: 显式传今天（Asia/Shanghai）
                    generated_by="big",
                )
                logger.info(f"Big auto-report result: success={res.get('success')}")
                registry.set_db_session(None)
        except Exception as e:
            logger.error(f"Auto big report failed: {e}")

    async def _cleanup_expired(self):
        """
        每天 04:30 清理过期数据：
        - agent_sessions: 7 天前
        - agent_reports: 30 天前 (SQL 删除 + 本地 .md 文件删除)
        """
        try:
            from app.db.session import async_session_factory
            from app.models.agent_session import AgentSession
            from app.models.agent_report import AgentReport
            import os

            now = self._session_now()
            sessions_cutoff = now - timedelta(days=self.SESSION_RETENTION_DAYS)
            reports_cutoff = now - timedelta(days=self.REPORT_RETENTION_DAYS)

            async with async_session_factory() as db:
                # 删除 sessions
                stmt_sess = delete(AgentSession).where(
                    AgentSession.started_at < sessions_cutoff
                )
                sess_result = await db.execute(stmt_sess)
                sess_count = sess_result.rowcount

                # 删除 reports
                stmt_rep = delete(AgentReport).where(
                    AgentReport.generated_at < reports_cutoff
                )
                rep_result = await db.execute(stmt_rep)
                rep_rows = rep_result.fetchall()
                rep_count = len(rep_rows)

                # 删除文件
                for row in rep_rows:
                    md_path = row[0] if row else None
                    if md_path and os.path.exists(md_path):
                        try:
                            os.remove(md_path)
                        except OSError:
                            pass

                await db.commit()
                logger.info(
                    f"Cleanup: removed {sess_count} sessions (>7d), "
                    f"{rep_count} reports (>30d)"
                )
        except Exception as e:
            logger.error(f"Cleanup error: {e}", exc_info=True)

    async def trigger_manual(
        self,
        level: str,
        query: Optional[str] = None,
        background_tasks=None,  # FastAPI BackgroundTasks，传进来就用，没传就走 loop
    ) -> str:
        """
        手动触发 Agent（前端按钮调用）

        返回 session_id。直接 await 跑完后把 session 状态写回 done。
        """
        from app.db.session import async_session_factory
        from app.models.agent_session import AgentSession

        async with async_session_factory() as db:
            prompt_template = await self._load_prompt(db, level)
            # 手动时把 query 拼进 prompt
            if query and prompt_template:
                full_prompt = prompt_template.replace("{query}", query)
            elif query:
                full_prompt = query
            else:
                full_prompt = prompt_template or f"请执行 {level} 级巡检"

            session_id = f"sess-{uuid.uuid4().hex[:16]}"
            priority_map = {"big": 2, "medium": 3, "small": 4, "manual": 1}
            session = AgentSession(
                id=session_id,
                trigger_type="manual" if level == "manual" else level,
                priority=priority_map.get(level, 5),
                intersection_id=None,
                user_query=query,
                auto_prompt=full_prompt,
                status="running",
                started_at=self._session_now(),
            )
            db.add(session)
            await db.commit()

        # 直接 await 执行；执行完后写回 session done 状态
        try:
            summary, reasoning_steps = await self._execute_in_fresh_session(
                session_id=session_id,
                level=level,
                prompt=full_prompt,
                intersection_id=None,
            )
        except Exception as e:
            logger.error(f"trigger_manual sess={session_id} execute raised: {e}", exc_info=True)
            await self._mark_session_failed(session_id, str(e))
            raise

        # 写回 session 状态为 done（与 _tick 路径对齐）
        await self._mark_session_done(
            session_id, summary, reasoning_steps,
            trigger_type=("manual" if level == "manual" else level)
        )
        return session_id

    async def _mark_session_done(self, session_id: str, summary: str, reasoning_steps: list, trigger_type: str):
        """写回 session 状态 = done，并把 assistant message（含 steps）写入 session_metadata['messages']"""
        try:
            from app.db.session import async_session_factory
            from app.models.agent_session import AgentSession
            from sqlalchemy import select

            def _serialize(v):
                if hasattr(v, "value") and isinstance(v, __import__("enum").Enum):
                    return v.value
                if isinstance(v, dict):
                    return {kk: _serialize(vv) for kk, vv in v.items()}
                if isinstance(v, list):
                    return [_serialize(item) for item in v]
                return v

            async with async_session_factory() as db:
                stmt = select(AgentSession).where(AgentSession.id == session_id)
                sess = (await db.execute(stmt)).scalar_one_or_none()
                if sess:
                    now = self._session_now()
                    sess.status = "done"
                    sess.finished_at = now
                    sess.summary = summary
                    # 追加 assistant message 到 messages（不覆盖已存在的 user 消息）
                    meta = dict(sess.session_metadata or {})
                    msgs = list(meta.get("messages", []))
                    if not any(m.get("role") == "assistant" for m in msgs):
                        msgs.append({
                            "role": "assistant",
                            "content": summary or "",
                            "timestamp": now.isoformat(),
                            "steps": _serialize(reasoning_steps or []),
                            "tools_used": list(set(
                                s.get("action") or s.get("tool_name")
                                for s in (reasoning_steps or [])
                                if s.get("action") or s.get("tool_name")
                            )),
                        })
                    meta.update({
                        "level": trigger_type,
                        "auto_run": False,
                        "manual": True,
                    })
                    meta["messages"] = msgs
                    meta["updated_at"] = now.isoformat()
                    sess.session_metadata = meta
                    await db.commit()
                    logger.info(f"[MANUAL-DONE] sess={session_id} status=done, msgs={len(msgs)}")
        except Exception as e:
            logger.error(f"_mark_session_done error: {e}", exc_info=True)

    async def _mark_session_failed(self, session_id: str, error_msg: str):
        """写回 session 状态 = failed"""
        try:
            from app.db.session import async_session_factory
            from app.models.agent_session import AgentSession
            from sqlalchemy import select

            async with async_session_factory() as db:
                stmt = select(AgentSession).where(AgentSession.id == session_id)
                sess = (await db.execute(stmt)).scalar_one_or_none()
                if sess:
                    sess.status = "failed"
                    sess.finished_at = self._session_now()
                    sess.error_message = error_msg[:500]
                    await db.commit()
                    logger.info(f"[MANUAL-FAIL] sess={session_id} status=failed")
        except Exception as e:
            logger.error(f"_mark_session_failed error: {e}", exc_info=True)


# 全局单例
agent_scheduler = AgentScheduler()
