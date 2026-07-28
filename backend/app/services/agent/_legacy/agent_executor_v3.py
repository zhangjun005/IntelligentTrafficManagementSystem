"""
Agent 执行器核心 v3
基于 ReAct (Reasoning + Acting) 推理框架
集成 Phase 1: 降级记忆、熔断器、限流器、Checkpoint、可观测性
集成 Phase 2: Typed State、Reducer函数、Schema化工具

这是生产级别的Agent执行器实现
"""

import asyncio
import json
import logging
import time
import uuid
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime

from app.core.config import settings
from app.schemas.agent import (
    ReasoningStep, AgentQueryResponse, ActionType, OptionItem
)

logger = logging.getLogger(__name__)


class AgentExecutorV3:
    """
    Agent 执行器 v3

    集成功能:
    Phase 1:
    - 多级降级记忆系统 (Redis → 内存 → null)
    - 熔断器和限流器保护
    - Checkpoint 断点恢复
    - 完整的可观测性 (追踪、指标)

    Phase 2:
    - Typed State 定义
    - Reducer 函数管理状态更新
    - Schema化工具定义
    - Pydantic 参数验证
    """

    def __init__(
        self,
        tool_registry: Optional['ToolRegistry'] = None,
        llm_client: Optional[Any] = None,
        max_steps: int = 10
    ):
        self.tool_registry = tool_registry
        self.llm_client = llm_client
        self.max_steps = max_steps

        # Phase 1 组件
        self._protection_service = None
        self._memory = None
        self._checkpoint_manager = None
        self._tracer = None
        self._metrics = None

        # Phase 2 组件
        self._state = None
        self._reducers = None

        # 初始化LLM客户端
        self._init_llm_client()

    # ========== 属性访问器 ==========

    @property
    def protection_service(self):
        """获取保护服务"""
        if self._protection_service is None:
            from app.services.agent.protection import get_protection_service
            self._protection_service = get_protection_service()
        return self._protection_service

    @property
    def tracer(self):
        """获取追踪器"""
        if self._tracer is None:
            from app.services.agent.observability import get_tracer
            self._tracer = get_tracer()
        return self._tracer

    @property
    def metrics(self):
        """获取指标收集器"""
        if self._metrics is None:
            from app.services.agent.observability import get_metrics
            self._metrics = get_metrics()
        return self._metrics

    async def _get_memory(self):
        """获取记忆实例"""
        if self._memory is None:
            from app.services.agent.memory import get_memory_wrapper
            self._memory = await get_memory_wrapper()
        return self._memory

    async def _get_checkpoint_manager(self):
        """获取检查点管理器"""
        if self._checkpoint_manager is None:
            from app.services.agent.memory import get_checkpoint_manager
            self._checkpoint_manager = await get_checkpoint_manager()
        return self._checkpoint_manager

    def _init_llm_client(self):
        """初始化 LLM 客户端"""
        if not self.llm_client and settings.LLM_ENABLED and settings.LLM_API_KEY:
            try:
                from openai import OpenAI
                self.llm_client = OpenAI(
                    api_key=settings.LLM_API_KEY,
                    base_url=settings.LLM_BASE_URL
                )
                logger.info("Agent V3 LLM client initialized")
            except Exception as e:
                logger.error(f"Failed to initialize LLM client: {e}")

    # ========== 核心执行方法 ==========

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

        这是主入口方法，协调整个推理过程
        """
        start_time = time.time()
        session_id = session_id or str(uuid.uuid4())
        tracer = self.tracer
        metrics = self.metrics

        # 开始追踪
        if tracer:
            trace_id = tracer.start_trace(session_id, {
                "query": user_query[:100],
                "intersection_id": intersection_id
            })

        # 记录指标
        if metrics:
            metrics.requests_in_progress.inc()

        try:
            # ========== Phase 1: 限流检查 ==========
            allowed, reason = await self.protection_service.check_limits(session_id)
            if not allowed:
                if tracer:
                    tracer.record_rate_limited(reason, session_id, session_id)
                if metrics:
                    metrics.rate_limited.inc(reason="limit_check")

                return self._create_error_response(
                    session_id, f"请求受限: {reason}", start_time
                )

            # ========== Phase 2: 初始化状态 ==========
            state = self._create_initial_state(
                session_id, user_query, intersection_id, max_steps
            )

            # ========== Phase 1: 加载记忆上下文 ==========
            memory = await self._get_memory()
            context_data = await self._load_context(memory, session_id, user_query, intersection_id)

            # ========== Phase 2: 构建提示词 ==========
            system_prompt = self._build_system_prompt(
                context_data.get("history", ""),
                context_data.get("patterns", [])
            )

            # ========== Phase 1: 保存用户消息 ==========
            await self._save_message(memory, session_id, "user", user_query, {"intersection_id": intersection_id})

            # ========== ReAct 推理循环 ==========
            final_result = await self._run_reasoning_loop(
                state, system_prompt, user_query,
                intersection_id, tracer, metrics, start_time
            )

            # ========== Phase 1: 保存结果和模式 ==========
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

            # ========== 构建响应 ==========
            duration_ms = int((time.time() - start_time) * 1000)
            reasoning_steps = state.get("reasoning_steps", [])
            context = state.get("context", [])

            # 记录指标
            if metrics:
                metrics.reasoning_steps.observe(len(reasoning_steps))
                metrics.request_duration.observe(duration_ms / 1000)
                metrics.requests_total.inc(status="success" if final_result.get("success") else "error")
                metrics.requests_in_progress.dec()

            # 结束追踪
            if tracer:
                tracer.end_trace(session_id, success=final_result.get("success", False))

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
            logger.error(f"Agent V3 execution error: {e}", exc_info=True)

            if tracer:
                tracer.record_error(e, 0, session_id, "agent_execution")
            if metrics:
                metrics.requests_total.inc(status="error")
                metrics.errors_total.inc(type=type(e).__name__, source="agent_execution")
            if tracer:
                tracer.end_trace(session_id, success=False)

            return self._create_error_response(session_id, str(e), start_time)

    # ========== 内部方法 ==========

    def _create_initial_state(
        self,
        session_id: str,
        user_query: str,
        intersection_id: Optional[str],
        max_steps: int
    ) -> Dict[str, Any]:
        """
        Phase 2: 创建初始状态

        使用Typed State定义
        """
        from app.services.agent.state import (
            create_initial_state,
            ReasoningStatus
        )

        state = create_initial_state(
            session_id=session_id,
            user_query=user_query,
            intersection_id=intersection_id,
            max_steps=max_steps,
            trace_id=""
        )

        # 设置初始推理状态
        state["reasoning_status"] = ReasoningStatus.PENDING
        state["started_at"] = datetime.now().isoformat()

        return state

    async def _load_context(
        self,
        memory,
        session_id: str,
        user_query: str,
        intersection_id: Optional[str]
    ) -> Dict[str, Any]:
        """加载上下文"""
        context_data = {"history": "", "patterns": []}

        try:
            # 加载历史对话
            context_data["history"] = await memory.get_conversation_context(session_id, limit=10)
        except Exception as e:
            logger.warning(f"Failed to load history: {e}")

        try:
            # 加载相似模式
            context_data["patterns"] = await memory.find_similar_patterns(
                pattern_type="traffic_analysis",
                current_context={"query": user_query, "intersection_id": intersection_id},
                top_k=2
            )
        except Exception as e:
            logger.warning(f"Failed to load patterns: {e}")

        return context_data

    async def _save_message(
        self,
        memory,
        session_id: str,
        role: str,
        content: str,
        metadata: Dict
    ):
        """保存消息"""
        try:
            await memory.add_conversation(
                session_id=session_id,
                role=role,
                content=content,
                metadata=metadata
            )
        except Exception as e:
            logger.warning(f"Failed to save message: {e}")

    async def _save_successful_pattern(
        self,
        memory,
        session_id: str,
        query: str,
        intersection_id: Optional[str],
        result: Dict
    ):
        """保存成功模式"""
        try:
            await memory.save_successful_pattern(
                pattern_type="traffic_analysis",
                problem_context={"query": query, "intersection_id": intersection_id},
                solution={
                    "summary": result.get("answer", ""),
                    "tools": result.get("tools_used", [])
                },
                success_metrics={
                    "confidence": result.get("confidence", 0.8),
                    "steps": len(result.get("reasoning_steps", []))
                }
            )
        except Exception as e:
            logger.warning(f"Failed to save pattern: {e}")

    async def _run_reasoning_loop(
        self,
        state: Dict[str, Any],
        system_prompt: str,
        user_query: str,
        intersection_id: Optional[str],
        tracer,
        metrics,
        start_time: float
    ) -> Dict[str, Any]:
        """
        ReAct 推理循环

        Phase 2: 使用Reducer函数管理状态更新
        """
        from app.services.agent.state import (
            ReasoningStatus,
            StepStatus,
            add_reasoning_step,
            complete_reasoning_step,
            add_context_item,
            increment_step,
            is_terminal_state
        )

        state["reasoning_status"] = ReasoningStatus.RUNNING
        max_steps = state.get("max_steps", 10)

        for step_num in range(1, max_steps + 1):
            try:
                # ========== 保存Checkpoint ==========
                checkpoint_mgr = await self._get_checkpoint_manager()
                if checkpoint_mgr:
                    await checkpoint_mgr.save_checkpoint(
                        session_id=state["session_id"],
                        step=step_num,
                        state=state.copy()
                    )

                # ========== 记录步骤开始 ==========
                if tracer:
                    tracer.start_step(step_num, state["session_id"])

                # ========== Thought ==========
                action_plan = await self._reasoning_step(
                    system_prompt=system_prompt,
                    user_query=user_query,
                    state=state,
                    step_num=step_num
                )

                # ========== 检查是否为最终答案 ==========
                if action_plan.get("is_final") or action_plan.get("action_type") == "final_answer":
                    state["reasoning_status"] = ReasoningStatus.COMPLETED
                    state["ended_at"] = datetime.now().isoformat()

                    return {
                        "success": True,
                        "answer": action_plan.get("thought") or action_plan.get("answer", ""),
                        "confidence": action_plan.get("confidence", 0.8),
                        "reasoning_steps": state.get("reasoning_steps", [])
                    }

                # ========== Action ==========
                tool_name = action_plan.get("tool_name", "")
                tool_args = action_plan.get("tool_args", {})

                if not tool_name:
                    # 无效行动，记录失败步骤
                    failed_step = {
                        "step": step_num,
                        "thought": action_plan.get("thought", "无法确定行动"),
                        "action": None,
                        "args": None,
                        "observation": "无法确定下一步行动",
                        "status": StepStatus.FAILED
                    }
                    state["reasoning_steps"] = add_reasoning_step(
                        state.get("reasoning_steps", []),
                        failed_step
                    )
                    continue

                # ========== 执行工具 ==========
                if tracer:
                    tracer.record_tool_call(tool_name, tool_args, step_num, state["session_id"])

                tool_result = await self._execute_tool_with_protection(
                    tool_name, tool_args, intersection_id, state, tracer, metrics
                )

                # ========== 更新状态 (使用Reducer) ==========
                completed_step = {
                    "step": step_num,
                    "thought": action_plan.get("thought", ""),
                    "action": tool_name,
                    "args": tool_args,
                    "observation": self._truncate_observation(str(tool_result.get("result", ""))),
                    "status": StepStatus.COMPLETED if tool_result.get("success") else StepStatus.FAILED
                }

                state["reasoning_steps"] = add_reasoning_step(
                    state.get("reasoning_steps", []),
                    completed_step
                )

                state["context"] = add_context_item(
                    state.get("context", []),
                    tool_name,
                    str(tool_result.get("result", ""))
                )

                state["current_step"] = increment_step(state.get("current_step", 0))

                # ========== 记录步骤结束 ==========
                if tracer:
                    tracer.end_step(
                        step_num, state["session_id"], "",
                        tool_result.get("duration_ms", 0)
                    )

                # ========== 检查熔断器 ==========
                if state.get("circuit_breaker_open"):
                    state["reasoning_status"] = ReasoningStatus.CIRCUIT_BROKEN
                    break

            except Exception as e:
                logger.error(f"Error in step {step_num}: {e}")
                if tracer:
                    tracer.record_error(e, step_num, state["session_id"], "reasoning_step")

                state["error_count"] = state.get("error_count", 0) + 1
                state["last_error"] = str(e)

        # 达到最大步数
        state["reasoning_status"] = ReasoningStatus.COMPLETED
        state["ended_at"] = datetime.now().isoformat()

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
        from app.services.agent.state import (
            add_reasoning_step,
            StepStatus
        )

        tracer = self.tracer
        llm_start = time.time()

        # 构建提示词
        history = self._format_history(state.get("context", []))
        steps = state.get("reasoning_steps", [])

        prompt = self._build_reasoning_prompt(
            system_prompt, user_query, history, steps, step_num
        )

        # ========== LLM调用 ==========
        if tracer:
            tracer.start_llm_call(state["session_id"], settings.LLM_MODEL)

        response = await self._call_llm(prompt)

        llm_duration = int((time.time() - llm_start) * 1000)
        if tracer:
            tracer.end_llm_call(
                state["session_id"], "",
                success=True, duration_ms=llm_duration
            )
        if self.metrics:
            self.metrics.llm_calls_total.inc(status="success")
            self.metrics.llm_duration.observe(llm_duration / 1000)

        # ========== 解析响应 ==========
        try:
            return self._parse_llm_response(response)
        except Exception as e:
            logger.warning(f"Failed to parse LLM response: {e}")
            return {
                "is_final": True,
                "thought": response.strip(),
                "confidence": 0.7
            }

    async def _execute_tool_with_protection(
        self,
        tool_name: str,
        args: Dict[str, Any],
        intersection_id: Optional[str],
        state: Dict[str, Any],
        tracer,
        metrics
    ) -> Dict[str, Any]:
        """带保护的工具执行"""
        tool_start = time.time()

        # 添加intersection_id默认值
        if intersection_id and 'intersection_id' not in args:
            args['intersection_id'] = intersection_id

        # 检查工具熔断器
        tool_cb = self.protection_service.get_tool_circuit_breaker(tool_name)

        try:
            # 使用熔断器保护执行
            result = await tool_cb.call(
                self._execute_tool,
                tool_name, args
            )

            duration_ms = int((time.time() - tool_start) * 1000)

            if tracer:
                tracer.record_tool_result(
                    tool_name, True, duration_ms, state.get("current_step", 0),
                    state["session_id"], ""
                )
            if metrics:
                metrics.tool_calls_total.inc(tool=tool_name, status="success")
                metrics.tool_duration.observe(duration_ms / 1000, tool=tool_name, status="success")

            return {"success": True, "result": result, "duration_ms": duration_ms}

        except Exception as e:
            duration_ms = int((time.time() - tool_start) * 1000)

            if tracer:
                tracer.record_tool_result(
                    tool_name, False, duration_ms, state.get("current_step", 0),
                    state["session_id"], str(e)
                )
            if metrics:
                metrics.tool_calls_total.inc(tool=tool_name, status="error")
                self.metrics.circuit_breaker_trips.inc(circuit=f"tool_{tool_name}")

            # 检查是否是熔断器打开
            from app.services.agent.protection import CircuitBreakerOpenError
            if isinstance(e, CircuitBreakerOpenError):
                state["circuit_breaker_open"] = True
                logger.warning(f"Circuit breaker opened for tool: {tool_name}")

            return {
                "success": False,
                "result": f"工具执行失败: {str(e)}",
                "duration_ms": duration_ms,
                "error": str(e)
            }

    async def _execute_tool(self, tool_name: str, args: Dict[str, Any]) -> str:
        """执行工具"""
        # 使用工具注册表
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
            logger.error(f"Tool execution failed: {tool_name}, error: {e}")
            raise

    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM（带熔断器保护）"""
        if not self.llm_client:
            self._init_llm_client()

        if not self.llm_client:
            return json.dumps({
                "is_final": True,
                "thought": "LLM 服务未启用",
                "confidence": 0.0
            })

        # 使用熔断器保护LLM调用
        cb = self.protection_service.llm_circuit_breaker
        try:
            return await cb.call(self._do_llm_call, prompt)
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            if self.tracer:
                self.tracer.record_error(e, 0, "", "llm_call")
            if self.metrics:
                self.metrics.llm_calls_total.inc(status="error")
                self.metrics.circuit_breaker_trips.inc(circuit="llm")

            return json.dumps({
                "is_final": True,
                "thought": f"LLM 调用失败: {str(e)}",
                "confidence": 0.0
            })

    async def _do_llm_call(self, prompt: str) -> str:
        """执行实际LLM调用"""
        try:
            response = self.llm_client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": "你是一个专业的智能交通管理助手，请严格按照要求的 JSON 格式输出。"},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=2048,
                temperature=0.3
            )

            if self.metrics and response.usage:
                self.metrics.llm_tokens.inc(response.usage.prompt_tokens, type="prompt")
                self.metrics.llm_tokens.inc(response.usage.completion_tokens, type="completion")

            return response.choices[0].message.content
        except Exception as e:
            raise

    # ========== 辅助方法 ==========

    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """解析LLM响应"""
        # 提取JSON
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0]
        elif "```" in response:
            response = response.split("```")[1].split("```")[0]

        return json.loads(response.strip())

    def _build_reasoning_prompt(
        self,
        system_prompt: str,
        user_query: str,
        history: str,
        steps: List[Dict],
        step_num: int
    ) -> str:
        """构建推理步骤提示词"""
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

## 可用工具
{self._get_available_tools_description()}

请只输出 JSON，不要有其他内容："""

    def _build_system_prompt(self, history_context: str = "", similar_patterns: List[Dict] = None) -> str:
        """构建系统提示词"""
        base_prompt = """你是一个专业的智能交通管理 Agent，负责分析交通数据并回答用户问题。

你的工作流程：
1. **Thought (思考)**: 分析用户问题，决定是否需要获取更多信息
2. **Action (行动)**: 如果需要信息，调用合适的工具
3. **Observation (观察)**: 分析工具返回的具体数据
4. **Final (最终答案)**: 整合所有数据，给出包含具体数值的完整回答

## 回答格式要求（非常重要）
当需要给出最终答案时，必须包含：
- **具体路口名称**和对应数据（如：人民路路口拥堵指数 0.85）
- **排序信息**（如：第1名、第2名...）
- **关键发现**（如：最拥堵的路口是...）
- **数据支撑**（不要只说"已获取数据"，要展示具体数值）

重要原则：
- 每次只做一个决定：要么调用工具，要么给出最终答案
- 如果已经收集到足够信息，立即给出包含具体数值的答案
- 工具调用参数要精确，避免无关数据
- 回答要简洁，专业、使用中文，包含具体数据"""

        if history_context:
            base_prompt += f"\n\n## 历史对话上下文\n{history_context}"

        if similar_patterns:
            base_prompt += "\n\n## 历史成功案例参考"
            for i, pattern in enumerate(similar_patterns[:2], 1):
                base_prompt += f"\n案例 {i} (相似度: {pattern.get('similarity', 0):.0%}):"
                base_prompt += f"\n- 问题类型: {pattern.get('problem_context', {}).get('query_type', '未知')}"
                base_prompt += f"\n- 解决方案: {pattern.get('solution', {}).get('summary', '无描述')}"

        return base_prompt

    def _get_available_tools_description(self) -> str:
        """获取可用工具描述"""
        tools = [
            "get_traffic_status - 获取路口实时交通状态（参数: intersection_id 可选）",
            "get_incident_list - 获取当前活跃事故列表（参数: severity 可选）",
            "get_congestion_ranking - 获取路口拥堵排名（参数: limit，默认10）",
            "get_emergency_vehicles - 获取当前紧急车辆信息",
            "get_traffic_forecast - 获取交通流量预测（参数: intersection_id, hours_ahead）",
            "compare_intersections - 对比多个路口（参数: intersection_ids 数组）",
            "suggest_signal_timing - 获取信号配时建议（参数: intersection_id）",
            "generate_report - 生成报告（参数: report_type: daily/weekly/monthly）"
        ]
        return "\n".join(tools)

    def _format_history(self, context: List[Dict[str, Any]]) -> str:
        if not context:
            return ""
        lines = []
        for c in context:
            tool = c.get('tool', 'unknown')
            obs = c.get('observation', '')
            if len(obs) > 300:
                obs = obs[:300] + "..."
            lines.append(f"- [{tool}]: {obs}")
        return "\n".join(lines)

    def _format_steps(self, steps: List[Dict]) -> str:
        if not steps:
            return "（这是第一步推理）"
        lines = []
        for s in steps:
            action = s.get('action') or "（无）"
            lines.append(f"步骤 {s.get('step')}: {s.get('thought', '')[:50]}... → 调用 {action}")
        return "\n".join(lines)

    def _truncate_observation(self, observation: str, max_length: int = 500) -> str:
        if len(observation) <= max_length:
            return observation
        return observation[:max_length] + f"\n...（共 {len(observation)} 字符）"

    def _generate_summary(self, state: Dict[str, Any]) -> str:
        """生成总结"""
        context = state.get("context", [])
        if not context:
            return "抱歉，分析超时且未能获取足够信息。请稍后重试。"

        tools_called = [c.get('tool', '') for c in context]
        summary = f"基于 {len(context)} 步分析，我收集到了以下信息：\n"
        summary += f"调用的工具: {', '.join(set(tools_called))}\n"

        if context:
            last_obs = context[-1].get('observation', '')
            if len(last_obs) > 100:
                summary += f"\n关键发现：\n{last_obs[:200]}..."

        return summary

    def _create_error_response(
        self,
        session_id: str,
        error: str,
        start_time: float
    ) -> AgentQueryResponse:
        """创建错误响应"""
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
            "get_traffic_status": "实时交通数据",
            "get_incident_list": "事故数据",
            "get_congestion_ranking": "拥堵排名",
            "get_emergency_vehicles": "紧急车辆",
            "get_traffic_forecast": "交通预测",
            "compare_intersections": "路口对比",
            "suggest_signal_timing": "信号配时建议",
            "generate_report": "报告数据"
        }
        for step in steps:
            if step.get("action"):
                source = source_map.get(step["action"], step["action"])
                sources.add(source)
        return list(sources)

    def _generate_options(
        self,
        user_query: str,
        context: List[Dict],
        steps: List[Dict]
    ) -> List[OptionItem]:
        options = []
        used_tools = set(s.get("action") for s in steps if s.get("action"))

        if "get_traffic_status" in used_tools:
            options.append(OptionItem(
                id="view_traffic_detail", label="查看详细交通数据",
                description="查看各路口的实时流量、速度、拥堵指数",
                action="query", value="查看各路口的实时流量详情",
                icon="DataLine", priority=90
            ))

        if "get_congestion_ranking" in used_tools:
            options.append(OptionItem(
                id="view_ranking", label="查看拥堵排名",
                description="查看路口拥堵排名TOP10",
                action="query", value="查看拥堵排名TOP10",
                icon="TrendCharts", priority=80
            ))

        options.append(OptionItem(
            id="predict_traffic", label="预测未来交通",
            description="预测未来1-2小时的交通流量",
            action="analyze", value="预测未来2小时的交通流量",
            icon="Timer", priority=60
        ))

        options.sort(key=lambda x: x.priority, reverse=True)
        return options[:6]

    def _extract_data_summary(self, context: List[Dict]) -> Dict[str, Any]:
        summary = {"metrics": [], "key_findings": [], "has_chart_data": False}
        for c in context:
            try:
                obs = c.get('observation', '')
                if obs and obs.startswith('{'):
                    try:
                        data = json.loads(obs)
                        if data and isinstance(data, dict):
                            if 'congestion_index' in data:
                                summary["metrics"].append({
                                    "type": "congestion",
                                    "value": data['congestion_index'],
                                    "label": data.get('intersection_name', '未知路口')
                                })
                                summary["has_chart_data"] = True
                    except json.JSONDecodeError:
                        pass
            except Exception:
                continue
        return summary


# 兼容别名
AgentExecutor = AgentExecutorV3


# 全局实例
_agent_executor_v3: Optional[AgentExecutorV3] = None


def get_agent_executor_v3() -> AgentExecutorV3:
    """获取Agent执行器v3实例"""
    global _agent_executor_v3
    if _agent_executor_v3 is None:
        _agent_executor_v3 = AgentExecutorV3()
    return _agent_executor_v3
