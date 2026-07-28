"""
设备运维相关 Pydantic 模式
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


# ==================== 健康状态 ====================

class HealthStatus(BaseModel):
    """健康状态"""
    score: int = Field(..., description="健康评分 0-100")
    level: str = Field(..., description="健康等级: excellent/good/warning/danger/critical")
    issues: List[str] = Field(default_factory=list, description="问题列表")
    device_id: str = Field(..., description="设备ID")
    last_check: str = Field(..., description="检查时间")


class ProcessInfo(BaseModel):
    """进程信息"""
    name: str = Field(..., description="进程名称")
    pid: Optional[int] = Field(None, description="进程ID")
    cpu: Optional[float] = Field(None, description="CPU使用率%")
    mem: Optional[float] = Field(None, description="内存使用率%")
    status: str = Field(..., description="状态: running/stopped")
    uptime: Optional[int] = Field(None, description="运行时间秒")


class DeviceOpsStatus(BaseModel):
    """设备运维状态"""
    device_id: str
    device_name: str
    status: str
    health_score: int
    health_level: str
    health_issues: List[str]
    uptime: str
    uptime_seconds: Optional[int]
    cpu_temp: Optional[float]
    cpu_usage: Optional[float]
    memory_usage: Optional[float]
    disk_usage: Optional[float]
    power_status: Optional[str]
    signal_strength: Optional[int]
    ip_address: Optional[str]
    last_heartbeat: Optional[str]
    code_version: Optional[str]
    code_commit: Optional[str]
    code_branch: Optional[str]
    process_count: int
    processes: List[ProcessInfo]
    last_check: str

    model_config = ConfigDict(from_attributes=True)


# ==================== 运维操作 ====================

class OperationInfo(BaseModel):
    """运维操作信息"""
    id: str = Field(..., description="操作ID")
    name: str = Field(..., description="操作名称")
    description: str = Field(..., description="操作描述")
    icon: str = Field(..., description="图标")
    confirm_required: bool = Field(..., description="是否需要确认")
    timeout: int = Field(..., description="超时时间秒")


class OperationRequest(BaseModel):
    """运维操作请求"""
    operation: str = Field(..., description="操作类型")
    params: Optional[Dict[str, Any]] = Field(None, description="操作参数")


class OperationResponse(BaseModel):
    """运维操作响应"""
    success: bool
    task_id: str
    message: str
    operation: str
    device_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


class OperationTask(BaseModel):
    """运维任务"""
    task_id: str
    device_id: str
    operation: str
    operator: str
    params: Dict[str, Any]
    status: str  # pending, sending, executing, completed, failed
    progress: int
    created_at: str
    updated_at: str
    completed_at: Optional[str]
    result: Optional[str]
    error: Optional[str]


class OperationResult(BaseModel):
    """运维结果"""
    task_id: str
    device_id: str
    operation: str
    status: str
    progress: int
    result: Optional[str]
    error: Optional[str]
    timestamp: str


# ==================== 设备日志 ====================

class DeviceLogEntry(BaseModel):
    """设备日志条目"""
    timestamp: str
    level: str  # INFO, WARN, ERROR
    source: str
    message: str


class DeviceLogsResponse(BaseModel):
    """设备日志响应"""
    device_id: str
    logs: List[DeviceLogEntry]
    total: int
    page: int
    page_size: int


# ==================== 健康报告 ====================

class DeviceHealthSummary(BaseModel):
    """设备健康摘要"""
    total_devices: int
    online_devices: int
    offline_devices: int
    excellent_count: int
    good_count: int
    warning_count: int
    danger_count: int
    critical_count: int
    avg_health_score: float


class HealthReport(BaseModel):
    """健康报告"""
    summary: DeviceHealthSummary
    devices: List[DeviceOpsStatus]
    generated_at: str


# ==================== 批量操作 ====================

class BatchOperationRequest(BaseModel):
    """批量运维操作请求"""
    device_ids: List[str] = Field(..., description="设备ID列表")
    operation: str = Field(..., description="操作类型")
    params: Optional[Dict[str, Any]] = Field(None, description="操作参数")


class BatchOperationResponse(BaseModel):
    """批量运维操作响应"""
    success: bool
    total: int
    accepted: int
    tasks: List[OperationResponse]
    message: str


# ==================== 设备升级 ====================

class FirmwareVersion(BaseModel):
    """固件版本信息"""
    version: str
    release_date: str
    description: Optional[str] = None
    size: Optional[int] = None
    checksum: Optional[str] = None
    download_url: Optional[str] = None


class DeviceUpgradeRequest(BaseModel):
    """设备升级请求"""
    version: str = Field(..., description="目标版本")
    force: bool = Field(False, description="强制升级")
    backup: bool = Field(True, description="是否备份当前版本")


class DeviceUpgradeResponse(BaseModel):
    """设备升级响应"""
    success: bool
    task_id: str
    device_id: str
    current_version: str
    target_version: str
    message: str
    estimated_time: Optional[int] = None  # 秒
