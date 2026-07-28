"""
命令下发 API

提供命令创建、查询、取消等接口。

API 端点:
- POST /commands/send     - 向设备下发命令
- GET  /commands/list     - 查询命令列表
- GET  /commands/{id}     - 获取命令详情
- POST /commands/{id}/cancel - 取消命令
"""

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from enum import Enum
import logging
import uuid

from app.services.command_system import (
    CommandRegistry, CommandExecutor, CommandContext,
    CommandStatus, CommandPriority, CommandResult
)
from app.services.cache import CacheManager

router = APIRouter(prefix="/commands", tags=["命令管理"])

logger = logging.getLogger(__name__)


# ==================== Schema 定义 ====================

class CommandPriorityEnum(str, Enum):
    """命令优先级枚举"""
    CRITICAL = "critical"
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"
    BACKGROUND = "background"


class CommandPriorityValue:
    """优先级值映射"""
    _map = {
        CommandPriorityEnum.CRITICAL: 10,
        CommandPriorityEnum.HIGH: 8,
        CommandPriorityEnum.NORMAL: 5,
        CommandPriorityEnum.LOW: 3,
        CommandPriorityEnum.BACKGROUND: 1
    }
    
    @classmethod
    def to_enum(cls, priority: CommandPriority):
        for k, v in cls._map.items():
            if v == priority.value:
                return k
        return CommandPriorityEnum.NORMAL
    
    @classmethod
    def to_value(cls, priority: CommandPriorityEnum) -> int:
        return cls._map.get(priority, 5)


class SendCommandRequest(BaseModel):
    """下发命令请求"""
    device_id: str = Field(..., description="目标设备ID")
    command: str = Field(..., description="命令类型")
    params: Optional[Dict[str, Any]] = Field(None, description="命令参数")
    priority: CommandPriorityEnum = Field(
        CommandPriorityEnum.NORMAL, 
        description="优先级"
    )
    expired_seconds: int = Field(
        300, ge=30, le=3600,
        description="过期时间（秒）"
    )
    execute_immediately: bool = Field(
        False,
        description="是否立即执行（通过轮询）"
    )


class SendCommandResponse(BaseModel):
    """下发命令响应"""
    success: bool
    command_id: str
    device_id: str
    command: str
    priority: str
    status: str
    created_at: str
    expired_at: str
    message: str


class CommandInfo(BaseModel):
    """命令信息"""
    command_id: str
    device_id: str
    command: str
    params: Optional[Dict[str, Any]]
    priority: str
    priority_value: int
    status: str
    result: Optional[Dict[str, Any]]
    error_message: Optional[str]
    created_at: str
    executed_at: Optional[str]
    expired_at: Optional[str]


class CommandListResponse(BaseModel):
    """命令列表响应"""
    commands: List[CommandInfo]
    total: int
    page: int
    page_size: int


class CancelCommandResponse(BaseModel):
    """取消命令响应"""
    success: bool
    command_id: str
    message: str


class CommandResultResponse(BaseModel):
    """命令执行结果响应"""
    success: bool
    command_id: str
    status: str
    result: Optional[Dict[str, Any]]
    message: Optional[str]


# ==================== 内存存储（实际项目应使用数据库） ====================

class CommandStore:
    """
    命令存储（内存实现）
    
    实际项目中应使用数据库存储。
    """
    
    def __init__(self):
        self._commands: Dict[str, CommandContext] = {}
    
    def save(self, context: CommandContext) -> None:
        self._commands[context.command_id] = context
    
    def get(self, command_id: str) -> Optional[CommandContext]:
        return self._commands.get(command_id)
    
    def list(
        self,
        device_id: Optional[str] = None,
        status: Optional[CommandStatus] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[CommandContext]:
        results = []
        for cmd in self._commands.values():
            if device_id and cmd.device_id != device_id:
                continue
            if status and cmd.status != status:
                continue
            results.append(cmd)
        
        # 按创建时间倒序
        results.sort(key=lambda x: x.created_at, reverse=True)
        return results[skip:skip+limit]
    
    def delete(self, command_id: str) -> bool:
        if command_id in self._commands:
            del self._commands[command_id]
            return True
        return False


# 全局命令存储
command_store = CommandStore()


# ==================== API 端点 ====================

@router.post("/send", response_model=SendCommandResponse)
async def send_command(
    request: SendCommandRequest,
    background_tasks: BackgroundTasks
):
    """
    向设备下发命令
    
    命令会被存储到数据库，设备通过轮询接口获取。
    """
    # 生成命令ID
    command_id = f"cmd_{uuid.uuid4().hex[:12]}"
    
    # 获取优先级
    priority_value = CommandPriorityValue.to_value(request.priority)
    priority = CommandPriority(priority_value)
    
    # 创建命令上下文
    context = CommandContext(
        command_id=command_id,
        device_id=request.device_id,
        command=request.command,
        params=request.params or {},
        priority=priority,
        status=CommandStatus.PENDING,
        created_at=datetime.now(),
        expired_at=datetime.now() + timedelta(seconds=request.expired_seconds)
    )
    
    # 验证命令处理器是否存在
    registry = CommandRegistry.get_instance()
    handler = registry.get_handler(request.command, request.device_id)

    if not handler:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown command: {request.command}"
        )

    # 2026-07-22: deprecated 命令显式拒绝（避免静默空壳）
    # text_to_speech 在新链路 device_command_service + /api/v1/broadcast/send 才能真下发
    if getattr(handler, "deprecated", False):
        raise HTTPException(
            status_code=410,
            detail=(
                f"Command '{request.command}' 已被废弃，仅记录日志不会真正下发到设备。"
                f"请改用新接口: Agent 工具 send_broadcast / POST /api/v1/broadcast/send。"
                f"原 handler 描述: {handler.description}"
            ),
        )

    # 验证参数
    error = handler.validate_params(request.params or {})
    if error:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid params: {error}"
        )
    
    # 保存到存储
    command_store.save(context)
    
    logger.info(f"Command created: {command_id} -> {request.device_id}/{request.command}")
    
    return SendCommandResponse(
        success=True,
        command_id=command_id,
        device_id=request.device_id,
        command=request.command,
        priority=request.priority.value,
        status=context.status.value,
        created_at=context.created_at.isoformat(),
        expired_at=context.expired_at.isoformat(),
        message="Command created successfully"
    )


@router.get("/list", response_model=CommandListResponse)
async def list_commands(
    device_id: Optional[str] = Query(None, description="设备ID筛选"),
    status: Optional[str] = Query(None, description="状态筛选: pending/executing/executed/failed/expired"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量")
):
    """
    查询命令列表
    
    支持按设备ID和状态筛选。
    """
    # 转换状态
    status_enum = None
    if status:
        status_map = {
            "pending": CommandStatus.PENDING,
            "executing": CommandStatus.EXECUTING,
            "executed": CommandStatus.EXECUTED,
            "failed": CommandStatus.FAILED,
            "expired": CommandStatus.EXPIRED,
            "cancelled": CommandStatus.CANCELLED
        }
        status_enum = status_map.get(status)
    
    # 计算分页
    skip = (page - 1) * page_size
    
    # 查询
    commands = command_store.list(
        device_id=device_id,
        status=status_enum,
        skip=skip,
        limit=page_size
    )
    
    # 转换
    command_infos = []
    for cmd in commands:
        command_infos.append(CommandInfo(
            command_id=cmd.command_id,
            device_id=cmd.device_id,
            command=cmd.command,
            params=cmd.params,
            priority=CommandPriorityValue.to_enum(cmd.priority).value,
            priority_value=cmd.priority.value,
            status=cmd.status.value,
            result=cmd.result,
            error_message=cmd.error_message,
            created_at=cmd.created_at.isoformat(),
            executed_at=cmd.executed_at.isoformat() if cmd.executed_at else None,
            expired_at=cmd.expired_at.isoformat() if cmd.expired_at else None
        ))
    
    return CommandListResponse(
        commands=command_infos,
        total=len(command_infos),
        page=page,
        page_size=page_size
    )


@router.get("/{command_id}", response_model=CommandInfo)
async def get_command(command_id: str):
    """
    获取命令详情
    """
    context = command_store.get(command_id)
    
    if not context:
        raise HTTPException(
            status_code=404,
            detail=f"Command not found: {command_id}"
        )
    
    return CommandInfo(
        command_id=context.command_id,
        device_id=context.device_id,
        command=context.command,
        params=context.params,
        priority=CommandPriorityValue.to_enum(context.priority).value,
        priority_value=context.priority.value,
        status=context.status.value,
        result=context.result,
        error_message=context.error_message,
        created_at=context.created_at.isoformat(),
        executed_at=context.executed_at.isoformat() if context.executed_at else None,
        expired_at=context.expired_at.isoformat() if context.expired_at else None
    )


@router.post("/{command_id}/cancel", response_model=CancelCommandResponse)
async def cancel_command(command_id: str):
    """
    取消命令
    
    只能取消状态为 pending 的命令。
    """
    context = command_store.get(command_id)
    
    if not context:
        raise HTTPException(
            status_code=404,
            detail=f"Command not found: {command_id}"
        )
    
    if context.status != CommandStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel command with status: {context.status.value}"
        )
    
    context.status = CommandStatus.CANCELLED
    command_store.save(context)
    
    logger.info(f"Command cancelled: {command_id}")
    
    return CancelCommandResponse(
        success=True,
        command_id=command_id,
        message="Command cancelled successfully"
    )


@router.post("/{command_id}/execute", response_model=CommandResultResponse)
async def execute_command_manually(
    command_id: str,
    background_tasks: BackgroundTasks
):
    """
    手动执行命令
    
    用于测试或紧急情况。
    """
    context = command_store.get(command_id)
    
    if not context:
        raise HTTPException(
            status_code=404,
            detail=f"Command not found: {command_id}"
        )
    
    if context.status != CommandStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot execute command with status: {context.status.value}"
        )
    
    # 更新状态
    context.status = CommandStatus.EXECUTING
    command_store.save(context)
    
    # 执行（后台）
    async def do_execute():
        executor = CommandExecutor()
        result = await executor.execute_command(context)
        command_store.save(context)
    
    background_tasks.add_task(do_execute)
    
    return CommandResultResponse(
        success=True,
        command_id=command_id,
        status="executing",
        result=None,
        message="Command execution started"
    )
