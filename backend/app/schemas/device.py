"""
设备相关 Pydantic 模式

用于 API 请求/响应验证和数据序列化。
"""
from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import AliasChoices, BaseModel, Field, ConfigDict, model_validator
from uuid import UUID


# ==================== 设备基础模式 ====================

class DeviceBase(BaseModel):
    """设备基础模式"""
    device_name: Optional[str] = Field(None, max_length=100, description="设备名称")
    device_type: str = Field("hybrid", description="设备类型: traffic_controller/rtsp_gateway/hybrid")
    firmware_version: Optional[str] = Field(None, max_length=50, description="固件版本")


class DeviceCreate(DeviceBase):
    """创建设备模式"""
    id: str = Field(..., max_length=50, description="设备唯一ID")
    device_name: Optional[str] = Field(None, max_length=100, description="设备名称")
    device_type: str = Field("hybrid", description="设备类型")
    firmware_version: Optional[str] = Field(None, description="固件版本")
    hardware_info: Optional[Dict[str, Any]] = Field(None, description="硬件信息")
    communication_mode: str = Field("mqtt", description="通信模式: mqtt/tcp/http")
    mqtt_broker_url: Optional[str] = Field(None, description="MQTT Broker地址")
    mqtt_topic_prefix: Optional[str] = Field(None, description="MQTT主题前缀")
    ip_address: Optional[str] = Field(None, description="IP地址")
    mac_address: Optional[str] = Field(None, description="MAC地址")
    latitude: Optional[float] = Field(None, description="纬度")
    longitude: Optional[float] = Field(None, description="经度")
    address: Optional[str] = Field(None, description="地址描述")


class DeviceUpdate(BaseModel):
    """更新设备模式"""
    device_name: Optional[str] = Field(None, description="设备名称")
    firmware_version: Optional[str] = Field(None, description="固件版本")
    communication_mode: Optional[str] = Field(None, description="通信模式")
    mqtt_broker_url: Optional[str] = Field(None, description="MQTT Broker地址")
    mqtt_topic_prefix: Optional[str] = Field(None, description="MQTT主题前缀")
    ip_address: Optional[str] = Field(None, description="IP地址")
    latitude: Optional[float] = Field(None, description="纬度")
    longitude: Optional[float] = Field(None, description="经度")
    address: Optional[str] = Field(None, description="地址描述")
    status: Optional[str] = Field(None, description="设备状态")
    extra_info: Optional[Dict[str, Any]] = Field(None, description="额外信息")


class DeviceStatusUpdate(BaseModel):
    """设备状态更新模式（心跳）"""
    uptime_seconds: Optional[int] = Field(None, description="运行时间(秒)")
    cpu_temp: Optional[float] = Field(None, description="CPU温度(℃)")
    cpu_usage: Optional[float] = Field(None, description="CPU使用率(%)")
    memory_usage: Optional[float] = Field(None, description="内存使用率(%)")
    disk_usage: Optional[float] = Field(None, description="磁盘使用率(%)")
    signal_strength: Optional[int] = Field(None, description="信号强度(dBm)")
    power_status: Optional[str] = Field(None, description="电源状态")
    managed_intersections_status: Optional[List[Dict[str, Any]]] = Field(None, description="管理路口状态")


# ==================== 设备关联路口模式 ====================

class DeviceIntersectionBase(BaseModel):
    """设备路口关联基础模式"""
    intersection_id: str = Field(..., description="路口ID")
    role: str = Field("primary", description="角色: primary/secondary/backup")
    intersection_name: Optional[str] = Field(None, description="路口名称")


class DeviceIntersectionCreate(DeviceIntersectionBase):
    """创建设备路口关联模式"""
    device_id: Optional[str] = Field(None, description="设备ID（可选，API路径参数已提供）")


class DeviceIntersectionUpdate(BaseModel):
    """更新设备路口关联模式"""
    role: Optional[str] = Field(None, description="角色")
    intersection_name: Optional[str] = Field(None, description="路口名称")
    status: Optional[str] = Field(None, description="状态")


class DeviceIntersectionResponse(DeviceIntersectionBase):
    """设备路口关联响应模式"""
    id: str
    device_id: str
    is_primary: bool = False
    status: str
    bind_time: Optional[datetime] = None
    last_active_time: Optional[datetime] = None
    signal_status: Optional[str] = None
    camera_online: Optional[bool] = True
    last_detection: Optional[datetime] = None
    extra_config: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ==================== RTSP流模式 ====================

class RTSPStreamBase(BaseModel):
    """RTSP流基础模式"""
    stream_id: str = Field(..., description="流ID")
    stream_name: Optional[str] = Field(None, description="流名称")
    intersection_id: Optional[str] = Field(None, description="关联路口ID")
    position: Optional[str] = Field(None, description="摄像头位置/朝向")
    rtsp_url: str = Field(..., description="RTSP完整URL")
    resolution: Optional[str] = Field(None, description="分辨率")
    fps: int = Field(25, description="帧率")


class RTSPStreamCreate(RTSPStreamBase):
    """创建RTSP流模式"""
    device_id: str = Field(..., description="设备ID")


class RTSPStreamUpdate(BaseModel):
    """更新RTSP流模式"""
    stream_name: Optional[str] = Field(None, description="流名称")
    intersection_id: Optional[str] = Field(None, description="关联路口ID")
    position: Optional[str] = Field(None, description="摄像头位置")
    rtsp_url: Optional[str] = Field(None, description="RTSP URL")
    resolution: Optional[str] = Field(None, description="分辨率")
    fps: Optional[int] = Field(None, description="帧率")
    proxy_enabled: Optional[bool] = Field(None, description="是否启用代理")
    buffer_seconds: Optional[int] = Field(None, description="缓冲秒数")


class RTSPStreamResponse(RTSPStreamBase):
    """RTSP流响应模式"""
    id: str
    device_id: str
    proxy_enabled: bool = False
    proxy_stream_url: Optional[str] = None
    buffer_seconds: int = 5
    status: str = "inactive"
    last_frame_time: Optional[datetime] = None
    error_message: Optional[str] = None
    frame_count: int = 0
    bytes_received: int = 0
    error_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ==================== 设备注册模式 ====================

class ManagedIntersection(BaseModel):
    """管理的路口信息"""
    intersection_id: str = Field(..., description="路口ID")
    intersection_name: Optional[str] = Field(None, description="路口名称")
    role: str = Field("primary", description="角色")


class HardwareInfo(BaseModel):
    """硬件信息"""
    cpu: Optional[str] = Field(None, description="CPU型号")
    memory: Optional[str] = Field(None, description="内存")
    storage: Optional[str] = Field(None, description="存储")


class NetworkInfo(BaseModel):
    """网络信息"""
    ip: Optional[str] = Field(None, description="IP地址")
    mac: Optional[str] = Field(None, description="MAC地址")
    signal_strength: Optional[int] = Field(None, description="信号强度")


class LocationInfo(BaseModel):
    """位置信息"""
    latitude: Optional[float] = Field(None, description="纬度")
    longitude: Optional[float] = Field(None, description="经度")
    address: Optional[str] = Field(None, description="地址")


class DeviceRegisterRequest(BaseModel):
    """设备注册请求
    
    注意：路口绑定由管理界面单独处理，设备不需要上报 managed_intersections。
    设备查询绑定的路口应调用 GET /api/v1/devices/self/intersections
    """
    device_id: str = Field(..., description="设备唯一ID")
    device_name: Optional[str] = Field(None, description="设备名称")
    device_type: str = Field("hybrid", description="设备类型")
    firmware_version: Optional[str] = Field(None, description="固件版本")
    hardware_info: Optional[HardwareInfo] = Field(None, description="硬件信息")
    rtsp_streams: List[RTSPStreamBase] = Field(default_factory=list, description="RTSP流列表")
    network: Optional[NetworkInfo] = Field(None, description="网络信息")
    location: Optional[LocationInfo] = Field(None, description="位置信息")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_id": "DEV_001",
                "device_name": "主控设备01号",
                "device_type": "hybrid",
                "firmware_version": "2.1.0",
                "hardware_info": {
                    "cpu": "ARM Cortex-A7",
                    "memory": "512MB",
                    "storage": "8GB"
                },
                "managed_intersections": [
                    {"intersection_id": "INT_001", "intersection_name": "人民路-解放路十字路口", "role": "primary"},
                    {"intersection_id": "INT_002", "intersection_name": "人民路-建设路T型路口", "role": "secondary"}
                ],
                "rtsp_streams": [
                    {
                        "stream_id": "stream_001",
                        "intersection_id": "INT_001",
                        "rtsp_url": "rtsp://192.168.1.100:554/main",
                        "position": "主摄像头",
                        "resolution": "1920x1080",
                        "fps": 30
                    }
                ],
                "network": {"ip": "192.168.1.100", "mac": "AA:BB:CC:DD:EE:FF", "signal_strength": -55},
                "location": {"latitude": 39.9042, "longitude": 116.4074, "address": "北京市朝阳区XXX路"}
            }
        }
    )


# ==================== 设备心跳模式 ====================

class IntersectionStatus(BaseModel):
    """路口状态"""
    intersection_id: str
    status: str = "normal"
    signal_status: Optional[str] = None
    camera_online: Optional[bool] = True
    last_detection: Optional[datetime] = None


class DeviceHeartbeatRequest(BaseModel):
    """设备心跳请求"""
    device_id: str = Field(..., description="设备ID")
    uptime: Optional[int] = Field(None, description="运行时间(秒)")
    cpu_temp: Optional[float] = Field(None, description="CPU温度(℃)")
    cpu_usage: Optional[float] = Field(None, description="CPU使用率(%)")
    memory_usage: Optional[float] = Field(None, description="内存使用率(%)")
    disk_usage: Optional[float] = Field(None, description="磁盘使用率(%)")
    network_latency: Optional[int] = Field(None, description="网络延迟(ms)")
    signal_strength: Optional[int] = Field(None, description="信号强度(dBm)")
    battery_voltage: Optional[float] = Field(None, description="电池电压(V)")
    power_status: Optional[str] = Field(None, description="电源状态")
    managed_intersections_status: List[IntersectionStatus] = Field(default_factory=list, description="管理路口状态")


# ==================== 设备响应模式 ====================

class DeviceResponse(DeviceBase):
    """设备响应模式"""
    id: str
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    status: str = "offline"
    last_heartbeat: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    registered_at: Optional[datetime] = None
    managed_intersections: List[DeviceIntersectionResponse] = Field(default_factory=list)
    rtsp_streams: List[RTSPStreamResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class DeviceListResponse(BaseModel):
    """设备列表响应"""
    total: int
    online_count: int
    offline_count: int
    error_count: int
    devices: List[DeviceResponse]


# ==================== 车流检测数据模式 ====================

class DetectionData(BaseModel):
    """车流检测数据结构"""
    total_count: int = Field(..., description="检测到的总车流量")
    avg_speed: float = Field(..., description="平均车速 (km/h)", ge=0)
    congestion_level: float = Field(..., description="拥堵等级 (0.0-1.0)", ge=0, le=1)
    vehicle_types: Optional[Dict[str, int]] = Field(
        default=None,
        description="各类型车辆数量: car/truck/bus/motorcycle"
    )
    per_road: Optional[Dict[str, int]] = Field(
        default=None,
        description="按道路统计的车流量"
    )
    data_source: Optional[str] = Field(default="device", description="数据来源标识")
    confidence: Optional[int] = Field(default=100, description="检测置信度 (0-100)", ge=0, le=100)


class SingleDetection(BaseModel):
    """单条检测数据"""
    intersection_id: str = Field(..., description="路口ID")
    camera_id: Optional[str] = Field(None, description="摄像头ID")
    detection_data: DetectionData = Field(..., description="检测数据")
    timestamp: Optional[datetime] = Field(None, description="检测时间戳")


class DeviceFlowUpdateRequest(BaseModel):
    """设备流量上报请求（支持多路口）"""
    device_id: str = Field(..., description="设备ID")
    device_name: Optional[str] = Field(None, description="设备名称")
    managed_intersections: List[str] = Field(default_factory=list, description="设备管理的路口列表")
    rtsp_streams: Optional[List[Dict[str, Any]]] = Field(None, description="视频流信息")
    detections: List[SingleDetection] = Field(..., description="检测数据数组（支持多路口）")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_id": "DEV_001",
                "device_name": "路口1号设备",
                "managed_intersections": ["INT_001", "INT_002"],
                "detections": [
                    {
                        "intersection_id": "INT_001",
                        "camera_id": "cam_001",
                        "detection_data": {
                            "total_count": 150,
                            "avg_speed": 35.5,
                            "congestion_level": 0.65,
                            "vehicle_types": {"car": 120, "truck": 15, "bus": 10, "motorcycle": 5},
                            "per_road": {"R1": 50, "R2": 60, "R3": 25, "R4": 15}
                        },
                        "timestamp": "2026-04-07T10:30:00+08:00"
                    }
                ]
            }
        }
    )


# ==================== 设备通信日志模式 ====================

class DeviceCommunicationLogResponse(BaseModel):
    """设备通信日志响应"""
    id: str
    device_id: str
    log_type: str
    direction: str
    command: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None
    result: Optional[str] = None
    error_message: Optional[str] = None
    ip_address: Optional[str] = None
    response_time_ms: Optional[int] = None
    timestamp: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ==================== 设备控制模式 ====================

class DeviceControlCommand(BaseModel):
    """设备控制命令"""
    command: Literal["restart", "reset", "upgrade", "config_update", "reboot", "sync_time", "pull_code"] = Field(
        ...,
        description="控制命令: restart/reset/upgrade/config_update/reboot/sync_time/pull_code"
    )
    target: str = Field("all", description="目标: all/device_id/specific")
    reason: Optional[str] = Field(None, description="原因")
    config_data: Optional[Dict[str, Any]] = Field(None, description="配置数据")
    timestamp: Optional[datetime] = Field(None, description="时间戳")


class DeviceControlResponse(BaseModel):
    """设备控制响应"""
    success: bool
    device_id: str
    command: str
    message: str
    timestamp: datetime = Field(default_factory=datetime.now)


# ==================== OTA升级模式 ====================

class OTAUpdateRequest(BaseModel):
    """OTA升级请求"""
    device_id: str = Field(..., description="设备ID")
    firmware_url: str = Field(..., description="固件下载地址")
    firmware_version: str = Field(
        ...,
        validation_alias=AliasChoices("firmware_version", "target_version"),
        description="目标版本",
    )
    checksum: str = Field(
        ...,
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-fA-F]{64}$",
        validation_alias=AliasChoices("checksum", "sha256"),
        description="固件SHA256",
    )
    description: Optional[str] = Field(None, max_length=500, description="升级说明")
    force_update: bool = Field(False, description="强制更新")


class OTAUpdateResponse(BaseModel):
    """OTA升级响应"""
    success: bool
    device_id: str
    task_id: str
    message: str
    estimated_time_seconds: Optional[int] = None


# ==================== 设备道路映射模式 ====================

class DeviceRoadMappingBase(BaseModel):
    """设备道路映射基础模式"""
    intersection_id: str = Field(..., description="路口ID")
    road_id: str = Field(..., description="系统道路ID")
    device_road_key: str = Field(..., description="开发板使用的道路标识 (如 R1, N, 北向南)")
    direction: Optional[str] = Field(None, description="方向: A→B, B→A, bidirectional")
    description: Optional[str] = Field(None, description="描述")
    extra_config: Optional[Dict[str, Any]] = Field(None, description="额外配置")


class DeviceRoadMappingCreate(DeviceRoadMappingBase):
    """创建设备道路映射模式"""
    device_id: str = Field(..., description="设备ID")


class DeviceRoadMappingUpdate(BaseModel):
    """更新设备道路映射模式"""
    device_road_key: Optional[str] = Field(None, description="开发板道路标识")
    direction: Optional[str] = Field(None, description="方向")
    status: Optional[str] = Field(None, description="状态")
    description: Optional[str] = Field(None, description="描述")
    extra_config: Optional[Dict[str, Any]] = Field(None, description="额外配置")


class DeviceRoadMappingResponse(DeviceRoadMappingBase):
    """设备道路映射响应模式"""
    id: str
    device_id: str
    status: str = "active"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ==================== 设备命令模式 (HTTP轮询) ====================

DeviceCommandStatus = Literal["pending", "acked", "executed", "failed", "expired", "cancelled"]
DeviceCommandAckStatus = Literal["acked", "executed", "failed"]
DeviceCommandType = Literal[
    "adjust_signal",
    "clear_signal",
    "get_status",
    "check_process",
    "check_network",
    "view_log",
    "clear_cache",
    "restart",
    "restart_process",
    "reset",
    "upgrade",
    "config_update",
    "reboot",
    "sync_time",
    "pull_code",
    "text_to_speech",
    "start_voice_dialogue",
    "pause_voice_dialogue",
    "resume_voice_dialogue",
    "stop_voice_dialogue",
    "list_project_tree",
    "read_project_file",
    "start_detection",
    "stop_detection",
    "demo_incident_detection",
]


class DeviceCommandCreate(BaseModel):
    """创建设备命令模式（内部使用，由系统调用）"""
    device_id: str = Field(..., description="目标设备ID")
    command: DeviceCommandType = Field(
        ...,
        min_length=1,
        max_length=50,
        description="命令类型"
    )
    params: Optional[Dict[str, Any]] = Field(default_factory=dict, description="命令参数")
    priority: int = Field(5, ge=1, le=10, description="优先级 1-10")
    expired_seconds: int = Field(300, ge=30, le=3600, description="过期时间（秒），默认5分钟；最小30秒需前端 el-input-number :min=30 同步")


class DeviceProjectTreeCommandRequest(BaseModel):
    """创建设备项目结构查询命令请求"""
    session_id: str = Field(..., min_length=1, max_length=100, description="代码浏览会话ID")
    root: str = Field("repo", min_length=1, max_length=50, description="项目根目录标识")
    max_depth: int = Field(4, ge=1, le=6, description="最大扫描深度")
    max_entries: int = Field(500, ge=1, le=1000, description="最大返回条目数")
    include_hidden: bool = Field(False, description="是否包含隐藏文件")
    include_file_sizes: bool = Field(True, description="是否返回文件大小")
    allowed_extensions: List[str] = Field(
        default_factory=lambda: [".py", ".js", ".ts", ".json", ".yaml", ".yml", ".sh", ".c", ".cpp", ".h", ".md"],
        description="允许展示的文件后缀列表"
    )
    priority: int = Field(5, ge=1, le=10, description="优先级 1-10")
    expired_seconds: int = Field(300, ge=30, le=3600, description="过期时间（秒）")


class DeviceProjectFileCommandRequest(BaseModel):
    """创建设备文件读取命令请求"""
    session_id: str = Field(..., min_length=1, max_length=100, description="代码浏览会话ID")
    root: str = Field("repo", min_length=1, max_length=50, description="项目根目录标识")
    path: str = Field(..., min_length=1, max_length=500, description="相对根目录的文件路径")
    start_line: int = Field(1, ge=1, description="起始行号")
    limit_lines: int = Field(200, ge=1, le=200, description="最大返回行数")
    max_bytes: int = Field(16384, ge=256, le=32768, description="最大返回字节数")
    encoding: str = Field("utf-8", min_length=1, max_length=30, description="文件编码")
    priority: int = Field(5, ge=1, le=10, description="优先级 1-10")
    expired_seconds: int = Field(300, ge=30, le=3600, description="过期时间（秒）")


class DeviceCommandResponse(BaseModel):
    """设备命令响应模式"""
    id: str = Field(..., description="命令ID")
    device_id: str = Field(..., description="设备ID")
    command: str = Field(..., description="命令类型")
    params: Optional[Dict[str, Any]] = Field(default_factory=dict, description="命令参数")
    priority: int = Field(..., description="优先级")
    status: DeviceCommandStatus = Field(..., description="状态: pending/acked/executed/failed/expired/cancelled")
    created_at: Optional[datetime] = Field(None, description="创建时间")
    executed_at: Optional[datetime] = Field(None, description="确认/执行时间")
    expired_at: Optional[datetime] = Field(None, description="过期时间")

    model_config = ConfigDict(from_attributes=True)


class DeviceCommandAckRequest(BaseModel):
    """命令确认请求模式"""
    status: DeviceCommandAckStatus = Field(..., description="执行状态: acked/executed/failed")
    result: Optional[Dict[str, Any]] = Field(None, description="执行结果")
    error_message: Optional[str] = Field(None, max_length=1000, description="错误信息")

    @model_validator(mode="after")
    def validate_status_payload(self):
        if self.status == "failed" and not self.error_message:
            raise ValueError("failed 状态必须提供 error_message")
        if self.status in {"acked", "executed"} and self.error_message:
            raise ValueError("acked/executed 状态不应提供 error_message")
        return self


class DevicePollResponse(BaseModel):
    """设备轮询响应模式"""
    device_id: str = Field(..., description="设备ID")
    commands: List[DeviceCommandResponse] = Field(default_factory=list, description="待执行命令列表")
    count: int = Field(0, description="命令数量")


# ==================== 车牌上传模式 ====================

class PlateImageData(BaseModel):
    """车牌抓拍图片（可选）

    设备每条车牌可以携带一张抓拍图：
    - base64 必填，支持 "data:image/...;base64,XXX" 这种带前缀的格式
    - file_name 可缺省，缺省时用 plate_<record_id 前 8 位>.jpg
    - camera_id / capture_time 与图片元数据对齐
    """
    base64: str = Field(..., description="图片 base64；支持 data:image/...;base64,XXX 形式")
    file_name: Optional[str] = Field(None, description="原始文件名；缺省由服务端生成")
    camera_id: Optional[str] = Field(None, description="摄像头 ID")
    capture_time: Optional[datetime] = Field(None, description="抓拍时间")


class SinglePlateData(BaseModel):
    """单条车牌数据"""
    plate_number: str = Field(..., description="车牌号", min_length=5, max_length=20)
    plate_color: Optional[str] = Field(None, description="车牌颜色: 蓝/黄/绿/白")
    intersection_id: Optional[str] = Field(None, description="路口ID")
    road_id: Optional[str] = Field(None, description="道路ID")
    lane_id: Optional[str] = Field(None, description="车道ID")
    direction: Optional[str] = Field(None, description="行驶方向")
    vehicle_type: Optional[str] = Field(None, description="车辆类型")
    vehicle_color: Optional[str] = Field(None, description="车身颜色")
    vehicle_brand: Optional[str] = Field(None, description="车辆品牌")
    speed: Optional[float] = Field(None, description="车速 (km/h)")
    confidence: Optional[float] = Field(None, ge=0, le=1, description="识别置信度")
    capture_time: Optional[datetime] = Field(None, description="抓拍时间")
    camera_id: Optional[str] = Field(None, description="摄像头ID")
    extra_data: Optional[Dict[str, Any]] = Field(None, description="额外数据")
    # === 新增：可选车牌抓拍图 ===
    image: Optional[PlateImageData] = Field(
        None,
        description="可选抓拍图；存在则保存到 plate_images 并写回 passage.image_id / image_url",
    )
    vehicle_image: Optional[PlateImageData] = Field(None, description="车辆裁图")
    plate_image: Optional[PlateImageData] = Field(None, description="车牌裁图")


class PlateUploadRequest(BaseModel):
    """车牌上传请求"""
    device_id: str = Field(..., description="设备ID")
    plates: List[SinglePlateData] = Field(..., description="车牌数据列表")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_id": "DEV_001",
                "plates": [
                    {
                        "plate_number": "京A12345",
                        "plate_color": "蓝",
                        "intersection_id": "INT_001",
                        "direction": "北向南",
                        "speed": 45.5,
                        "capture_time": "2026-06-02T10:00:00+08:00"
                    },
                    {
                        "plate_number": "京B67890",
                        "plate_color": "黄",
                        "intersection_id": "INT_001",
                        "direction": "南向北",
                        "vehicle_type": "truck",
                        "capture_time": "2026-06-02T10:00:01+08:00"
                    }
                ]
            }
        }
    )
