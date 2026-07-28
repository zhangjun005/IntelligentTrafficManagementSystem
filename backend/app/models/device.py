"""
设备数据模型

用于存储开发板/设备的基本信息、路口绑定关系和RTSP流配置。
"""
from datetime import datetime
from typing import Optional, List
from sqlalchemy import Column, String, Boolean, Integer, DateTime, Float, JSON, Text, Enum, ForeignKey
from sqlalchemy.orm import relationship
import enum

from app.db.base import Base


class DeviceStatus(str, enum.Enum):
    """设备状态枚举"""
    ONLINE = "online"       # 在线
    OFFLINE = "offline"     # 离线
    ERROR = "error"         # 异常
    MAINTENANCE = "maintenance"  # 维护中


class DeviceType(str, enum.Enum):
    """设备类型枚举"""
    TRAFFIC_CONTROLLER = "traffic_controller"  # 交通控制器
    RTSP_GATEWAY = "rtsp_gateway"              # RTSP网关
    HYBRID = "hybrid"                           # 混合型（控制器+RTSP）


class IntersectionRole(str, enum.Enum):
    """路口角色枚举"""
    PRIMARY = "primary"       # 主控
    SECONDARY = "secondary"   # 副控
    BACKUP = "backup"        # 备份


class Device(Base):
    """
    设备表
    
    存储开发板/设备的基本信息，支持一个设备管理多个路口。
    """
    __tablename__ = "devices"

    id = Column(String(50), primary_key=True, index=True, comment="设备唯一ID")
    device_name = Column(String(100), nullable=True, comment="设备名称")
    device_type = Column(String(50), default=DeviceType.HYBRID.value, comment="设备类型")
    
    # 固件信息
    firmware_version = Column(String(50), nullable=True, comment="固件版本")
    hardware_info = Column(JSON, nullable=True, comment="硬件信息")
    
    # 通信配置
    communication_mode = Column(String(20), default="mqtt", comment="通信模式: mqtt/tcp/http")
    mqtt_broker_url = Column(String(200), nullable=True, comment="MQTT Broker地址")
    mqtt_topic_prefix = Column(String(100), nullable=True, comment="MQTT主题前缀")
    tcp_host = Column(String(50), nullable=True, comment="TCP主机地址")
    tcp_port = Column(Integer, nullable=True, comment="TCP端口")
    
    # 网络信息
    ip_address = Column(String(50), nullable=True, comment="IP地址")
    mac_address = Column(String(50), nullable=True, comment="MAC地址")
    signal_strength = Column(Integer, nullable=True, comment="信号强度(dBm)")
    
    # 地理位置
    latitude = Column(Float, nullable=True, comment="纬度")
    longitude = Column(Float, nullable=True, comment="经度")
    address = Column(String(500), nullable=True, comment="地址描述")
    
    # 状态
    status = Column(String(20), default=DeviceStatus.OFFLINE.value, comment="设备状态")
    last_heartbeat = Column(DateTime, nullable=True, comment="最后心跳时间")
    
    # 健康状态
    uptime_seconds = Column(Integer, nullable=True, comment="运行时间(秒)")
    cpu_temp = Column(Float, nullable=True, comment="CPU温度(℃)")
    cpu_usage = Column(Float, nullable=True, comment="CPU使用率(%)")
    memory_usage = Column(Float, nullable=True, comment="内存使用率(%)")
    disk_usage = Column(Float, nullable=True, comment="磁盘使用率(%)")
    power_status = Column(String(20), nullable=True, comment="电源状态")
    
    # 元数据
    extra_info = Column(JSON, nullable=True, comment="额外信息")
    device_metadata = Column(JSON, nullable=True, comment="设备元数据")
    
    # 时间戳
    created_at = Column(DateTime, default=lambda: datetime.utcnow(), comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")
    registered_at = Column(DateTime, nullable=True, comment="注册时间")
    
    # 关系
    managed_intersections = relationship("DeviceIntersection", back_populates="device", cascade="all, delete-orphan")
    rtsp_streams = relationship("DeviceRTSPStream", back_populates="device", cascade="all, delete-orphan")
    communication_logs = relationship("DeviceCommunicationLog", back_populates="device", cascade="all, delete-orphan")
    road_mappings = relationship("DeviceRoadMapping", back_populates="device", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Device(id={self.id}, name={self.device_name}, status={self.status})>"


class DeviceIntersection(Base):
    """
    设备-路口关联表
    
    支持一个设备管理多个路口，每个路口可以有不同的角色。
    """
    __tablename__ = "device_intersections"

    id = Column(String(50), primary_key=True, index=True)
    device_id = Column(String(50), ForeignKey("devices.id"), nullable=False, index=True, comment="设备ID")
    intersection_id = Column(String(50), nullable=False, index=True, comment="路口ID")
    
    # 角色
    role = Column(String(20), default=IntersectionRole.PRIMARY.value, comment="角色: primary/secondary/backup")
    is_primary = Column(Boolean, default=True, comment="是否主控路口")
    
    # 路口信息缓存
    intersection_name = Column(String(100), nullable=True, comment="路口名称")
    
    # 状态
    status = Column(String(20), default="active", comment="绑定状态: active/inactive/suspended")
    bind_time = Column(DateTime, default=datetime.now, comment="绑定时间")
    last_active_time = Column(DateTime, nullable=True, comment="最后活跃时间")
    
    # 信号状态
    signal_status = Column(String(50), nullable=True, comment="当前信号状态")
    camera_online = Column(Boolean, default=True, comment="摄像头是否在线")
    last_detection = Column(DateTime, nullable=True, comment="最后检测时间")
    
    # 额外配置
    extra_config = Column(JSON, nullable=True, comment="路口特定配置")

    created_at = Column(DateTime, default=lambda: datetime.utcnow())
    updated_at = Column(DateTime, default=lambda: datetime.utcnow(), onupdate=lambda: datetime.utcnow())
    
    # 关系
    device = relationship("Device", back_populates="managed_intersections")

    def __repr__(self):
        return f"<DeviceIntersection(device_id={self.device_id}, intersection_id={self.intersection_id}, role={self.role})>"


class DeviceRTSPStream(Base):
    """
    设备RTSP流配置表
    
    存储设备关联的RTSP视频流信息。
    """
    __tablename__ = "device_rtsp_streams"

    id = Column(String(50), primary_key=True, index=True)
    device_id = Column(String(50), ForeignKey("devices.id"), nullable=False, index=True, comment="设备ID")
    
    # 流信息
    stream_id = Column(String(100), nullable=False, index=True, comment="流ID")
    stream_name = Column(String(100), nullable=True, comment="流名称")
    intersection_id = Column(String(50), nullable=True, index=True, comment="关联路口ID")
    position = Column(String(50), nullable=True, comment="摄像头位置/朝向")
    
    # RTSP配置
    rtsp_url = Column(Text, nullable=False, comment="RTSP完整URL")
    resolution = Column(String(20), nullable=True, comment="分辨率")
    fps = Column(Integer, default=25, comment="帧率")
    
    # 服务器端代理配置
    proxy_enabled = Column(Boolean, default=False, comment="是否启用服务器端代理")
    proxy_stream_url = Column(String(500), nullable=True, comment="代理后的流地址")
    buffer_seconds = Column(Integer, default=5, comment="缓冲秒数")
    
    # 状态
    status = Column(String(20), default="inactive", comment="流状态: active/inactive/error/unknown")
    last_frame_time = Column(DateTime, nullable=True, comment="最后收到帧时间")
    error_message = Column(Text, nullable=True, comment="错误信息")
    
    # 统计
    frame_count = Column(Integer, default=0, comment="已接收帧数")
    bytes_received = Column(Integer, default=0, comment="已接收字节数")
    error_count = Column(Integer, default=0, comment="错误次数")
    
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    device = relationship("Device", back_populates="rtsp_streams")

    def __repr__(self):
        return f"<DeviceRTSPStream(stream_id={self.stream_id}, device_id={self.device_id}, status={self.status})>"


class DeviceCommunicationLog(Base):
    """
    设备通信日志表
    
    记录设备与服务器之间的通信日志。
    """
    __tablename__ = "device_communication_logs"

    id = Column(String(50), primary_key=True, index=True)
    device_id = Column(String(50), ForeignKey("devices.id"), nullable=False, index=True, comment="设备ID")
    
    # 通信类型
    log_type = Column(String(30), nullable=False, comment="日志类型: signal/sensor/heartbeat/config/error")
    direction = Column(String(10), nullable=False, comment="方向: uplink/downlink")
    
    # 内容
    command = Column(String(100), nullable=True, comment="命令/事件类型")
    payload = Column(JSON, nullable=True, comment="通信数据")
    result = Column(String(20), nullable=True, comment="结果: success/failed/timeout")
    error_message = Column(Text, nullable=True, comment="错误信息")
    
    # 元数据
    ip_address = Column(String(50), nullable=True, comment="来源IP")
    response_time_ms = Column(Integer, nullable=True, comment="响应时间(毫秒)")
    
    # 时间戳
    timestamp = Column(DateTime, default=datetime.now, index=True, comment="时间戳")
    created_at = Column(DateTime, default=datetime.now)
    
    # 关系
    device = relationship("Device", back_populates="communication_logs")

    def __repr__(self):
        return f"<DeviceCommunicationLog(device_id={self.device_id}, type={self.log_type}, result={self.result})>"


class DeviceRoadMapping(Base):
    """
    设备-道路映射表
    
    建立开发板的道路标识与系统道路ID的对应关系。
    用于解决开发板上报的 per_road 字段与系统道路数据对接的问题。
    """
    __tablename__ = "device_road_mappings"

    id = Column(String(50), primary_key=True, index=True)
    device_id = Column(String(50), ForeignKey("devices.id"), nullable=False, index=True, comment="设备ID")
    intersection_id = Column(String(50), nullable=False, index=True, comment="路口ID")
    road_id = Column(String(50), nullable=False, index=True, comment="系统道路ID")
    
    # 开发板端标识
    device_road_key = Column(String(50), nullable=False, comment="开发板使用的道路标识 (如 R1, N, 北向南)")
    direction = Column(String(20), nullable=True, comment="方向: A→B, B→A, bidirectional")
    
    # 状态
    status = Column(String(20), default="active", comment="映射状态: active/inactive")
    
    # 元数据
    description = Column(String(200), nullable=True, comment="描述")
    extra_config = Column(JSON, nullable=True, comment="额外配置")
    
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # 关系
    device = relationship("Device", back_populates="road_mappings")

    def __repr__(self):
        return f"<DeviceRoadMapping(device={self.device_id}, road={self.road_id}, key={self.device_road_key})>"


class DeviceCommand(Base):
    """
    设备命令表

    存储待设备执行的命令，支持 HTTP 轮询模式。
    状态流转: pending -> executed / expired
    """
    __tablename__ = "device_commands"

    id = Column(String(50), primary_key=True, index=True, comment="命令ID")
    device_id = Column(String(50), nullable=False, index=True, comment="目标设备ID")
    command = Column(String(50), nullable=False, comment="命令类型: restart/adjust_signal/config/...")
    params = Column(JSON, nullable=True, comment="命令参数")
    priority = Column(Integer, default=5, comment="优先级 1-10")
    status = Column(String(20), default="pending", comment="状态: pending/executed/expired/failed")
    result = Column(Text, nullable=True, comment="执行结果")
    error_message = Column(Text, nullable=True, comment="错误信息")
    created_at = Column(DateTime, default=lambda: datetime.utcnow(), comment="创建时间")
    executed_at = Column(DateTime, nullable=True, comment="执行时间")
    expired_at = Column(DateTime, nullable=True, comment="过期时间")
    intersection_id = Column(String(50), nullable=True, index=True, comment="路口ID（冗余，便于按路口查询）")
    source = Column(String(50), nullable=True, comment="命令来源: user/agent/auto_adjust/proactive/manual")

    def __repr__(self):
        return f"<DeviceCommand(id={self.id}, device={self.device_id}, command={self.command}, status={self.status})>"


class LicensePlateRecord(Base):
    """
    车牌记录表

    存储设备检测到的车牌信息。
    """
    __tablename__ = "license_plate_records"

    id = Column(String(50), primary_key=True, index=True, comment="记录ID")
    device_id = Column(String(50), nullable=False, index=True, comment="设备ID")

    # 车牌信息
    plate_number = Column(String(20), nullable=False, index=True, comment="车牌号")
    plate_color = Column(String(10), nullable=True, comment="车牌颜色: 蓝/黄/绿/白")

    # 位置信息
    intersection_id = Column(String(50), nullable=True, index=True, comment="路口ID")
    road_id = Column(String(50), nullable=True, comment="道路ID")
    lane_id = Column(String(50), nullable=True, comment="车道ID")
    direction = Column(String(20), nullable=True, comment="行驶方向")

    # 车辆信息
    vehicle_type = Column(String(20), nullable=True, comment="车辆类型: car/truck/bus/...")
    vehicle_color = Column(String(20), nullable=True, comment="车身颜色")
    vehicle_brand = Column(String(50), nullable=True, comment="车辆品牌")

    # 检测信息
    speed = Column(Float, nullable=True, comment="车速 (km/h)")
    confidence = Column(Float, default=1.0, comment="识别置信度 0-1")

    # 时间戳
    capture_time = Column(DateTime, nullable=False, index=True, comment="抓拍时间")
    created_at = Column(DateTime, default=datetime.now, comment="记录时间")

    # 元数据
    extra_data = Column(JSON, nullable=True, comment="额外数据")

    def __repr__(self):
        return f"<LicensePlateRecord(plate={self.plate_number}, device={self.device_id})>"
