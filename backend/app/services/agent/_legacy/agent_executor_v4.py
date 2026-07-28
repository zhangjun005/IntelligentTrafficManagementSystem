"""
Agent 执行器核心 v4 (最终版)
基于 ReAct (Reasoning + Acting) 推理框架
集成 Phase 1: 降级记忆、熔断器、限流器、Checkpoint
集成 Phase 2: Typed State、Reducer函数、Schema化工具
集成 Phase 3: 结构化日志、健康检查、监控、告警

这是生产级别的完整Agent实现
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

        # 初始化LLM客户端
        self._init_llm_client()

        # 日志记录器
        self._log = logger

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

    async def _execute_tool(self, tool_name: str, args: Dict[str, Any]) -> str:
        """执行工具"""
        if not self.tool_registry:
            from app.services.agent.tool_registry import ToolRegistry
            self.tool_registry = ToolRegistry()

        try:
            if hasattr(self.tool_registry, tool_name):
                func = getattr(self.tool_registry, tool_name)
                result = await func(**args)
                if isinstance(result, dict):
                    return json.dumps(result, ensure_ascii=False, indent=2)
                return str(result)
            return f"工具 {tool_name} 不存在"
        except Exception as e:
            raise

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
                max_tokens=2048,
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
        base_prompt = """你是一个专业的智能交通管理Agent，负责分析交通数据并回答用户问题。

工作流程：
1. **Thought**: 分析问题，决定是否需要获取更多信息
2. **Action**: 调用合适的工具
3. **Observation**: 分析工具返回的数据
4. **Final**: 给出包含具体数值的完整回答

回答格式要求：
- 包含具体路口名称和数据
- 排序信息（如：第1名、第2名...）
- 关键发现
- 数据支撑"""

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
