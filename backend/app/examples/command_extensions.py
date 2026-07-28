"""
扩展命令示例

展示如何扩展命令系统，添加自定义命令。

使用方法:
1. 实现 ICommandHandler 接口
2. 使用 @register_command 装饰器注册
"""

from app.services.command_system import (
    BaseCommandHandler, CommandContext, CommandResult,
    CommandPriority, register_command
)
import asyncio
import logging
import os

logger = logging.getLogger(__name__)


# ==================== 示例1: 重启指定进程 ====================

@register_command("restart_process", priority=CommandPriority.HIGH, timeout=60)
class RestartProcessHandler(BaseCommandHandler):
    """
    重启指定进程
    
    参数:
        - process_name: 进程名称
        - force: 是否强制kill
    
    示例:
        {"process_name": "traffic_monitor", "force": true}
    """
    
    @property
    def description(self) -> str:
        return "Restart specified process on the device"
    
    @property
    def retry_on_failure(self) -> bool:
        return True
    
    def validate_params(self, params):
        if "process_name" not in params:
            return "Missing required param: process_name"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        process_name = context.params.get("process_name")
        force = context.params.get("force", False)
        
        logger.info(f"Restarting process: {process_name} (force={force})")
        
        # 模拟执行
        await asyncio.sleep(1)
        
        # 实际实现应该:
        # 1. 查找进程 PID
        # 2. 发送 SIGTERM (或 SIGKILL)
        # 3. 等待进程退出
        # 4. 启动新进程
        
        return CommandResult(
            success=True,
            message=f"Process {process_name} restarted successfully",
            data={
                "process_name": process_name,
                "old_pid": 1234,
                "new_pid": 5678
            }
        )


# ==================== 示例2: 信号调整 ====================

@register_command("adjust_signal", priority=CommandPriority.HIGH, timeout=30)
class AdjustSignalHandler(BaseCommandHandler):
    """
    调整交通信号方案
    
    参数:
        - plan: 信号方案 (adaptive/plan1/plan2/plan3/flash/allred/off)
        - mode: 模式 (adaptive/fixed/Manual)
        - emergency_override: 是否紧急覆盖
    
    示例:
        {"plan": "adaptive", "mode": "adaptive", "emergency_override": false}
    """
    
    @property
    def description(self) -> str:
        return "Adjust traffic signal plan"
    
    def validate_params(self, params):
        valid_plans = ["adaptive", "plan1", "plan2", "plan3", "flash", "allred", "off"]
        if "plan" not in params:
            return "Missing required param: plan"
        if params["plan"] not in valid_plans:
            return f"Invalid plan: {params['plan']}. Valid: {valid_plans}"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        plan = context.params["plan"]
        mode = context.params.get("mode", "adaptive")
        emergency = context.params.get("emergency_override", False)
        
        logger.info(f"Adjusting signal: plan={plan}, mode={mode}, emergency={emergency}")
        
        # 实际实现应该:
        # 1. 调用信号机 API
        # 2. 等待执行完成
        # 3. 返回执行结果
        
        await asyncio.sleep(0.5)
        
        return CommandResult(
            success=True,
            message=f"Signal adjusted to {plan}",
            data={
                "plan": plan,
                "mode": mode,
                "applied": True,
                "effective_time": "2026-06-02T14:30:00+08:00"
            }
        )


# ==================== 示例3: 获取设备日志 ====================

@register_command("get_log", priority=CommandPriority.LOW, timeout=30)
class GetLogHandler(BaseCommandHandler):
    """
    获取设备日志
    
    参数:
        - lines: 行数 (默认100)
        - level: 日志级别 (debug/info/warning/error)
        - pattern: 过滤模式
    
    示例:
        {"lines": 100, "level": "error"}
    """
    
    @property
    def description(self) -> str:
        return "Get device system logs"
    
    def validate_params(self, params):
        lines = params.get("lines", 100)
        if not isinstance(lines, int) or lines < 1 or lines > 10000:
            return "Invalid lines: must be 1-10000"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        lines = context.params.get("lines", 100)
        level = context.params.get("level", "info")
        pattern = context.params.get("pattern")
        
        logger.info(f"Getting logs: lines={lines}, level={level}")
        
        # 实际实现应该读取系统日志
        # 使用 tail -n 命令
        
        await asyncio.sleep(0.3)
        
        # 模拟日志内容
        logs = [
            f"[2026-06-02 14:25:00] INFO - System started",
            f"[2026-06-02 14:25:01] INFO - MQTT connected",
            f"[2026-06-02 14:30:00] INFO - Heartbeat sent",
        ]
        
        if level == "error":
            logs.append(f"[2026-06-02 14:28:00] ERROR - Connection timeout")
        
        return CommandResult(
            success=True,
            message=f"Retrieved {len(logs)} log lines",
            data={
                "lines": logs,
                "total_lines": len(logs),
                "level": level
            }
        )


# ==================== 示例4: 拉取代码更新 ====================

@register_command("git_pull", priority=CommandPriority.NORMAL, timeout=300)
class GitPullHandler(BaseCommandHandler):
    """
    拉取代码更新
    
    参数:
        - branch: 分支名 (默认 main)
        - force: 是否强制重置
        - restart_after: 更新后是否重启服务
    
    示例:
        {"branch": "main", "restart_after": true}
    """
    
    @property
    def description(self) -> str:
        return "Pull latest code from git repository"
    
    def validate_params(self, params):
        return None  # 所有参数都是可选的
    
    async def execute(self, context: CommandContext) -> CommandResult:
        branch = context.params.get("branch", "main")
        force = context.params.get("force", False)
        restart_after = context.params.get("restart_after", False)
        
        logger.info(f"Git pull: branch={branch}, force={force}")
        
        # 模拟执行
        await asyncio.sleep(2)
        
        result_data = {
            "branch": branch,
            "pulled_commits": 5,
            "latest_commit": "abc1234",
            "restart_scheduled": restart_after
        }
        
        if restart_after:
            # 可以在这里触发重启命令
            logger.info("Scheduling service restart after git pull")
        
        return CommandResult(
            success=True,
            message=f"Pulled latest code from {branch}",
            data=result_data
        )


# ==================== 示例5: 紧急车辆响应 ====================

@register_command("emergency_vehicle", priority=CommandPriority.CRITICAL, timeout=10)
class EmergencyVehicleHandler(BaseCommandHandler):
    """
    紧急车辆响应 (最高优先级)
    
    参数:
        - vehicle_type: 车辆类型 (ambulance/fire/police)
        - direction: 行驶方向
        - intersection_id: 目标路口ID
    
    示例:
        {"vehicle_type": "ambulance", "direction": "north", "intersection_id": "INT_001"}
    """
    
    @property
    def description(self) -> str:
        return "Handle emergency vehicle passage (highest priority)"
    
    def validate_params(self, params):
        if "vehicle_type" not in params:
            return "Missing required param: vehicle_type"
        valid_types = ["ambulance", "fire", "police"]
        if params["vehicle_type"] not in valid_types:
            return f"Invalid vehicle_type. Valid: {valid_types}"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        vehicle_type = context.params["vehicle_type"]
        direction = context.params.get("direction", "north")
        intersection_id = context.params.get("intersection_id")
        
        logger.warning(f"EMERGENCY VEHICLE: {vehicle_type} heading {direction}")
        
        # 紧急响应应该立即设置绿灯
        await asyncio.sleep(0.2)
        
        return CommandResult(
            success=True,
            message=f"Emergency response activated for {vehicle_type}",
            data={
                "vehicle_type": vehicle_type,
                "direction": direction,
                "signal_action": "green_priority",
                "affected_roads": ["north", "south"],
                "response_time_ms": 200
            }
        )


# ==================== 示例6: 定时任务调度 ====================

@register_command("schedule_task", priority=CommandPriority.BACKGROUND, timeout=5)
class ScheduleTaskHandler(BaseCommandHandler):
    """
    调度定时任务
    
    参数:
        - task_name: 任务名称
        - schedule_type: 调度类型 (cron/interval/once)
        - cron: cron表达式 (可选)
        - interval_seconds: 间隔秒数 (可选)
    
    示例:
        {"task_name": "daily_report", "schedule_type": "cron", "cron": "0 3 * * *"}
    """
    
    @property
    def description(self) -> str:
        return "Schedule a background task"
    
    def validate_params(self, params):
        if "task_name" not in params:
            return "Missing required param: task_name"
        if "schedule_type" not in params:
            return "Missing required param: schedule_type"
        valid_types = ["cron", "interval", "once"]
        if params["schedule_type"] not in valid_types:
            return f"Invalid schedule_type. Valid: {valid_types}"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        task_name = context.params["task_name"]
        schedule_type = context.params["schedule_type"]
        cron = context.params.get("cron")
        interval = context.params.get("interval_seconds")
        
        logger.info(f"Scheduling task: {task_name}, type={schedule_type}")
        
        # 实际实现应该:
        # 1. 将任务添加到调度器
        # 2. 持久化任务配置
        
        task_id = f"task_{context.command_id}"
        
        return CommandResult(
            success=True,
            message=f"Task {task_name} scheduled successfully",
            data={
                "task_id": task_id,
                "task_name": task_name,
                "schedule_type": schedule_type,
                "next_run": "2026-06-02T15:00:00+08:00"
            }
        )


# ==================== 示例7: 自定义报告生成 ====================

@register_command("generate_report", priority=CommandPriority.NORMAL, timeout=60)
class GenerateReportHandler(BaseCommandHandler):
    """
    生成自定义报告
    
    参数:
        - report_type: 报告类型 (traffic/summary/daily/weekly)
        - start_date: 开始日期 (可选)
        - end_date: 结束日期 (可选)
        - format: 输出格式 (json/pdf/csv)
    
    示例:
        {"report_type": "daily", "format": "pdf"}
    """
    
    @property
    def description(self) -> str:
        return "Generate custom traffic report"
    
    def validate_params(self, params):
        if "report_type" not in params:
            return "Missing required param: report_type"
        valid_types = ["traffic", "summary", "daily", "weekly"]
        if params["report_type"] not in valid_types:
            return f"Invalid report_type. Valid: {valid_types}"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        report_type = context.params["report_type"]
        start_date = context.params.get("start_date")
        end_date = context.params.get("end_date")
        output_format = context.params.get("format", "json")
        
        logger.info(f"Generating report: type={report_type}, format={output_format}")
        
        # 模拟报告生成
        await asyncio.sleep(2)
        
        return CommandResult(
            success=True,
            message=f"{report_type} report generated",
            data={
                "report_id": f"report_{context.command_id}",
                "report_type": report_type,
                "format": output_format,
                "download_url": f"/reports/{report_type}_{context.command_id}.{output_format}",
                "generated_at": "2026-06-02T14:30:00+08:00"
            }
        )


# ==================== 示例8: 设备配置更新 ====================

@register_command("update_config", priority=CommandPriority.NORMAL, timeout=30)
class UpdateConfigHandler(BaseCommandHandler):
    """
    更新设备配置
    
    参数:
        - config_key: 配置键
        - config_value: 配置值
        - restart_required: 是否需要重启生效
    
    示例:
        {"config_key": "heartbeat_interval", "config_value": 30, "restart_required": false}
    """
    
    @property
    def description(self) -> str:
        return "Update device configuration"
    
    def validate_params(self, params):
        if "config_key" not in params:
            return "Missing required param: config_key"
        if "config_value" not in params:
            return "Missing required param: config_value"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        config_key = context.params["config_key"]
        config_value = context.params["config_value"]
        restart_required = context.params.get("restart_required", False)
        
        logger.info(f"Updating config: {config_key} = {config_value}")
        
        # 实际实现应该:
        # 1. 更新配置文件
        # 2. 发送 SIGHUP 通知应用重载配置
        
        await asyncio.sleep(0.5)
        
        return CommandResult(
            success=True,
            message=f"Config {config_key} updated",
            data={
                "config_key": config_key,
                "old_value": "60",
                "new_value": str(config_value),
                "restart_required": restart_required,
                "applied": not restart_required
            }
        )
