"""
Agent 执行器核心 v2
基于 ReAct (Reasoning + Acting) 推理框架
集成 Phase 1: 降级记忆、熔断器、限流器、Checkpoint、可观测性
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


class AgentExecutorV2:
    """
    增强版 Agent 执行器

    集成功能:
    1. 多级降级记忆系统 (Redis → 内存 → null)
    2. 熔断器和限流器保护
    3. Checkpoint 断点恢复
    4. 完整的可观测性 (追踪、指标)
    """

    def __init__(
        self,
        tool_registry: Optional['ToolRegistry'] = None,
        llm_client: Optional[Any] = None,
        enable_protection: bool = True,
        enable_checkpoint: bool = True,
        enable_tracing: bool = True
    ):
        self.tool_registry = tool_registry
        self.llm_client = llm_client
        self.max_steps = 10

        # Phase 1 特性开关
        self.enable_protection = enable_protection
        self.enable_checkpoint = enable_checkpoint
        self.enable_tracing = enable_tracing

        # 初始化组件
        self._protection_service = None
        self._memory = None
        self._checkpoint_manager = None
        self._tracer = None
        self._metrics = None

        self._init_llm_client()

    @property
    def protection_service(self):
        """获取保护服务"""
        if self._protection_service is None and self.enable_protection:
            from app.services.agent.protection import get_protection_service
            self._protection_service = get_protection_service()
        return self._protection_service

    @property
    def memory(self):
        """获取记忆系统"""
        if self._memory is None:
            from app.services.agent.memory import get_memory_wrapper
            import asyncio
            self._memory = asyncio.create_task(get_memory_wrapper())
        return self._memory

    @property
    def tracer(self):
        """获取追踪器"""
        if self._tracer is None and self.enable_tracing:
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

    async def _get_memory_instance(self):
        """获取记忆实例"""
        if self._memory is None:
            from app.services.agent.memory import get_memory_wrapper
            self._memory = await get_memory_wrapper()
        elif asyncio.iscoroutine(self._memory):
            self._memory = await self._memory
        return self._memory

    async def _get_checkpoint_manager(self):
        """获取检查点管理器"""
        if self._checkpoint_manager is None and self.enable_checkpoint:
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
                logger.info("Agent LLM client initialized")
            except Exception as e:
                logger.error(f"Failed to initialize LLM client: {e}")

    async def execute(
        self,
        user_query: str,
        session_id: Optional[str] = None,
        intersection_id: Optional[str] = None,
        show_reasoning: bool = True,
        max_steps: int = 10
    ) -> AgentQueryResponse:
        """
        执行 ReAct 推理循环（增强版）

        Args:
            user_query: 用户查询
            session_id: 会话ID
            intersection_id: 指定路口ID
            show_reasoning: 是否返回推理过程
            max_steps: 最大推理步数

        Returns:
            AgentQueryResponse: 包含答案和推理步骤的响应
        """
        start_time = time.time()
        session_id = session_id or str(uuid.uuid4())
        tracer = self.tracer

        # 开始追踪
        if tracer:
            tracer.start_trace(session_id, {
                "query": user_query[:100],
                "intersection_id": intersection_id
            })

        # 记录指标
        if self.metrics:
            self.metrics.requests_in_progress.inc()

        try:
            # ========== 1. 限流检查 ==========
            if self.protection_service:
                allowed, reason = await self.protection_service.check_limits(session_id)
                if not allowed:
                    if tracer:
                        tracer.record_rate_limited(reason, session_id, session_id)
                    if self.metrics:
                        self.metrics.rate_limited.inc(reason="limit_check")

                    return AgentQueryResponse(
                        answer=f"请求受限: {reason}",
                        session_id=session_id,
                        confidence=0.0,
                        reasoning_steps=[],
                        sources=[],
                        tools_used=[],
                        duration_ms=int((time.time() - start_time) * 1000)
                    )

            # ========== 2. 初始化组件 ==========
            reasoning_steps: List[ReasoningStep] = []
            context: List[Dict[str, Any]] = []

            if not self.tool_registry:
                from app.services.agent.tool_registry import ToolRegistry
                self.tool_registry = ToolRegistry()

            # ========== 3. 获取记忆上下文 ==========
            memory = await self._get_memory_instance()

            history_context = ""
            try:
                history_context = await memory.get_conversation_context(session_id, limit=10)
            except Exception as e:
                logger.warning(f"Failed to load history: {e}")

            similar_patterns = []
            try:
                current_context = {"query": user_query, "intersection_id": intersection_id}
                similar_patterns = await memory.find_similar_patterns(
                    pattern_type="traffic_analysis",
                    current_context=current_context,
                    top_k=2
                )
            except Exception as e:
                logger.warning(f"Failed to load similar patterns: {e}")

            # ========== 4. 保存用户问题到记忆 ==========
            try:
                await memory.add_conversation(
                    session_id=session_id,
                    role="user",
                    content=user_query,
                    metadata={"intersection_id": intersection_id}
                )
            except Exception as e:
                logger.warning(f"Failed to save user message: {e}")

            system_prompt = self._build_system_prompt(history_context, similar_patterns)

            # ========== 5. ReAct 推理循环 ==========
            for step_num in range(1, max_steps + 1):
                try:
                    # 保存Checkpoint
                    if self.enable_checkpoint:
                        checkpoint_mgr = await self._get_checkpoint_manager()
                        if checkpoint_mgr:
                            await checkpoint_mgr.save_checkpoint(
                                session_id=session_id,
                                step=step_num,
                                state={
                                    "context": context,
                                    "reasoning_steps": [s.model_dump() for s in reasoning_steps],
                                    "query": user_query
                                }
                            )

                    # 记录步骤开始
                    if tracer:
                        tracer.start_step(step_num, session_id)

                    # 1. Thought
                    action_plan = await self._reasoning_step(
                        system_prompt=system_prompt,
                        user_query=user_query,
                        context=context,
                        steps=reasoning_steps,
                        step_num=step_num
                    )

                    # 2. 检查是否为最终答案
                    if action_plan.get("is_final", False) or action_plan.get("action_type") == "final_answer":
                        final_answer = action_plan.get("thought", action_plan.get("answer", ""))
                        confidence = action_plan.get("confidence", 0.8)

                        options = self._generate_options(user_query, context, reasoning_steps)

                        # 保存助手回复
                        try:
                            await memory.add_conversation(
                                session_id=session_id,
                                role="assistant",
                                content=final_answer,
                                metadata={
                                    "confidence": confidence,
                                    "tools_used": self._extract_tools_used(reasoning_steps)
                                }
                            )
                        except Exception as e:
                            logger.warning(f"Failed to save assistant message: {e}")

                        # 保存成功模式
                        if confidence > 0.7:
                            try:
                                await memory.save_successful_pattern(
                                    pattern_type="traffic_analysis",
                                    problem_context={"query": user_query, "intersection_id": intersection_id},
                                    solution={
                                        "summary": final_answer,
                                        "tools": self._extract_tools_used(reasoning_steps)
                                    },
                                    success_metrics={
                                        "confidence": confidence,
                                        "steps": len(reasoning_steps)
                                    }
                                )
                            except Exception as e:
                                logger.warning(f"Failed to save pattern: {e}")

                        duration_ms = int((time.time() - start_time) * 1000)

                        # 记录指标
                        if self.metrics:
                            self.metrics.reasoning_steps.observe(len(reasoning_steps))
                            self.metrics.requests_total.inc(status="success", reason="completed")
                            self.metrics.request_duration.observe(duration_ms / 1000)

                        # 结束追踪
                        if tracer:
                            tracer.end_trace(session_id, success=True)

                        return AgentQueryResponse(
                            answer=final_answer,
                            session_id=session_id,
                            confidence=confidence,
                            reasoning_steps=reasoning_steps if show_reasoning else [],
                            sources=self._extract_sources(reasoning_steps),
                            tools_used=self._extract_tools_used(reasoning_steps),
                            duration_ms=duration_ms,
                            options=options,
                            data_summary=self._extract_data_summary(context)
                        )

                    # 3. Action
                    tool_name = action_plan.get("tool_name", "")
                    tool_args = action_plan.get("tool_args", {})

                    if not tool_name:
                        reasoning_steps.append(ReasoningStep(
                            step=step_num,
                            thought=action_plan.get("thought", "无法确定行动"),
                            action=None,
                            args=None,
                            observation="无法确定下一步行动",
                            status="failed"
                        ))
                        continue

                    # 记录工具调用
                    if tracer:
                        tracer.record_tool_call(tool_name, tool_args, step_num, session_id)

                    # 检查工具熔断器
                    if self.protection_service:
                        tool_cb = self.protection_service.get_tool_circuit_breaker(tool_name)

                        tool_start = time.time()
                        try:
                            observation = await tool_cb.call(
                                self._execute_tool,
                                tool_name, tool_args, intersection_id
                            )
                            tool_duration = int((time.time() - tool_start) * 1000)
                        except Exception as e:
                            if tracer:
                                tracer.record_error(e, step_num, session_id, f"tool_{tool_name}")
                            if self.metrics:
                                self.metrics.tool_calls_total.inc(tool=tool_name, status="error")
                            observation = f"工具执行失败: {str(e)}"
                            tool_duration = int((time.time() - tool_start) * 1000)
                    else:
                        tool_start = time.time()
                        observation = await self._execute_tool(tool_name, tool_args, intersection_id)
                        tool_duration = int((time.time() - tool_start) * 1000)

                    # 记录工具结果
                    if tracer:
                        tracer.record_tool_result(
                            tool_name, True, tool_duration, step_num, session_id, "",
                            len(str(observation))
                        )

                    if self.metrics:
                        self.metrics.tool_calls_total.inc(tool=tool_name, status="success")
                        self.metrics.tool_duration.observe(tool_duration / 1000, tool=tool_name, status="success")

                    # 记录推理步骤
                    reasoning_step = ReasoningStep(
                        step=step_num,
                        thought=action_plan.get("thought", ""),
                        action=tool_name,
                        args=tool_args,
                        status="completed"
                    )
                    reasoning_steps.append(reasoning_step)

                    # Observation
                    reasoning_step.observation = self._truncate_observation(observation)

                    # 将结果加入上下文
                    context.append({
                        "tool": tool_name,
                        "observation": observation
                    })

                    # 记录步骤完成
                    if tracer:
                        tracer.end_step(step_num, session_id, "", int((time.time() - tool_start) * 1000))

                except Exception as e:
                    logger.error(f"Error in reasoning step {step_num}: {e}")
                    if tracer:
                        tracer.record_error(e, step_num, session_id, "reasoning_step")

                    reasoning_steps.append(ReasoningStep(
                        step=step_num,
                        thought=f"执行出错: {str(e)}",
                        action=None,
                        args=None,
                        observation=f"步骤执行失败: {str(e)}",
                        status="failed"
                    ))

                    if self.metrics:
                        self.metrics.errors_total.inc(type=type(e).__name__, source="reasoning_step")

            # ========== 6. 达到最大步数 ==========
            duration_ms = int((time.time() - start_time) * 1000)
            summary = self._generate_summary_from_context(context)

            # 记录指标
            if self.metrics:
                self.metrics.reasoning_steps.observe(len(reasoning_steps))
                self.metrics.requests_total.inc(status="success", reason="max_steps")
                self.metrics.request_duration.observe(duration_ms / 1000)

            if tracer:
                tracer.end_trace(session_id, success=True)

            return AgentQueryResponse(
                answer=summary,
                session_id=session_id,
                confidence=0.6,
                reasoning_steps=reasoning_steps if show_reasoning else [],
                sources=self._extract_sources(reasoning_steps),
                tools_used=self._extract_tools_used(reasoning_steps),
                duration_ms=duration_ms,
                options=self._generate_options(user_query, context, reasoning_steps)
            )

        except Exception as e:
            logger.error(f"Agent execution error: {e}")
            if tracer:
                tracer.record_error(e, 0, session_id, "agent_execution")
            if self.metrics:
                self.metrics.requests_total.inc(status="error", reason="exception")
                self.metrics.errors_total.inc(type=type(e).__name__, source="agent_execution")

            if tracer:
                tracer.end_trace(session_id, success=False)

            return AgentQueryResponse(
                answer=f"Agent执行出错: {str(e)}",
                session_id=session_id,
                confidence=0.0,
                reasoning_steps=[],
                sources=[],
                tools_used=[],
                duration_ms=int((time.time() - start_time) * 1000)
            )

    async def _reasoning_step(
        self,
        system_prompt: str,
        user_query: str,
        context: List[Dict[str, Any]],
        steps: List[ReasoningStep],
        step_num: int
    ) -> Dict[str, Any]:
        """执行单个推理步骤"""

        tracer = self.tracer
        llm_start = time.time()

        history = self._format_history(context)
        steps_summary = self._format_steps(steps)

        prompt = f"""{system_prompt}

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
{{"action_type": "工具名称", "tool_name": "工具名称", "tool_args": {{"参数名": "参数值"}}, "thought": "你的推理过程"}}

## 可用工具
{self._get_available_tools_description()}

请只输出 JSON，不要有其他内容："""

        # 记录LLM调用开始
        if tracer:
            tracer.start_llm_call(session_id="", model=settings.LLM_MODEL)

        response = await self._call_llm(prompt)

        # 记录LLM调用完成
        llm_duration = int((time.time() - llm_start) * 1000)
        if tracer:
            tracer.end_llm_call(session_id="", span_id="", success=True, duration_ms=llm_duration)
        if self.metrics:
            self.metrics.llm_calls_total.inc(status="success")
            self.metrics.llm_duration.observe(llm_duration / 1000)

        try:
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                response = response.split("```")[1].split("```")[0]

            return json.loads(response.strip())
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse LLM response as JSON: {response[:200]}")
            return {
                "is_final": True,
                "thought": response.strip(),
                "confidence": 0.7
            }

    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM（带熔断器保护）"""

        if not self.llm_client:
            self._init_llm_client()

        if not self.llm_client:
            return json.dumps({
                "is_final": True,
                "thought": "LLM 服务未启用，请联系管理员配置。",
                "confidence": 0.0
            })

        # 使用熔断器保护LLM调用
        if self.protection_service:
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
        else:
            return await self._do_llm_call(prompt)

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

            if self.metrics:
                usage = response.usage
                if usage:
                    self.metrics.llm_tokens.inc(usage.prompt_tokens, type="prompt")
                    self.metrics.llm_tokens.inc(usage.completion_tokens, type="completion")

            return response.choices[0].message.content
        except Exception as e:
            raise

    async def _execute_tool(
        self,
        tool_name: str,
        args: Dict[str, Any],
        intersection_id: Optional[str] = None
    ) -> str:
        """执行工具调用"""
        if not self.tool_registry:
            from app.services.agent.tool_registry import ToolRegistry
            self.tool_registry = ToolRegistry()

        try:
            if hasattr(self.tool_registry, tool_name):
                func = getattr(self.tool_registry, tool_name)
                if intersection_id and 'intersection_id' in args and not args['intersection_id']:
                    args['intersection_id'] = intersection_id

                result = await func(**args)

                if isinstance(result, dict):
                    return json.dumps(result, ensure_ascii=False, indent=2)
                return str(result)

            return f"工具 {tool_name} 不存在"
        except Exception as e:
            logger.error(f"Tool execution failed: {tool_name}, error: {e}")
            raise

    # ========== 以下方法与原版相同，保持向后兼容 ==========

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
- 回答要简洁、专业、使用中文，包含具体数据"""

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
            "generate_report - 生成报告（参数: report_type: daily/weekly/monthly）",
            "list_emergency_plans - 获取应急预案列表",
            "activate_plan - 激活应急预案（参数: plan_id, reason）",
            "suggest_plan - 推荐应急预案（参数: situation, intersection_id）",
            "navigate_to - 获取可跳转的页面选项（参数: destination 可选）",
            "proactive_check - 执行主动推理检查"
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

    def _format_steps(self, steps: List[ReasoningStep]) -> str:
        if not steps:
            return "（这是第一步推理）"
        lines = []
        for s in steps:
            action = s.action or "（无）"
            lines.append(f"步骤 {s.step}: {s.thought} → 调用 {action}")
        return "\n".join(lines)

    def _truncate_observation(self, observation: str, max_length: int = 500) -> str:
        if len(observation) <= max_length:
            return observation
        return observation[:max_length] + f"\n...（已截断，共 {len(observation)} 字符）"

    def _extract_sources(self, steps: List[ReasoningStep]) -> List[str]:
        sources = set()
        for step in steps:
            if step.action:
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
                source = source_map.get(step.action, step.action)
                sources.add(source)
        return list(sources)

    def _extract_tools_used(self, steps: List[ReasoningStep]) -> List[str]:
        tools = []
        for step in steps:
            if step.action:
                tools.append(step.action)
        return tools

    def _generate_summary_from_context(self, context: List[Dict[str, Any]]) -> str:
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

    def _generate_options(
        self,
        user_query: str,
        context: List[Dict[str, Any]],
        steps: List[ReasoningStep]
    ) -> List[OptionItem]:
        options = []
        used_tools = set()
        for step in steps:
            if step.action:
                used_tools.add(step.action)

        if "get_traffic_status" in used_tools:
            options.append(OptionItem(
                id="view_traffic_detail",
                label="查看详细交通数据",
                description="查看各路口的实时流量、速度、拥堵指数",
                action="query",
                value="查看各路口的实时流量、速度、拥堵指数详情",
                icon="DataLine",
                priority=90
            ))

        if "get_incident_list" in used_tools:
            options.append(OptionItem(
                id="view_incidents",
                label="查看活跃事故",
                description="查看当前所有活跃交通事故详情",
                action="query",
                value="查看当前所有活跃交通事故详情",
                icon="Warning",
                priority=85
            ))

        if "get_congestion_ranking" in used_tools:
            options.append(OptionItem(
                id="view_ranking",
                label="查看拥堵排名",
                description="查看路口拥堵排名TOP10",
                action="query",
                value="查看拥堵排名TOP10",
                icon="TrendCharts",
                priority=80
            ))

        options.append(OptionItem(
            id="predict_traffic",
            label="预测未来交通",
            description="预测未来1-2小时的交通流量",
            action="analyze",
            value="预测未来2小时的交通流量",
            icon="Timer",
            priority=60
        ))

        options.sort(key=lambda x: x.priority, reverse=True)
        return options[:6]

    def _extract_data_summary(self, context: List[Dict[str, Any]]) -> Dict[str, Any]:
        summary = {"metrics": [], "key_findings": [], "has_chart_data": False}

        for c in context:
            try:
                obs = c.get('observation', '')
                if not obs or obs.startswith('工具执行失败'):
                    continue

                if obs.startswith('{') or obs.startswith('['):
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


# 兼容旧的导入方式
AgentExecutor = AgentExecutorV2


# 全局实例
_agent_executor_v2: Optional[AgentExecutorV2] = None


def get_agent_executor_v2() -> AgentExecutorV2:
    """获取增强版Agent执行器实例"""
    global _agent_executor_v2
    if _agent_executor_v2 is None:
        _agent_executor_v2 = AgentExecutorV2()
    return _agent_executor_v2
