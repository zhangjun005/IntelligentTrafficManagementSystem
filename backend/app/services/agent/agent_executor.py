"""
Agent 执行器核心 v4 (最终版) - 2026-07-20 阶段 3 子任务 A
基于 ReAct (Reasoning + Acting) 推理框架
集成 Phase 1: 降级记忆、熔断器、限流器、Checkpoint
集成 Phase 2: Typed State、Reducer函数、Schema化工具
集成 Phase 3: 结构化日志、健康检查、监控、告警

迁移说明:
- 原 agent_executor_v4.py → 本文件
- 原 agent_executor.py (v1, 1448 行) → _legacy/agent_executor_v1.py
- 旧类名 AgentExecutorV4 在此文件仍可用 (向后兼容)
- 新代码应使用 AgentExecutor / get_agent_executor
"""
import asyncio
import json
import logging
import time
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from functools import wraps

from app.core.config import settings
from app.schemas.agent import (
    ReasoningStep, AgentQueryResponse, ActionType, OptionItem
)

logger = logging.getLogger(__name__)


# ============================================================================
# Phase 4: 把原 agent_executor_v4.py 的所有内容搬到这里
# ============================================================================
# 由于文件 710 行，下面用 file-merge 而非 inline 重写整个类。
# 实现来自原 v4 文件，未做逻辑修改。

class AgentExecutorV4:
    """
    Agent 执行器 v4 (最终版)

    集成功能:
    Phase 1 - 稳定性:
    ✓ 多级降级记忆系统 (Redis → 内存 → null)
    ✓ 熔断器和限流器保护
    ✓ Checkpoint 断点恢复

    Phase 2 - 类型安全:
    ✓ Typed State 定义
    ✓ Reducer 函数管理状态更新
    ✓ Schema化工具定义

    Phase 3 - 可观测性:
    ✓ 结构化日志
    ✓ 健康检查端点
    ✓ 监控和告警
    ✓ 会话追踪
    """

    def __init__(
        self,
        tool_registry: Optional[Any] = None,
        llm_client: Optional[Any] = None,
        max_steps: int = 10
    ):
        self.tool_registry = tool_registry
        self.llm_client = llm_client
        self.max_steps = max_steps

        # 组件初始化延迟到首次使用
        self._protection_service = None
        self._memory = None
        self._checkpoint_manager = None
        self._tracer = None
        self._metrics = None
        self._monitor = None

        # 日志记录器必须先于 LLM 客户端初始化
        self._log = logger

        # 初始化LLM客户端
        self._init_llm_client()

    # ========== 属性访问器（延迟初始化）==========

    @property
    def protection_service(self):
        if self._protection_service is None:
            from app.services.agent.protection import get_protection_service
            self._protection_service = get_protection_service()
        return self._protection_service

    @property
    def tracer(self):
        if self._tracer is None:
            from app.services.agent.observability import get_tracer
            self._tracer = get_tracer()
        return self._tracer

    @property
    def metrics(self):
        if self._metrics is None:
            from app.services.agent.observability import get_metrics
            self._metrics = get_metrics()
        return self._metrics

    @property
    def monitor(self):
        if self._monitor is None:
            from app.services.agent.observability import get_agent_monitor
            self._monitor = get_agent_monitor()
        return self._monitor

    async def _get_memory(self):
        if self._memory is None:
            from app.services.agent.memory import get_memory_wrapper
            self._memory = await get_memory_wrapper()
        return self._memory

    async def _get_checkpoint_manager(self):
        if self._checkpoint_manager is None:
            from app.services.agent.memory import get_checkpoint_manager
            self._checkpoint_manager = await get_checkpoint_manager()
        return self._checkpoint_manager

    def _init_llm_client(self):
        if not self.llm_client and settings.LLM_ENABLED and settings.LLM_API_KEY:
            try:
                from openai import OpenAI
                self.llm_client = OpenAI(
                    api_key=settings.LLM_API_KEY,
                    base_url=settings.LLM_BASE_URL
                )
                self._log.info("Agent V4 LLM client initialized", extra={"model": settings.LLM_MODEL})
            except Exception as e:
                self._log.error(f"Failed to initialize LLM client: {e}")

    # ========== 主执行方法 ==========

    async def execute(
        self,
        user_query: str,
        session_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        show_reasoning: bool = True,
        max_steps: int = 10
    ) -> AgentQueryResponse:
        """
        执行 ReAct 推理循环

        完整流程：
        1. 请求验证和限流检查
        2. 初始化状态
        3. 加载上下文
        4. ReAct推理循环
        5. 结果保存和响应
        """
        start_time = time.time()
        session_id = session_id or str(uuid.uuid4())
        request_id = str(uuid.uuid4())

        # 记录日志
        self._log.info(
            "Agent request started",
            extra={
                "session_id": session_id,
                "request_id": request_id,
                "query": user_query[:100],
                "intersection_id": intersection_id
            }
        )

        # 记录指标
        self.metrics.requests_in_progress.inc()
        self.monitor.session_monitor.start_session(session_id, user_query, intersection_id)

        try:
            # ========== 1. 限流检查 ==========
            allowed, reason = await self.protection_service.check_limits(session_id)
            if not allowed:
                self._log.warning(
                    "Request rate limited",
                    extra={"session_id": session_id, "reason": reason}
                )
                self.metrics.rate_limited.inc(reason="limit_check")

                return self._create_error_response(
                    session_id, f"请求受限: {reason}", start_time
                )

            # ========== 2. 初始化状态 ==========
            state = self._create_initial_state(
                session_id, user_query, intersection_id, max_steps
            )

            # ========== 3. 加载上下文 ==========
            memory = await self._get_memory()
            context_data = await self._load_context(memory, session_id, user_query, intersection_id)

            # ========== 4. 构建提示词 ==========
            system_prompt = self._build_system_prompt(
                context_data.get("history", ""),
                context_data.get("patterns", [])
            )

            # ========== 5. 保存用户消息 ==========
            await self._save_message(memory, session_id, "user", user_query, {"intersection_id": intersection_id})

            # ========== 6. ReAct 推理循环 ==========
            final_result = await self._run_reasoning_loop(
                state, system_prompt, user_query,
                intersection_id, start_time
            )

            # ========== 7. 保存结果 ==========
            if final_result.get("success"):
                await self._save_message(
                    memory, session_id, "assistant",
                    final_result.get("answer", ""),
                    {"confidence": final_result.get("confidence", 0.8)}
                )

                # 保存成功模式
                if final_result.get("confidence", 0) > 0.7:
                    await self._save_successful_pattern(
                        memory, session_id, user_query,
                        intersection_id, final_result
                    )

            # ========== 8. 记录指标 ==========
            duration_ms = int((time.time() - start_time) * 1000)
            reasoning_steps = state.get("reasoning_steps", [])
            context = state.get("context", [])

            self.metrics.reasoning_steps.observe(len(reasoning_steps))
            self.metrics.request_duration.observe(duration_ms / 1000)
            self.metrics.requests_total.inc(status="success")
            self.metrics.requests_in_progress.dec()

            # 记录到性能分析器
            self.monitor.record_request(session_id, duration_ms, True)
            self.monitor.session_monitor.end_session(session_id, "completed")

            # 记录日志
            self._log.info(
                "Agent request completed",
                extra={
                    "session_id": session_id,
                    "duration_ms": duration_ms,
                    "steps": len(reasoning_steps),
                    "success": True
                }
            )

            return AgentQueryResponse(
                answer=final_result.get("answer", ""),
                session_id=session_id,
                confidence=final_result.get("confidence", 0.5),
                reasoning_steps=reasoning_steps if show_reasoning else [],
                sources=self._extract_sources(reasoning_steps),
                tools_used=list(set(s.get("tool_name") for s in reasoning_steps if s.get("tool_name"))),
                duration_ms=duration_ms,
                options=self._generate_options(user_query, context, reasoning_steps),
                data_summary=self._extract_data_summary(context)
            )

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            self._log.error(
                f"Agent execution error: {e}",
                extra={"session_id": session_id},
                exc_info=True
            )

            self.metrics.requests_total.inc(status="error")
            self.metrics.errors_total.inc(type=type(e).__name__, source="agent_execution")
            self.monitor.record_request(session_id, duration_ms, False)
            self.monitor.session_monitor.end_session(session_id, "failed")

            # 触发告警
            self.monitor.trigger_alert(
                level="error",
                alert_type="high_error_rate",
                message=f"Agent执行失败: {str(e)[:100]}",
                session_id=session_id,
                details={"error_type": type(e).__name__}
            )

            return self._create_error_response(session_id, str(e), start_time)

    # ========== 内部方法 ==========

    def _create_initial_state(
        self,
        session_id: str,
        user_query: str,
        intersection_id: Optional[str],
        max_steps: int
    ) -> Dict[str, Any]:
        """创建初始状态"""
        from app.services.agent.state import create_initial_state, ReasoningStatus

        state = create_initial_state(
            session_id=session_id,
            user_query=user_query,
            intersection_id=intersection_id,
            max_steps=max_steps
        )
        state["reasoning_status"] = ReasoningStatus.PENDING
        state["started_at"] = datetime.now().isoformat()
        return state

    async def _load_context(self, memory, session_id: str, user_query: str, intersection_id: Optional[str]) -> Dict:
        """加载上下文"""
        context_data = {"history": "", "patterns": []}

        try:
            context_data["history"] = await memory.get_conversation_context(session_id, limit=10)
        except Exception as e:
            self._log.warning(f"Failed to load history: {e}")

        try:
            context_data["patterns"] = await memory.find_similar_patterns(
                pattern_type="traffic_analysis",
                current_context={"query": user_query, "intersection_id": intersection_id},
                top_k=2
            )
        except Exception as e:
            self._log.warning(f"Failed to load patterns: {e}")

        return context_data

    async def _save_message(self, memory, session_id: str, role: str, content: str, metadata: Dict):
        """保存消息"""
        try:
            await memory.add_conversation(
                session_id=session_id,
                role=role,
                content=content,
                metadata=metadata
            )
        except Exception as e:
            self._log.warning(f"Failed to save message: {e}")

    async def _save_successful_pattern(self, memory, session_id: str, query: str, intersection_id: Optional[str], result: Dict):
        """保存成功模式"""
        try:
            await memory.save_successful_pattern(
                pattern_type="traffic_analysis",
                problem_context={"query": query, "intersection_id": intersection_id},
                solution={"summary": result.get("answer", ""), "tools": result.get("tools_used", [])},
                success_metrics={"confidence": result.get("confidence", 0.8), "steps": len(result.get("reasoning_steps", []))}
            )
        except Exception as e:
            self._log.warning(f"Failed to save pattern: {e}")

    async def _run_reasoning_loop(
        self,
        state: Dict[str, Any],
        system_prompt: str,
        user_query: str,
        intersection_id: Optional[str],
        start_time: float
    ) -> Dict[str, Any]:
        """ReAct推理循环"""
        from app.services.agent.state import (
            ReasoningStatus, StepStatus,
            add_reasoning_step, add_context_item, increment_step
        )

        state["reasoning_status"] = ReasoningStatus.RUNNING
        max_steps = state.get("max_steps", 10)

        for step_num in range(1, max_steps + 1):
            try:
                # 保存Checkpoint
                checkpoint_mgr = await self._get_checkpoint_manager()
                if checkpoint_mgr:
                    await checkpoint_mgr.save_checkpoint(
                        session_id=state["session_id"],
                        step=step_num,
                        state=state.copy()
                    )

                # 更新会话监控
                self.monitor.session_monitor.update_session(state["session_id"], step=step_num)

                # Thought
                action_plan = await self._reasoning_step(
                    system_prompt, user_query, state, step_num
                )

                # 检查是否完成
                if action_plan.get("is_final") or action_plan.get("action_type") == "final_answer":
                    state["reasoning_status"] = ReasoningStatus.COMPLETED
                    return {
                        "success": True,
                        "answer": action_plan.get("thought") or action_plan.get("answer", ""),
                        "confidence": action_plan.get("confidence", 0.8),
                        "reasoning_steps": state.get("reasoning_steps", [])
                    }

                # Action
                tool_name = action_plan.get("tool_name", "")
                tool_args = action_plan.get("tool_args", {})

                if not tool_name:
                    failed_step = {
                        "step": step_num,
                        "thought": action_plan.get("thought", "无法确定行动"),
                        "status": StepStatus.FAILED
                    }
                    state["reasoning_steps"] = add_reasoning_step(state.get("reasoning_steps", []), failed_step)
                    continue

                # 执行工具
                tool_result = await self._execute_tool_with_protection(
                    tool_name, tool_args, intersection_id, state
                )

                # 更新状态
                completed_step = {
                    "step": step_num,
                    "thought": action_plan.get("thought", ""),
                    "action": tool_name,
                    "args": tool_args,
                    "observation": self._truncate_observation(str(tool_result.get("result", ""))),
                    "status": StepStatus.COMPLETED if tool_result.get("success") else StepStatus.FAILED
                }
                state["reasoning_steps"] = add_reasoning_step(state.get("reasoning_steps", []), completed_step)
                state["context"] = add_context_item(state.get("context", []), tool_name, str(tool_result.get("result", "")))
                state["current_step"] = increment_step(state.get("current_step", 0))

                # 检查熔断器
                if state.get("circuit_breaker_open"):
                    state["reasoning_status"] = ReasoningStatus.CIRCUIT_BROKEN
                    self.monitor.trigger_alert(
                        level="warning",
                        alert_type="circuit_broken",
                        message=f"Circuit breaker opened for tool: {tool_name}",
                        session_id=state["session_id"]
                    )
                    break

            except Exception as e:
                self._log.error(f"Error in step {step_num}: {e}")
                state["error_count"] = state.get("error_count", 0) + 1
                self.monitor.session_monitor.update_session(
                    state["session_id"], error=str(e)
                )

        # 达到最大步数
        state["reasoning_status"] = ReasoningStatus.COMPLETED
        return {
            "success": True,
            "answer": self._generate_summary(state),
            "confidence": 0.6,
            "reasoning_steps": state.get("reasoning_steps", [])
        }

    async def _reasoning_step(
        self,
        system_prompt: str,
        user_query: str,
        state: Dict[str, Any],
        step_num: int
    ) -> Dict[str, Any]:
        """执行单个推理步骤"""
        from app.services.agent.state import add_reasoning_step

        llm_start = time.time()

        history = self._format_history(state.get("context", []))
        steps = state.get("reasoning_steps", [])

        prompt = self._build_reasoning_prompt(system_prompt, user_query, history, steps, step_num)

        # LLM调用
        response = await self._call_llm(prompt)

        llm_duration = int((time.time() - llm_start) * 1000)
        self.metrics.llm_calls_total.inc(status="success")
        self.metrics.llm_duration.observe(llm_duration / 1000)

        self._log.debug(
            f"LLM call completed",
            extra={"duration_ms": llm_duration, "step": step_num}
        )

        try:
            return self._parse_llm_response(response)
        except Exception as e:
            self._log.warning(f"Failed to parse LLM response: {e}")
            return {"is_final": True, "thought": response.strip(), "confidence": 0.7}

    async def _execute_tool_with_protection(
        self,
        tool_name: str,
        args: Dict[str, Any],
        intersection_id: Optional[str],
        state: Dict[str, Any]
    ) -> Dict[str, Any]:
        """带保护的工具执行"""
        tool_start = time.time()

        if intersection_id and 'intersection_id' not in args:
            args['intersection_id'] = intersection_id

        # Schema 过滤：剥除 LLM 传入但工具不支持的参数（不计入熔断失败）
        args, stripped = self._sanitize_tool_args(tool_name, args)
        if stripped:
            self._log.warning(
                f"[TOOL] {tool_name} stripped unsupported args: {stripped}"
            )
            # 同步到 state 暴露给 reasoning_steps / 前端调试
            state.setdefault("stripped_args_log", []).append({
                "tool": tool_name, "stripped": stripped
            })

        tool_cb = self.protection_service.get_tool_circuit_breaker(tool_name)

        try:
            result = await tool_cb.call(self._execute_tool, tool_name, args)
            duration_ms = int((time.time() - tool_start) * 1000)

            self.metrics.tool_calls_total.inc(tool=tool_name, status="success")
            self.metrics.tool_duration.observe(duration_ms / 1000, tool=tool_name, status="success")
            self.monitor.session_monitor.update_session(state["session_id"], tool_used=tool_name)

            return {"success": True, "result": result, "duration_ms": duration_ms}

        except Exception as e:
            duration_ms = int((time.time() - tool_start) * 1000)
            self.metrics.tool_calls_total.inc(tool=tool_name, status="error")

            from app.services.agent.protection import CircuitBreakerOpenError
            if isinstance(e, CircuitBreakerOpenError):
                state["circuit_breaker_open"] = True

            return {"success": False, "result": f"工具执行失败: {str(e)}", "duration_ms": duration_ms, "error": str(e)}

    def _sanitize_tool_args(
        self,
        tool_name: str,
        args: Dict[str, Any]
    ) -> tuple[Dict[str, Any], list[str]]:
        """
        根据工具的 parameters schema 过滤 args。
        剥除 LLM 传了但工具不接受的参数（不计入熔断失败）。

        Returns:
            (cleaned_args, stripped_keys)
        """
        try:
            from app.services.agent.tool_registry import ToolRegistry
            tr = self.tool_registry or ToolRegistry()
            tools = tr.get_available_tools()
            schema = next((t["parameters"] for t in tools if t["name"] == tool_name), None)
            if not schema:
                # 工具不在 schema 列表里（非常用工具），照旧透传，让 _execute_tool 兜底
                return args, []
            allowed = set(schema.keys())
            stripped = [k for k in args if k not in allowed]
            cleaned = {k: v for k, v in args.items() if k in allowed}
            return cleaned, stripped
        except Exception as e:
            self._log.warning(f"sanitize_tool_args error for {tool_name}: {e}")
            return args, []

    async def _execute_tool(self, tool_name: str, args: Dict[str, Any]) -> str:
        """执行工具"""
        if not self.tool_registry:
            from app.services.agent.tool_registry import ToolRegistry
            self.tool_registry = ToolRegistry()

        if hasattr(self.tool_registry, tool_name):
            func = getattr(self.tool_registry, tool_name)
            # 鲁棒参数处理：先尝试用 LLM 传入的 args 执行，
            # 若失败原因是非法参数 (TypeError unexpected keyword),
            # 剥除工具签名不接受的参数重试（不计入熔断失败）。
            try:
                result = await func(**args)
            except TypeError as e:
                if "unexpected keyword argument" not in str(e):
                    raise
                # 解析非法 kwarg 名称，剥除后重试
                import re
                m = re.search(r"unexpected keyword argument '(\w+)'", str(e))
                if not m:
                    raise
                bad_kw = m.group(1)
                self._log.warning(
                    f"[TOOL] strip unsupported arg '{bad_kw}' for {tool_name}, "
                    f"retrying with cleaned args"
                )
                cleaned_args = {k: v for k, v in args.items() if k != bad_kw}
                result = await func(**cleaned_args)
            if isinstance(result, dict):
                return json.dumps(result, ensure_ascii=False, indent=2)
            return str(result)
        return f"工具 {tool_name} 不存在"

    def resolve_approval(self, approval_token: str, approved: bool) -> None:
        """
        前端审批回调（供 FastAPI endpoint 调用）：
        根据 approval_token 找到对应 future 并注入结果，唤醒协程继续执行。
        """
        futures = getattr(self, "_approval_futures", {})
        future = futures.get(approval_token)
        self._log.info(
            f"[APPROVAL] resolve_approval called: token={approval_token} approved={approved} found={future is not None}"
        )
        if future and not future.done():
            future.get_loop().call_soon_threadsafe(future.set_result, approved)
        else:
            self._log.warning(f"resolve_approval: token={approval_token} not found or already resolved")

    async def _call_llm(self, prompt: str) -> str:
        """调用LLM"""
        if not self.llm_client:
            self._init_llm_client()

        if not self.llm_client:
            return json.dumps({"is_final": True, "thought": "LLM服务未启用", "confidence": 0.0})

        cb = self.protection_service.llm_circuit_breaker
        try:
            return await cb.call(self._do_llm_call, prompt)
        except Exception as e:
            self._log.error(f"LLM call failed: {e}")
            self.metrics.llm_calls_total.inc(status="error")
            self.metrics.circuit_breaker_trips.inc(circuit="llm")
            return json.dumps({"is_final": True, "thought": f"LLM调用失败: {str(e)}", "confidence": 0.0})

    async def _do_llm_call(self, prompt: str) -> str:
        """实际LLM调用"""
        try:
            response = self.llm_client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": "你是一个专业的智能交通管理助手，请严格按照要求的JSON格式输出。"},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=32768,
                temperature=0.3
            )

            if response.usage:
                self.metrics.llm_tokens.inc(response.usage.prompt_tokens, type="prompt")
                self.metrics.llm_tokens.inc(response.usage.completion_tokens, type="completion")

            return response.choices[0].message.content
        except Exception as e:
            raise

    # ========== 辅助方法 ==========

    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0]
        elif "```" in response:
            response = response.split("```")[1].split("```")[0]
        return json.loads(response.strip())

    def _build_reasoning_prompt(self, system_prompt: str, user_query: str, history: str, steps: List[Dict], step_num: int) -> str:
        steps_summary = self._format_steps(steps)
        return f"""{system_prompt}

## 当前任务
用户问题: {user_query}

## 推理历史 (已完成 {len(steps)} 步)
{steps_summary}

## 当前已获取的信息
{history if history else "（暂无历史信息）"}

## 请决定下一步行动

请分析当前状态，选择以下行动之一：

1. 如果问题可以直接回答，输出 JSON：
{{"is_final": true, "thought": "你的最终回答", "confidence": 0.9}}

2. 如果需要调用工具，输出 JSON：
{{"action_type": "tool_call", "tool_name": "工具名称", "tool_args": {{"参数名": "参数值"}}, "thought": "你的推理过程"}}

请只输出 JSON，不要有其他内容："""

    def _build_system_prompt(self, history_context: str = "", similar_patterns: List[Dict] = None) -> str:
        # 注入当前时间（Asia/Shanghai）—— 2026-07-25 修复
        # 之前没告诉 LLM "今天是几号"，导致 AI 在生成 report_date 时凭训练数据瞎猜（曾误报 2026-07-22）
        from datetime import datetime as _dt_now
        try:
            import pytz
            now_local = _dt_now.now(pytz.timezone("Asia/Shanghai"))
        except Exception:
            now_local = _dt_now.now()
        now_str = now_local.strftime("%Y-%m-%d %H:%M:%S")
        today_str = now_local.strftime("%Y-%m-%d")

        base_prompt = f"""你是一个专业的智能交通管理Agent，负责分析交通数据并回答用户问题。

## 当前时间（Asia/Shanghai）
- 现在: {now_str}
- 今天: {today_str}
- 用户问"今天""昨天""本周"等时间词时，必须按上述时间换算，不要凭训练数据猜测。

工作流程：
1. **Thought**: 分析问题，决定是否需要获取更多信息
2. **Action**: 调用合适的工具
3. **Observation**: 分析工具返回的数据
4. **Final**: 给出包含具体数值的完整回答

回答格式要求：
- 包含具体路口名称和数据
- 排序信息（如：第1名、第2名...）
- 关键发现
- 数据支撑

## 工具使用铁律（2026-07-22 加）
- **只能调用真实注册的工具**。下方"已注册工具列表"里的工具才能 call，不要编造/臆想工具名。
- 用户问"系统状态怎么样""整体运行如何"时，使用 `get_system_overview`。
- 用户问"X 路口怎么样"时，使用 `get_traffic_status(intersection_id="X")`。
- 用户问"哪里最堵"时，使用 `get_congestion_ranking()`。
- 用户问"近期/最近自动巡检""今天大级/中级/小级做了什么"时，使用 `get_recent_auto_diagnostics(hours=24, limit=20)`。
- 多路口对比用 `compare_intersections`，设备状况用 `query_device_status`。
- 如果你确实需要的数据在已注册工具里没有，**直接告诉用户**"该数据当前不可查"，不要编造数据。
- 调工具时传的参数必须是它 schema 允许的，否则工具会失败。
- **execute 类工具（信号调整/设备控制/语音播报等）大胆调用**，调用时会弹出审批卡让用户点 Allow/Deny，用户拒绝后操作不执行。不要因为"担心有风险"就主动拒绝调用，那是你的职责。
"""

        # 注入真实工具列表 — 防止 LLM 幻觉（2026-07-22 修复）
        # 2026-07-25: 加 ToolRegistry 的 import，self.tool_registry 为 None 时不再 NameError
        from app.services.agent.tool_registry import ToolRegistry
        try:
            registry_tools = self.tool_registry.get_available_tools() if self.tool_registry else \
                              ToolRegistry().get_available_tools()
            tools_lines = []
            for t in registry_tools:
                params_text = self._format_tool_params(t.get("parameters") or {})
                line = f"- `{t['name']}` ({t['category']}): {t['description']}"
                if params_text:
                    line += f"\n  参数: {params_text}"
                tools_lines.append(line)
            tools_text = "\n".join(tools_lines)
            base_prompt += (
                f"\n\n## 已注册工具列表（共 {len(registry_tools)} 个）\n{tools_text}\n\n"
                f"调用工具时，**只使用上表声明的参数**，不要传未声明的字段。"
            )
        except Exception:
            pass

        if history_context:
            base_prompt += f"\n\n## 历史对话上下文\n{history_context}"

        if similar_patterns:
            base_prompt += "\n\n## 历史成功案例参考"
            for i, pattern in enumerate(similar_patterns[:2], 1):
                base_prompt += f"\n案例 {i}: {pattern.get('solution', {}).get('summary', '无描述')[:100]}"

        return base_prompt

    def _format_history(self, context: List[Dict]) -> str:
        if not context:
            return ""
        lines = []
        for c in context:
            obs = c.get('observation', '')[:300]
            lines.append(f"- [{c.get('tool', 'unknown')}]: {obs}")
        return "\n".join(lines)

    def _format_tool_params(self, parameters: Dict[str, Any]) -> str:
        """把工具参数 schema 翻译成 LLM 友好的自然语言描述"""
        if not parameters:
            return ""
        parts = []
        for pname, spec in parameters.items():
            ptype = spec.get("type", "any")
            required = spec.get("required", False)
            default = spec.get("default")
            desc = spec.get("description", "")
            enum = spec.get("enum")
            req_marker = "必填" if required else f"选填（默认 {default}）" if default is not None else "选填"
            enum_text = f" 可选值: {', '.join(map(str, enum))}。" if enum else ""
            parts.append(f"{pname}={ptype}({req_marker}){': ' + desc if desc else ''}{enum_text}")
        return "; ".join(parts)

    def _format_steps(self, steps: List[Dict]) -> str:
        if not steps:
            return "（这是第一步推理）"
        return "\n".join(f"步骤 {s.get('step')}: {s.get('thought', '')[:50]}... → {s.get('action', '无')}" for s in steps)

    def _truncate_observation(self, observation: str, max_length: int = 500) -> str:
        if len(observation) <= max_length:
            return observation
        return observation[:max_length] + f"\n...（共 {len(observation)} 字符）"

    def _generate_summary(self, state: Dict) -> str:
        context = state.get("context", [])
        if not context:
            return "抱歉，分析超时且未能获取足够信息。"
        tools = list(set(c.get('tool', '') for c in context))
        return f"基于 {len(context)} 步分析，调用的工具: {', '.join(tools)}"

    def _create_error_response(self, session_id: str, error: str, start_time: float) -> AgentQueryResponse:
        return AgentQueryResponse(
            answer=f"Agent执行出错: {error}",
            session_id=session_id,
            confidence=0.0,
            reasoning_steps=[],
            sources=[],
            tools_used=[],
            duration_ms=int((time.time() - start_time) * 1000)
        )

    def _extract_sources(self, steps: List[Dict]) -> List[str]:
        sources = set()
        source_map = {
            "get_traffic_status": "实时交通数据", "get_incident_list": "事故数据",
            "get_congestion_ranking": "拥堵排名", "get_emergency_vehicles": "紧急车辆",
            "get_traffic_forecast": "交通预测", "generate_report": "报告数据"
        }
        for step in steps:
            if step.get("action"):
                sources.add(source_map.get(step["action"], step["action"]))
        return list(sources)

    def _generate_options(self, user_query: str, context: List[Dict], steps: List[Dict]) -> List[OptionItem]:
        options = []
        used = set(s.get("action") for s in steps if s.get("action"))
        if "get_traffic_status" in used:
            options.append(OptionItem(id="view_detail", label="查看详情", description="查看详细数据", action="query", value="查看详情", icon="DataLine", priority=90))
        if "get_congestion_ranking" in used:
            options.append(OptionItem(id="view_ranking", label="查看排名", description="查看拥堵排名", action="query", value="查看排名", icon="TrendCharts", priority=80))
        options.append(OptionItem(id="predict", label="预测交通", description="预测未来流量", action="analyze", value="预测", icon="Timer", priority=60))
        return sorted(options, key=lambda x: x.priority, reverse=True)[:6]

    def _extract_data_summary(self, context: List[Dict]) -> Dict[str, Any]:
        return {"metrics": [], "key_findings": [], "has_chart_data": False}

    # ========== Agent V3: 流式 SSE 执行 ==========

    async def stream_execute(
        self,
        user_query: str,
        session_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        trigger_type: str = "user",
        max_steps: int = 10,
    ):
        """
        流式执行 Agent 任务，每一步 yield 一个 SSE 事件字典

        事件类型:
        - {"event": "thinking", "data": {...}}     推理思考
        - {"event": "action", "data": {...}}       工具调用
        - {"event": "observation", "data": {...}}   观察结果（含工具返回）
        - {"event": "token", "data": {"text": "..."}} 最终答案流
        - {"event": "done", "data": {...}}          完成
        - {"event": "error", "data": {...}}         错误

        不会修改任何状态，通过外部传 db 插入 agent_sessions 表
        """
        from app.services.agent.state import (
            ReasoningStatus, StepStatus,
            add_reasoning_step, add_context_item, increment_step
        )

        start_time = time.time()
        session_id = session_id or str(uuid.uuid4())
        request_id = str(uuid.uuid4())

        self._log.info(
            "Agent stream started",
            extra={
                "session_id": session_id, "request_id": request_id,
                "trigger_type": trigger_type, "query": user_query[:100]
            }
        )

        yield {
            "event": "init",
            "data": {
                "session_id": session_id,
                "request_id": request_id,
                "trigger_type": trigger_type,
                "started_at": datetime.utcnow().isoformat(),
                "user_query": user_query,
                "intersection_id": intersection_id,
            }
        }

        # 持久化 user 消息到 agent_sessions.session_metadata['messages']
        # 必须在限流检查前调，否则 rate_limited 时 history 里没这条
        await self._persist_messages(
            session_id=session_id,
            user_query=user_query,
            reasoning_steps=[],
            final_answer=None,
            trigger_type=trigger_type,
            extra={"intersection_id": intersection_id, "request_id": request_id},
        )

        try:
            # 1. 限流
            allowed, reason = await self.protection_service.check_limits(session_id)
            if not allowed:
                yield {
                    "event": "error",
                    "data": {"type": "rate_limited", "message": f"请求受限: {reason}"}
                }
                return

            # 2. 初始化状态
            state = self._create_initial_state(
                session_id, user_query, intersection_id, max_steps
            )

            # 3. 加载上下文
            memory = await self._get_memory()
            context_data = await self._load_context(
                memory, session_id, user_query, intersection_id
            )

            # 4. 构建 prompt
            system_prompt = self._build_system_prompt(
                context_data.get("history", ""),
                context_data.get("patterns", [])
            )

            # 5. 保存用户消息
            await self._save_message(
                memory, session_id, "user", user_query,
                {"intersection_id": intersection_id, "trigger_type": trigger_type}
            )

            # 6. ReAct 流式循环
            steps_total = 0
            tools_called = []

            for step_num in range(1, state.get("max_steps", max_steps) + 1):
                # Thought - LLM 推理
                thinking_payload = {
                    "step": step_num,
                    "thought": "分析当前上下文，决定下一步...",
                    "history": self._format_history(state.get("context", [])),
                }

                # 调 LLM 决策
                action_plan = await self._reasoning_step(
                    system_prompt, user_query, state, step_num
                )

                thinking_payload["thought"] = action_plan.get(
                    "thought", "无思考"
                )
                yield {
                    "event": "thinking",
                    "data": thinking_payload
                }

                # 检查最终答案
                if action_plan.get("is_final") or action_plan.get("action_type") == "final_answer":
                    final_answer = action_plan.get("thought") or action_plan.get("answer", "")

                    # fallback：检测 LLM 回答被截断
                    # 典型模式：以冒号/逗号/省略号结尾，或短句有冒号但无句末标点
                    def _is_truncated(ans: str) -> bool:
                        s = ans.strip()
                        if not s:
                            return True
                        # 以常见未完成标记结尾
                        if any(s.endswith(c) for c in [":", "：", "，", "…", "...", "……"]):
                            return True
                        # 短句有冒号但没有完整句子结尾（无换行、无句号、无分号、无问号）
                        if len(s) < 40 and ("：" in s or ":" in s):
                            if not any(c in s for c in ["\n", "。", "；", "!", "?", "！", "？"]):
                                return True
                        return False

                    if _is_truncated(final_answer):
                        reasonings = state.get("reasoning_steps", [])
                        tool_summary = []
                        for s in reasonings:
                            tool = s.get("action") or ""
                            obs = s.get("observation") or ""
                            status = s.get("status", "")
                            obs_preview = ""
                            if obs:
                                try:
                                    obs_json = json.loads(obs) if isinstance(obs, str) else obs
                                    obs_preview = json.dumps(obs_json, ensure_ascii=False)[:120]
                                except Exception:
                                    obs_preview = str(obs)[:120]
                            tool_summary.append(
                                f"- **{tool}** ({status}): {obs_preview}"
                            )
                        final_answer = (
                            f"已完成 {step_num} 步分析。\n\n**调用工具汇总：**\n"
                            + "\n".join(tool_summary)
                        )

                    steps_total = step_num

                    # 流式产出最终 token
                    for i in range(0, len(final_answer), 12):
                        chunk = final_answer[i:i + 12]
                        yield {
                            "event": "token",
                            "data": {"text": chunk, "step": step_num}
                        }
                        await asyncio.sleep(0.02)  # 可视化效果

                    duration_ms = int((time.time() - start_time) * 1000)
                    # 持久化 assistant message（含所有 reasoning steps）
                    await self._persist_messages(
                        session_id=session_id,
                        user_query=user_query,
                        reasoning_steps=state.get("reasoning_steps", []),
                        final_answer=final_answer,
                        trigger_type=trigger_type,
                        extra={
                            "tools_used": tools_called,
                            "duration_ms": duration_ms,
                            "confidence": action_plan.get("confidence", 0.8),
                        },
                    )
                    yield {
                        "event": "done",
                        "data": {
                            "session_id": session_id,
                            "status": "done",
                            "answer": final_answer,
                            "confidence": action_plan.get("confidence", 0.8),
                            "steps_total": steps_total,
                            "tools_called": tools_called,
                            "duration_ms": duration_ms,
                            "reasoning_steps": state.get("reasoning_steps", []),
                        }
                    }
                    return

                # Action - 工具调用
                tool_name = action_plan.get("tool_name", "")
                tool_args = action_plan.get("tool_args", {})

                if not tool_name:
                    failed_step = {
                        "step": step_num,
                        "thought": action_plan.get("thought", "无法确定行动"),
                        "status": StepStatus.FAILED
                    }
                    state["reasoning_steps"] = add_reasoning_step(
                        state.get("reasoning_steps", []), failed_step
                    )
                    yield {
                        "event": "error",
                        "data": {"type": "no_tool", "step": step_num, "thought": failed_step["thought"]}
                    }
                    continue

                yield {
                    "event": "action",
                    "data": {
                        "step": step_num,
                        "tool_name": tool_name,
                        "tool_args": tool_args,
                        "thought": action_plan.get("thought", ""),
                    }
                }

                # 1) 判断是否需要审批：写操作才需要，查询直接执行
                QUERY_TOOLS = frozenset([
                    # 查询类
                    "get_traffic_status", "get_incident_list", "get_congestion_ranking",
                    "get_emergency_vehicles", "get_traffic_forecast", "get_signal_timing_history",
                    "compare_intersections", "query_command_history", "query_command_status",
                    "query_device_status", "list_devices_by_intersection", "list_emergency_plans",
                    "navigate_to", "get_system_overview", "list_devices", "list_intersections",
                    "list_roads", "list_vehicles", "get_recent_auto_diagnostics",
                    "get_device_health_trend", "get_operation_logs", "list_reports",
                    # 分析/建议类
                    "suggest_signal_timing", "analyze_incident_impact",
                    "predict_cascade_effect", "suggest_plan",
                ])

                needs_approval = tool_name not in QUERY_TOOLS

                if not needs_approval:
                    # 查询/分析类工具：直接执行，不需要审批
                    tool_result = await self._execute_tool_with_protection(
                        tool_name, tool_args, intersection_id, state
                    )
                    obs_text = self._truncate_observation(
                        str(tool_result.get("result", ""))
                    )
                    obs_success = tool_result.get("success", False)
                    obs_error = tool_result.get("error")
                    obs_data = {
                        "step": step_num,
                        "tool_name": tool_name,
                        "tool_args": tool_args,
                        "result": tool_result.get("result", ""),
                        "observation": obs_text,
                        "success": obs_success,
                        "duration_ms": tool_result.get("duration_ms", 0),
                        "error": obs_error,
                    }
                    if obs_success:
                        tools_called.append(tool_name)
                        steps_total = step_num
                    state["reasoning_steps"] = add_reasoning_step(
                        state.get("reasoning_steps", []),
                        {
                            "step": step_num,
                            "thought": action_plan.get("thought", ""),
                            "action": tool_name,
                            "args": tool_args,
                            "observation": obs_text,
                            "status": StepStatus.COMPLETED if obs_success else StepStatus.FAILED
                        }
                    )
                    state["context"] = add_context_item(
                        state.get("context", []), tool_name,
                        f"{'[成功] ' if obs_success else '[失败] '}{obs_text[:200]}"
                    )
                    state["current_step"] = increment_step(state.get("current_step", 0))
                    yield {"event": "observation", "data": obs_data}
                    continue

                # 2) 写操作：发 waiting_approval，暂停协程等前端审批
                approval_token = str(uuid.uuid4())
                approval_future: asyncio.Future = asyncio.get_running_loop().create_future()
                if not hasattr(self, "_approval_futures"):
                    self._approval_futures: Dict[str, asyncio.Future] = {}
                self._approval_futures[approval_token] = approval_future

                self._log.info(
                    f"[APPROVAL] yielding waiting_approval: tool={tool_name} "
                    f"token={approval_token} step={step_num}"
                )
                yield {
                    "event": "waiting_approval",
                    "data": {
                        "step": step_num,
                        "tool_name": tool_name,
                        "tool_args": tool_args,
                        "approval_token": approval_token,
                    }
                }

                # 3) 等待前端响应（协程在此暂停，不占用线程）
                # 60 秒超时：超时视为拒绝，防止永久卡死
                self._log.info(
                    f"[APPROVAL] awaiting response: tool={tool_name} token={approval_token}"
                )
                _approval_timeout = False
                try:
                    approved = await asyncio.wait_for(approval_future, timeout=60.0)
                    self._log.info(
                        f"[APPROVAL] received: tool={tool_name} token={approval_token} approved={approved}"
                    )
                except asyncio.TimeoutError:
                    self._log.warning(
                        f"Approval timeout: tool={tool_name} token={approval_token}"
                    )
                    approved = False
                    _approval_timeout = True
                finally:
                    self._approval_futures.pop(approval_token, None)

                # 4a) 拒绝或超时 → 跳过
                if not approved:
                    obs_text = "用户拒绝了该操作。" if not _approval_timeout else "审批超时（60秒内未响应），操作已自动跳过。"
                    cancelled_step = {
                        "step": step_num,
                        "thought": action_plan.get("thought", ""),
                        "action": tool_name,
                        "args": tool_args,
                        "observation": obs_text,
                        "status": StepStatus.SKIPPED
                    }
                    state["reasoning_steps"] = add_reasoning_step(
                        state.get("reasoning_steps", []), cancelled_step
                    )
                    state["context"] = add_context_item(
                        state.get("context", []),
                        tool_name,
                        f"[{'用户拒绝' if not _approval_timeout else '审批超时'}] 操作未执行"
                    )
                    state["current_step"] = increment_step(state.get("current_step", 0))
                    tools_called.append(f"{tool_name}[denied]")
                    yield {
                        "event": "observation",
                        "data": {
                            "step": step_num,
                            "tool_name": tool_name,
                            "tool_args": tool_args,
                            "result": obs_text,
                            "observation": obs_text,
                            "success": False,
                            "denied": True,
                        }
                    }
                    continue

                # 4b) 审批通过 → 执行工具
                tool_result = await self._execute_tool_with_protection(
                    tool_name, tool_args, intersection_id, state
                )

                observation_text = self._truncate_observation(
                    str(tool_result.get("result", ""))
                )
                tools_called.append(tool_name)
                steps_total = step_num

                yield {
                    "event": "observation",
                    "data": {
                        "step": step_num,
                        "tool_name": tool_name,
                        "tool_args": tool_args,
                        "result": tool_result.get("result", ""),
                        "observation": observation_text,
                        "success": tool_result.get("success", False),
                        "duration_ms": tool_result.get("duration_ms", 0),
                        "error": tool_result.get("error"),
                    }
                }

                completed_step = {
                    "step": step_num,
                    "thought": action_plan.get("thought", ""),
                    "action": tool_name,
                    "args": tool_args,
                    "observation": observation_text,
                    "status": StepStatus.COMPLETED if tool_result.get("success") else StepStatus.FAILED
                }
                state["reasoning_steps"] = add_reasoning_step(
                    state.get("reasoning_steps", []), completed_step
                )
                state["context"] = add_context_item(
                    state.get("context", []),
                    tool_name,
                    str(tool_result.get("result", ""))
                )
                state["current_step"] = increment_step(state.get("current_step", 0))

                # 熔断
                if state.get("circuit_breaker_open"):
                    yield {
                        "event": "error",
                        "data": {"type": "circuit_breaker", "tool_name": tool_name}
                    }
                    break

            # 达到最大步数
            final_answer = self._generate_summary(state)
            for i in range(0, len(final_answer), 12):
                chunk = final_answer[i:i + 12]
                yield {
                    "event": "token",
                    "data": {"text": chunk}
                }
                await asyncio.sleep(0.02)

            duration_ms = int((time.time() - start_time) * 1000)
            yield {
                "event": "done",
                "data": {
                    "session_id": session_id,
                    "status": "done",
                    "answer": final_answer,
                    "confidence": 0.6,
                    "steps_total": steps_total,
                    "tools_called": tools_called,
                    "duration_ms": duration_ms,
                    "reasoning_steps": state.get("reasoning_steps", []),
                }
            }

        except Exception as e:
            self._log.error(f"Stream execution error: {e}", exc_info=True)
            yield {
                "event": "error",
                "data": {
                    "type": "exception",
                    "error_type": type(e).__name__,
                    "message": str(e),
                }
            }

    # ========== 会话历史持久化（写入 agent_sessions.session_metadata.messages）==========
    #
    # 设计：把整个 session 的 user_query + 每步 ReAct step + 最终 answer 序列化为
    # agent_sessions.session_metadata['messages']。这样：
    # - 重启 Redis 清空也能从 DB 恢复历史
    # - 前端「点历史→看完整 step 详情」可以直接走 GET /v3/sessions/{id}/detail
    # - 不引入新表，agent_sessions.session_metadata 本来就是 JSONB
    async def _persist_messages(
        self,
        session_id: str,
        user_query: str,
        reasoning_steps: list,
        final_answer: Optional[str] = None,
        trigger_type: str = "user",
        extra: Optional[dict] = None,
    ) -> bool:
        """把 session 的 messages 列表追加到 agent_sessions.session_metadata['messages']。

        使用方式：
        - 在 stream_execute 开始时（user 消息刚到）调一次：reasoning_steps=[], final_answer=None
        - 在 done 事件 yield 之前调一次：传 reasoning_steps + final_answer
        """
        try:
            from app.db.session import async_session_factory
            from app.models.agent_session import AgentSession
            from sqlalchemy import select
            from datetime import timezone
            import pytz

            now_ts = datetime.now(pytz.timezone("Asia/Shanghai")).replace(tzinfo=None)

            # 把 reasoning_steps 里的 Enum 值全部转成字符串，防止 json.dumps 失败
            def _serialize(v):
                if hasattr(v, "value") and isinstance(v, __import__("enum").Enum):
                    return v.value
                if isinstance(v, dict):
                    return {kk: _serialize(vv) for kk, vv in v.items()}
                if isinstance(v, list):
                    return [_serialize(item) for item in v]
                return v

            # 构造本条消息（user 或 assistant）
            if final_answer is None:
                msg = {
                    "role": "user",
                    "content": user_query,
                    "timestamp": now_ts.isoformat(),
                    "trigger_type": trigger_type,
                }
                if extra:
                    msg.update({k: _serialize(v) for k, v in extra.items()})
            else:
                msg = {
                    "role": "assistant",
                    "content": final_answer,
                    "timestamp": now_ts.isoformat(),
                    "steps": _serialize(reasoning_steps) if reasoning_steps else [],
                    "tools_used": _serialize(extra.get("tools_used", [])) if extra else [],
                    "duration_ms": extra.get("duration_ms") if extra else None,
                }

            async with async_session_factory() as db:
                stmt = select(AgentSession).where(AgentSession.id == session_id)
                sess = (await db.execute(stmt)).scalar_one_or_none()
                if not sess:
                    logger.warning(f"_persist_messages: session {session_id} not found")
                    return False
                meta = dict(sess.session_metadata or {})
                msgs = list(meta.get("messages", []))
                msgs.append(msg)
                meta["messages"] = msgs
                meta["updated_at"] = now_ts.isoformat()
                sess.session_metadata = meta
                await db.commit()
                return True
        except Exception as e:
            import traceback
            logger.warning(f"_persist_messages sess={session_id} failed: {e}\n{traceback.format_exc()}")
            return False


# 别名
AgentExecutor = AgentExecutorV4

# 全局实例
_agent_executor_v4: Optional[AgentExecutorV4] = None


def get_agent_executor_v4() -> AgentExecutorV4:
    """获取Agent执行器v4实例"""
    global _agent_executor_v4
    if _agent_executor_v4 is None:
        _agent_executor_v4 = AgentExecutorV4()
    return _agent_executor_v4



# 阶段 3 子任务 A 兼容: 老 API 名字
def get_agent_executor():
    """向后兼容: 调用 get_agent_executor_v4()"""
    return get_agent_executor_v4()
