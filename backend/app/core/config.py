"""
核心配置管理
"""
import secrets
from typing import List, Optional, Union

from pydantic import AnyHttpUrl, ConfigDict, field_validator, ValidationInfo
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    应用配置类
    """
    # 项目基本信息
    PROJECT_NAME: str = "智能交通管理系统"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # 服务器配置
    SERVER_NAME: str = "traffic-management"
    SERVER_HOST: AnyHttpUrl = "http://localhost"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 days

    # CORS配置
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8080",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
    ]

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(
        cls, v: Union[str, List[str]]
    ) -> Union[List[str], str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    # 数据库配置
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_USER: str = "traffic_user"
    POSTGRES_PASSWORD: str = "traffic_pass"
    POSTGRES_DB: str = "traffic_db"
    POSTGRES_PORT: str = "5432"
    DATABASE_URI: Optional[str] = None

    @field_validator("DATABASE_URI", mode="before")
    @classmethod
    def assemble_db_connection(cls, v: Optional[str], info: ValidationInfo) -> str:
        if isinstance(v, str):
            return v
        return (
            f"postgresql+asyncpg://{info.data.get('POSTGRES_USER')}:"
            f"{info.data.get('POSTGRES_PASSWORD')}@"
            f"{info.data.get('POSTGRES_SERVER')}:"
            f"{info.data.get('POSTGRES_PORT')}/"
            f"{info.data.get('POSTGRES_DB')}"
        )

    # Redis配置
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    REDIS_DB: int = 0
    REDIS_URI: Optional[str] = None

    @field_validator("REDIS_URI", mode="before")
    @classmethod
    def assemble_redis_connection(cls, v: Optional[str], info: ValidationInfo) -> str:
        if isinstance(v, str):
            return v
        password = info.data.get("REDIS_PASSWORD")
        auth = f":{password}@" if password else ""
        return (
            f"redis://{auth}{info.data.get('REDIS_HOST')}:"
            f"{info.data.get('REDIS_PORT')}/{info.data.get('REDIS_DB')}"
        )

    # 文件上传配置
    UPLOAD_DIR: str = "./uploads"
    VIDEO_DIR: str = "./videos"
    MAX_UPLOAD_SIZE: int = 100 * 1024 * 1024  # 100MB

    # 视频流配置
    RTSP_TIMEOUT: int = 30
    WEBSOCKET_TIMEOUT: int = 60
    RTSP_HLS_DIR: str = "/tmp/hls_streams"  # HLS 流文件存储目录
    HLS_IDLE_TIMEOUT: int = 300  # HLS 空闲超时时间（秒）
    MEDIAMTX_WEBRTC_BASE_URL: str = "/webrtc"
    MEDIAMTX_HLS_BASE_URL: str = "/live-hls"
    MEDIAMTX_RTSP_BASE_URL: str = "rtsp://127.0.0.1:9000"
    MEDIAMTX_WEBRTC_PREFERRED: bool = True

    # 车流监测配置
    TRAFFIC_PREDICTION_WINDOW: int = 10  # 预测历史窗口大小
    CONGESTION_THRESHOLD_HIGH: float = 0.7
    CONGESTION_THRESHOLD_LOW: float = 0.3
    # 拥堵等级阈值 (2026-07-20 constants 迁移新增) - 业务代码应通过 settings 读取
    CONGESTION_THRESHOLD_HEAVY: float = 0.50      # 重度拥堵起点
    CONGESTION_THRESHOLD_BLOCKED: float = 0.70    # 严重拥堵（红警）
    CONGESTION_THRESHOLD_LOW_SPEED_KMH: float = 15.0
    # 车流上下限 (constants 迁移新增)
    MAX_FLOW_PER_INTERVAL: int = 500      # 5min 窗口上限
    MIN_FLOW_PER_INTERVAL: int = 5
    DEFAULT_FLOW_FALLBACK: int = 50       # 未知时段兜底
    AGGREGATION_WINDOW_MINUTES: int = 5
    DEFAULT_AVG_SPEED_FALLBACK: float = 45.0

    # 缓存参数 (阶段 4 修复 - 2026-07-21)
    CACHE_FLUSH_INTERVAL: int = 300
    CACHE_IDLE_TIMEOUT: int = 600
    CACHE_MAX_QUEUE_SIZE: int = 10000
    CACHE_BATCH_SIZE: int = 100
    CACHE_CLEANUP_INTERVAL: int = 60

    # LLM (Sophnet) 配置
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.sophnet.com/v1"
    LLM_MODEL: str = "Qwen3.5-27B"                              # 使用 Qwen3 模型
    LLM_MAX_TOKENS: int = 2048
    LLM_TEMPERATURE: float = 0.7
    LLM_ENABLED: bool = True                                  # LLM 功能开关

    # 边缘 LLM 配置
    EDGE_LLM_ENABLED: bool = False
    EDGE_LLM_MODEL: str = "qwen2.5-0.5b-instruct-q4_0.gguf"
    EDGE_LLM_DEVICE_ID: str = "BM1684_001"
    EDGE_LLM_TIMEOUT: float = 12.0
    EDGE_LLM_MAX_TOKENS: int = 256

    # 语音合成配置
    TTS_ENABLED: bool = True
    TTS_API_KEY: str = ""
    TTS_BASE_URL: str = "https://www.sophnet.com"
    TTS_PROJECT_ID: str = "ltMMPqpQq3N6LrSCY815O"
    TTS_EASYLLM_ID: str = "2hBXsqESFaCZvo7a2eG09M"
    TTS_MODEL: str = "cosyvoice-v2"
    TTS_VOICE: str = "longjiqi"
    TTS_TIMEOUT: float = 60.0
    TTS_MAX_TEXT_LENGTH: int = 1000

    # 视觉分析配置
    VISION_ENABLED: bool = True
    VISION_MODEL: str = "qwen3-vl-plus"
    VISION_TIMEOUT: float = 90.0
    VISION_MAX_IMAGE_SIZE: int = 8 * 1024 * 1024

    # MQTT 配置（已废弃 2026-07-20: MQTT 链路不再使用，设备通信改用 HTTP 轮询）
    # 保留字段定义以兼容旧 import，详见 docs/MQTT_CLEANUP_PLAN_20260720.md
    MQTT_BROKER_URL: str = ""  # 原: "mqtt://emqx:1883"

    # 设备通信模式: http | simulated （mqtt 模式已废弃）
    DEVICE_COMMUNICATION_MODE: str = "http"  # 原: "mqtt"
    DEVICE_OFFLINE_TIMEOUT_SECONDS: int = 90

    # 视频流 / RTSP (2026-07-20 os.getenv 迁移新增)
    RTSP_HTTP_PORT: int = 9527
    RTSP_WS_PORT: int = 9999
    RTSP_HLS_PORT: int = 8888
    RTSP_BUFFER_FRAMES: int = 90
    RTSP_MAX_BUFFER_BYTES: int = 100 * 1024 * 1024
    RTSP_PROBE_TIMEOUT: int = 5

    # 静态视频 / HLS 目录 (2026-07-20 os.getenv 迁移新增)
    STATIC_VIDEO_DIR: str = "/app/static_videos"
    # 注: HLS 目录通过 RTSP_HLS_DIR (line 93) 复用

    # SC171 默认设备 (2026-07-20 os.getenv 迁移新增)
    SC171_CONTROL_DEVICE_ID: str = "FIBO_SC171"
    SC171_CONTROL_INTERSECTION_ID: str = "I1776002687496"

    # 调度器时区 (2026-07-20)
    SCHEDULER_TIMEZONE: str = "Asia/Shanghai"

    # Agent 默认值 (2026-07-20 stage 2.B constants 迁移新增)
    AGENT_MAX_STEPS: int = 10
    AGENT_TIMEOUT_SECONDS: int = 120
    AGENT_RETRY_COUNT: int = 3
    AGENT_TEMPERATURE: float = 0.7
    AGENT_MAX_TOKENS: int = 2048

    # 信号控制 (2026-07-20 stage 2.B constants 迁移新增)
    # 注: SignalDirection / AdjustSignal 枚举保留在 schemas/signal_control.py (Pydantic Field 依赖)
    #     settings 仅存数值兜底，IntEnum 实例仍走 schemas
    SIGNAL_DIRECTION_EAST: int = 0
    SIGNAL_DIRECTION_WEST: int = 1
    SIGNAL_DIRECTION_SOUTH: int = 2
    SIGNAL_DIRECTION_NORTH: int = 3
    ADJUST_SIGNAL_KEEP: int = 0

    # 设备通信模式集合 (2026-07-20 stage 2.B)
    # 注: 实际模式通过 env DEVICE_COMMUNICATION_MODE 覆盖，默认 http
    DEVICE_COMMUNICATION_MODES: tuple = ("http", "simulated")  # mqtt 已废弃
    DEVICE_DEFAULT_MODE: str = "http"

    # 告警通知渠道 (2026-07-21)
    # 未配置则仅记录日志，不实际发送
    ALERT_WEBHOOK_URL: str = ""
    ALERT_WEBHOOK_SECRET: str = ""
    ALERT_EMAIL_ENABLED: bool = False
    ALERT_EMAIL_SMTP_HOST: str = "localhost"
    ALERT_EMAIL_SMTP_PORT: int = 587
    ALERT_EMAIL_FROM: str = ""
    ALERT_EMAIL_TO: str = ""  # 逗号分隔

    model_config = ConfigDict(env_file=".env", case_sensitive=True, extra="ignore")


# 创建全局配置实例
settings = Settings()
