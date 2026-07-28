# 智能交通管理系统 - 服务层详解

**文档版本**: 1.0  
**更新日期**: 2026-07-24

---

## 一、服务层概述

服务层位于API层和数据层之间，负责处理核心业务逻辑。

```
API层 (endpoints)
     │
     ▼
服务层 (services/)
     │
     ▼
数据层 (models + cache)
```

---

## 二、服务目录结构

```
app/services/
├── cache.py                  # 通用缓存管理
├── cache_system.py           # 缓存系统
├── config_cache.py           # 配置缓存
├── flow_buffer.py            # 流量数据缓冲
├── flow_data_gap_filler.py   # 流量数据补全
├── traffic_cache.py          # 车流缓存
├── prediction_scheduler.py   # 预测调度器
├── prediction.py             # 预测接口
├── prediction_hybrid.py      # 混合预测算法
├── signal_decision.py       # 信号决策
├── simulator.py             # 仿真器
├── rtsp_proxy.py            # RTSP代理
├── device_communication.py   # 设备通信
├── device_command_service.py # 设备命令服务
├── device_command_registry.py # 命令注册表
├── device_ops.py            # 设备运维
├── alert_notification.py    # 告警通知
├── road_congestion_calculator.py # 道路拥堵计算
├── command_system.py         # 命令系统
├── mqtt_gateway.py          # MQTT网关 (已废弃)
├── mediamtx_service.py      # MediaMTX服务
├── speech_service.py         # 语音合成
├── transcription_service.py  # 语音转写
├── vision_service.py         # 视觉分析
├── llm_service.py           # LLM服务
├── agent/                   # Agent服务目录
│   ├── __init__.py
│   ├── agent_executor.py    # Agent执行器
│   ├── agent_scheduler.py   # Agent调度器
│   └── ...
└── edge/                    # 边缘服务目录
```

---

## 三、核心服务详解

### 3.1 预测调度器 (prediction_scheduler.py)

**文件**: `app/services/prediction_scheduler.py`

**职责**: 定时触发车流预测任务

```python
class PredictionScheduler:
    """预测任务调度器"""
    
    async def start() -> None:
        """启动调度器，注册定时任务"""
        
    async def stop() -> None:
        """停止调度器"""
        
    async def trigger_prediction(intersection_id: str) -> Prediction:
        """手动触发单个路口预测"""
        
    async def batch_predict(intersection_ids: List[str]) -> List[Prediction]:
        """批量预测"""
```

**定时任务**:
- 小周期: 每15分钟执行一次
- 中周期: 每小时执行一次
- 大周期: 每天执行一次

---

### 3.2 混合预测服务 (prediction_hybrid.py)

**文件**: `app/services/prediction_hybrid.py`

**职责**: 实现混合预测算法，结合统计预测和机器学习

```python
class HybridPredictionService:
    """混合预测服务
    
    结合以下方法:
    1. 历史统计: 基于同时段历史数据统计
    2. 趋势分析: 分析近期趋势
    3. 机器学习: HistGradientBoostingRegressor
    """
    
    async def predict(
        self,
        intersection_id: str,
        horizon: int = 15,
        method: str = "hybrid"
    ) -> Prediction:
        """预测指定路口的未来流量
        
        Args:
            intersection_id: 路口ID
            horizon: 预测时长(分钟)
            method: 预测方法 (hybrid/statistical/ml)
            
        Returns:
            Prediction: 预测结果
        """
        
    async def batch_predict(
        self,
        intersection_ids: List[str],
        horizon: int = 15
    ) -> List[Prediction]:
        """批量预测多个路口"""
        
    def _statistical_predict(self, intersection_id: str, horizon: int) -> Prediction:
        """统计预测 - 基于历史同时段数据"""
        
    def _ml_predict(self, intersection_id: str, horizon: int) -> Prediction:
        """机器学习预测 - 使用HistGradientBoostingRegressor"""
        
    def _hybrid_predict(self, intersection_id: str, horizon: int) -> Prediction:
        """混合预测 - 加权组合"""
```

**配置参数**:
```python
TRAFFIC_PREDICTION_WINDOW = 10  # 预测历史窗口大小
CONGESTION_THRESHOLD_HIGH = 0.7
CONGESTION_THRESHOLD_LOW = 0.3
```

---

### 3.3 信号决策服务 (signal_decision.py)

**文件**: `app/services/signal_decision.py`

**职责**: 根据交通状况自动调整信号灯

```python
class SignalDecisionService:
    """信号灯决策服务"""
    
    async def calculate_signal_plan(
        self,
        intersection_id: str,
        current_flow: Dict[str, FlowData]
    ) -> SignalPlan:
        """计算信号配时方案
        
        Args:
            intersection_id: 路口ID
            current_flow: 各方向当前流量
            
        Returns:
            SignalPlan: 信号配时方案
        """
        
    async def adjust_signal(
        self,
        intersection_id: str,
        direction: str,
        duration: int,
        reason: str = "manual"
    ) -> bool:
        """手动调整信号灯
        
        Args:
            direction: 方向 (east/west/south/north)
            duration: 调整时长(秒)
            reason: 调整原因
        """
        
    async def handle_emergency(
        self,
        vehicle_type: str,
        intersection_id: str,
        direction: str
    ) -> bool:
        """处理特种车辆优先通行"""
        
    def _calculate_green_time(
        self,
        flow: int,
        capacity: int
    ) -> int:
        """根据流量计算绿灯时间"""
```

**信号方向枚举**:
```python
class SignalDirection(IntEnum):
    EAST = 0
    WEST = 1
    SOUTH = 2
    NORTH = 3

class AdjustSignal(IntEnum):
    KEEP = 0      # 保持当前
    INCREASE = 1  # 增加时间
    DECREASE = 2  # 减少时间
```

---

### 3.4 RTSP代理服务 (rtsp_proxy.py)

**文件**: `app/services/rtsp_proxy.py`

**职责**: 管理RTSP视频流拉取和转换

```python
class RTSPProxyService:
    """RTSP流代理服务"""
    
    async def pull_stream(
        self,
        camera_id: str,
        rtsp_url: str,
        auto_restart: bool = True
    ) -> StreamInfo:
        """拉取RTSP流
        
        Args:
            camera_id: 摄像头ID
            rtsp_url: RTSP流地址
            auto_restart: 是否自动重启
            
        Returns:
            StreamInfo: 流信息
        """
        
    async def get_hls_url(self, stream_id: str) -> str:
        """获取HLS播放地址"""
        
    async def get_ws_url(self, stream_id: str) -> str:
        """获取WebSocket地址"""
        
    async def stop_stream(self, stream_id: str) -> bool:
        """停止流"""
        
    async def get_stream_status(self, stream_id: str) -> StreamStatus:
        """获取流状态"""
```

**流媒体处理流程**:
```
RTSP源 ──► ffmpeg ──► HLS切片 ──► /hls/{stream_id}/
                     ──► WebSocket帧 ──► 前端
```

---

### 3.5 设备通信服务 (device_communication.py)

**文件**: `app/services/device_communication.py`

**职责**: 设备HTTP通信（MQTT已废弃）

```python
class DeviceCommunicationService:
    """设备HTTP通信服务
    
    注意: MQTT模式已于2026-07-20废弃，改用HTTP轮询模式
    """
    
    async def send_command(
        self,
        device_id: str,
        command: str,
        params: Dict = None,
        priority: int = 5
    ) -> bool:
        """向设备发送命令
        
        Args:
            device_id: 设备ID
            command: 命令名称
            params: 命令参数
            priority: 优先级
        """
        
    async def pull_commands(self, device_id: str) -> List[Command]:
        """设备拉取待执行命令"""
        
    async def receive_ack(
        self,
        command_id: str,
        status: str,
        result: Dict = None
    ) -> bool:
        """接收设备命令回执"""
```

---

### 3.6 流量缓存服务 (traffic_cache.py)

**文件**: `app/services/traffic_cache.py`

**职责**: 管理车流数据的Redis缓存

```python
class TrafficCache:
    """车流数据缓存"""
    
    async def get_flow_list(
        self,
        intersection_id: str = None,
        camera_id: str = None,
        skip: int = 0,
        limit: int = 100
    ) -> Optional[Dict]:
        """获取流量列表缓存"""
        
    async def set_flow_list(
        self,
        data: List[Dict],
        intersection_id: str = None,
        camera_id: str = None,
        skip: int = 0,
        limit: int = 100
    ) -> None:
        """设置流量列表缓存"""
        
    async def invalidate(intersection_id: str) -> None:
        """失效指定路口缓存"""
```

---

### 3.7 流量数据补全 (flow_data_gap_filler.py)

**文件**: `app/services/flow_data_gap_filler.py`

**职责**: 自动补全缺失的车流数据时间窗口

```python
class FlowDataGapFiller:
    """流量数据Gap补全服务"""
    
    async def fill_gaps(
        self,
        intersection_id: str,
        start: datetime,
        end: datetime
    ) -> List[FlowData]:
        """补全指定时间范围内的缺失数据
        
        补全策略:
        1. 查找缺失的5分钟时间窗口
        2. 使用同时段历史平均值填充
        3. 如果无历史数据，使用默认兜底值
        """
        
    def _interpolate(self, before: FlowData, after: FlowData) -> FlowData:
        """线性插值"""
        
    def _get_historical_avg(
        self,
        intersection_id: str,
        hour: int,
        minute: int
    ) -> FlowData:
        """获取同时段历史平均值"""
```

**兜底配置**:
```python
DEFAULT_FLOW_FALLBACK = 50       # 未知时段流量兜底
DEFAULT_AVG_SPEED_FALLBACK = 45.0  # 速度兜底
```

---

### 3.8 仿真器服务 (simulator.py)

**文件**: `app/services/simulator.py`

**职责**: 模拟车流数据和设备行为

```python
class SimulatorService:
    """交通仿真器服务"""
    
    async def start(self, config_id: str) -> bool:
        """启动仿真器"""
        
    async def stop(self, config_id: str) -> bool:
        """停止仿真器"""
        
    async def get_status(self, config_id: str) -> SimulatorStatus:
        """获取仿真器状态"""
        
    async def update_config(self, config_id: str, config: Dict) -> bool:
        """更新仿真配置"""
```

---

### 3.9 命令系统 (command_system.py)

**文件**: `app/services/command_system.py`

**职责**: 统一的命令管理

```python
class CommandSystem:
    """命令系统"""
    
    async def create_command(
        self,
        device_id: str,
        command: str,
        params: Dict = None,
        priority: int = 5,
        expired_seconds: int = 300
    ) -> Command:
        """创建命令"""
        
    async def get_pending_commands(self, device_id: str) -> List[Command]:
        """获取待执行命令"""
        
    async def acknowledge_command(
        self,
        command_id: str,
        status: str,
        result: Dict = None
    ) -> bool:
        """命令回执"""
        
    async def cancel_command(self, command_id: str) -> bool:
        """取消命令"""
```

---

### 3.10 缓存管理 (cache.py)

**文件**: `app/services/cache.py`

**职责**: 通用缓存管理

```python
class CacheManager:
    """缓存管理器"""
    
    @staticmethod
    def get_instance() -> "CacheManager":
        """获取单例"""
        
    async def get(self, key: str) -> Optional[str]:
        """获取缓存"""
        
    async def set(
        self,
        key: str,
        value: str,
        ttl: int = None
    ) -> bool:
        """设置缓存"""
        
    async def delete(self, key: str) -> bool:
        """删除缓存"""
        
    async def clear_pattern(self, pattern: str) -> int:
        """按模式清除缓存"""
        
    async def start(self) -> None:
        """启动缓存系统"""
```

**缓存配置**:
```python
CACHE_FLUSH_INTERVAL = 300      # 刷新间隔(秒)
CACHE_IDLE_TIMEOUT = 600        # 空闲超时(秒)
CACHE_MAX_QUEUE_SIZE = 10000    # 最大队列
CACHE_BATCH_SIZE = 100          # 批量大小
CACHE_CLEANUP_INTERVAL = 60     # 清理间隔(秒)
```

---

### 3.11 告警通知 (alert_notification.py)

**文件**: `app/services/alert_notification.py`

**职责**: 发送告警通知

```python
class AlertNotification:
    """告警通知服务"""
    
    async def send(
        self,
        level: str,  # info/warning/error/critical
        title: str,
        message: str,
        data: Dict = None
    ) -> bool:
        """发送告警通知
        
        支持渠道:
        - Webhook
        - Email
        - 日志
        """
        
    async def send_heartbeat_alert(self, device_id: str) -> bool:
        """发送设备心跳告警"""
        
    async def send_congestion_alert(
        self,
        intersection_id: str,
        level: float
    ) -> bool:
        """发送拥堵告警"""
```

---

### 3.12 LLM服务 (llm_service.py)

**文件**: `app/services/llm_service.py`

**职责**: 调用LLM进行自然语言处理

```python
class LLMService:
    """LLM服务"""
    
    async def chat(
        self,
        messages: List[Dict],
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 2048
    ) -> str:
        """发送对话请求
        
        Args:
            messages: 消息列表 [{"role": "user", "content": "..."}]
            model: 模型名称
            temperature: 温度参数
            max_tokens: 最大token数
            
        Returns:
            str: LLM回复内容
        """
        
    async def analyze_traffic(
        self,
        intersection_id: str,
        hours: int = 24
    ) -> str:
        """分析交通状况"""
```

**配置**:
```python
LLM_BASE_URL = "https://api.sophnet.com/v1"
LLM_MODEL = "Qwen3.5-27B"
LLM_MAX_TOKENS = 2048
LLM_TEMPERATURE = 0.7
```

---

### 3.13 道路拥堵计算 (road_congestion_calculator.py)

**文件**: `app/services/road_congestion_calculator.py`

**职责**: 计算道路拥堵等级

```python
class RoadCongestionCalculator:
    """道路拥堵计算器"""
    
    def calculate_congestion(
        self,
        flow: int,
        capacity: int,
        avg_speed: float = None,
        density: float = None
    ) -> float:
        """计算拥堵指数
        
        Args:
            flow: 当前流量 (veh/5min)
            capacity: 道路容量 (veh/5min)
            avg_speed: 平均速度 (km/h)
            density: 密度 (veh/km)
            
        Returns:
            float: 拥堵指数 [0, 1]
        """
        
    def get_congestion_level(self, congestion: float) -> str:
        """获取拥堵等级描述
        
        0.0 - 0.3: 畅通
        0.3 - 0.5: 基本畅通
        0.5 - 0.7: 轻度拥堵
        0.7 - 0.85: 中度拥堵
        0.85 - 1.0: 严重拥堵
        """
```

---

## 四、Agent服务（V4 - ReAct框架）

### 4.1 Agent调度器 (agent/agent_scheduler.py)

**文件**: `app/services/agent/agent_scheduler.py`

**职责**: 调度AI Agent任务

```python
class AgentScheduler:
    """Agent调度器 - 大/中/小周期任务"""
    
    async def start(self) -> None:
        """启动调度器"""
        
    async def stop(self) -> None:
        """停止调度器"""
        
    async def execute_small_task(self) -> None:
        """小任务: 每5分钟 - 状态检查"""
        
    async def execute_medium_task(self) -> None:
        """中任务: 每15分钟 - 数据分析"""
        
    async def execute_large_task(self) -> None:
        """大任务: 每天 - 生成报告"""
```

### 4.2 Agent执行器 (agent/agent_executor.py)

**文件**: `app/services/agent/agent_executor.py`

**职责**: 执行ReAct框架的AI Agent推理循环

```python
class AgentExecutor:
    """ReAct AI Agent执行器（V4）"""
    
    async def execute(
        self,
        task: str,
        context: Dict = None,
        max_steps: int = 10
    ) -> AgentResult:
        """执行Agent任务 - Reason + Act循环"""
        
    async def reason(self, prompt: str) -> str:
        """推理 - LLM调用"""
        
    async def act(self, action: str, params: Dict) -> Dict:
        """执行动作 - 工具调用"""
```

### 4.3 工具注册表 (agent/tool_registry.py)

**文件**: `app/services/agent/tool_registry.py`

**职责**: 管理Agent可调用的工具

```python
class ToolRegistry:
    """Agent工具注册表"""
    
    def register(self, name: str, tool: Callable) -> None
    def get(self, name: str) -> Callable
    def list_tools(self) -> List[str]
```

### 4.4 Agent多级记忆 (agent/memory/)

**职责**: Agent对话记忆管理

**存储层级**（优先级从高到低）:
1. **Redis**: 跨进程、跨实例共享记忆
2. **Memory**: 进程内短期记忆
3. **Null**: 无状态模式

```python
class MemoryBackend:
    """记忆后端抽象"""
    
    async def get(self, session_id: str) -> List[Message]
    async def set(self, session_id: str, messages: List[Message]) -> None
    async def clear(self, session_id: str) -> None
```

### 4.5 Agent状态管理 (agent/state/)

**职责**: 类型化状态管理

```python
class StateManager:
    """Agent状态管理 - 带reducer"""
    
    def add_observation(self, observation: str) -> None
    def add_action(self, action: str) -> None
    def get_state(self) -> AgentState
```

### 4.6 Agent熔断保护 (agent/protection/)

**职责**: 防止级联失败

- **Circuit Breaker**: 熔断器
- **Rate Limiter**: 速率限制
- **Retry Policy**: 重试策略

### 4.7 Agent可观测性 (agent/observability/)

**职责**: 日志、指标、追踪

- **Logger**: 结构化日志
- **Metrics**: 性能指标
- **Tracer**: 调用追踪
- **Monitor**: 实时监控

### 4.8 LLM客户端 (agent/llm/client.py)

**文件**: `app/services/agent/llm/client.py`

**职责**: 与LLM API交互（兼容OpenAI协议）

```python
class LLMClient:
    """LLM客户端"""
    
    async def chat(
        self,
        messages: List[Dict],
        model: str = "Qwen3.5-27B",
        temperature: float = 0.7,
        max_tokens: int = 2048
    ) -> str:
        """发送对话请求"""
        
    async def stream_chat(
        self,
        messages: List[Dict],
        callback: Callable
    ) -> None:
        """流式对话"""
```

---

## 五、其他服务补充

### 5.1 语音合成服务 (speech_service.py)

**文件**: `app/services/speech_service.py`

**职责**: TTS - 调用Sophnet CosyVoice合成语音

```python
class SophnetTTSService:
    """Sophnet TTS服务"""
    
    async def synthesize(self, text: str) -> bytes:
        """合成语音"""
        
    def get_voice_settings(self) -> VoiceSettings:
        """获取语音配置"""
```

**配置**:
```python
TTS_VOICE = "longjiqi"           # 默认音色
TTS_MODEL = "cosyvoice-v2"        # 默认模型
TTS_TIMEOUT = 60.0                # 超时秒数
TTS_MAX_TEXT_LENGTH = 1000        # 最大文本长度
```

---

### 5.2 语音转写服务 (transcription_service.py)

**文件**: `app/services/transcription_service.py`

**职责**: ASR - 语音转文本

```python
class SophnetASRService:
    """Sophnet ASR服务"""
    
    async def transcribe(self, audio: bytes) -> str:
        """语音转文本"""
```

---

### 5.3 视觉分析服务 (vision_service.py)

**文件**: `app/services/vision_service.py`

**职责**: 调用Qwen-VL视觉模型

```python
class SophnetVisionService:
    """Sophnet Vision服务"""
    
    async def analyze(
        self,
        image: bytes,
        prompt: str
    ) -> str:
        """分析图片"""
```

**配置**:
```python
VISION_MODEL = "qwen3-vl-plus"
VISION_TIMEOUT = 90.0
VISION_MAX_IMAGE_SIZE = 8 * 1024 * 1024  # 8MB
```

---

### 5.4 MediaMTX服务 (mediamtx_service.py)

**文件**: `app/services/mediamtx_service.py`

**职责**: 与MediaMTX流媒体服务器交互

```python
class MediaMTXService:
    """MediaMTX服务封装"""
    
    async def push_stream(self, stream_id: str, rtsp_url: str) -> bool
    async def pull_stream(self, stream_id: str, rtsp_url: str) -> bool
    async def get_hls_url(self, stream_id: str) -> str
    async def get_webrtc_url(self, stream_id: str) -> str
```

---

**文件**: `app/services/agent/agent_executor.py`

**职责**: 执行AI Agent推理

```python
class AgentExecutor:
    """Agent执行器"""
    
    async def execute(
        self,
        task: str,
        context: Dict = None,
        max_steps: int = 10
    ) -> AgentResult:
        """执行Agent任务
        
        Args:
            task: 任务描述
            context: 上下文
            max_steps: 最大步数
            
        Returns:
            AgentResult: 执行结果
        """
        
    async def reason(self, prompt: str) -> str:
        """推理"""
        
    async def act(self, action: str, params: Dict) -> Dict:
        """执行动作"""
```

---

## 六、服务调用关系

```
┌─────────────────────────────────────────────────────────────────┐
│                        API层 (endpoints)                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  device.py ────────────► DeviceCommunicationService            │
│       │                         │                                │
│       │                         ├──► CommandSystem               │
│       │                         │                               │
│       │                         └──► CacheManager               │
│                                                                  │
│  traffic.py ────────────► TrafficCache                         │
│       │                         │                               │
│       │                         ├──► FlowDataGapFiller           │
│       │                         │                               │
│       │                         └──► Redis/PostgreSQL           │
│                                                                  │
│  prediction.py ────────► PredictionScheduler                   │
│       │                         │                               │
│       │                         ├──► HybridPredictionService    │
│       │                         │       │                       │
│       │                         │       ├──► statistical       │
│       │                         │       └──► ml (sklearn)       │
│       │                         │                               │
│       │                         └──► CacheManager               │
│                                                                  │
│  signal_control.py ───► SignalDecisionService                   │
│       │                         │                               │
│       │                         ├──► RoadCongestionCalculator  │
│       │                         │                               │
│       │                         └──► CacheManager               │
│                                                                  │
│  video.py ─────────────► RTSPProxyService                       │
│       │                         │                               │
│       │                         └──► MediaMTX                  │
│                                                                  │
│  agent.py ─────────────► LLMService                             │
│       │                         │                               │
│       │                         └──► AgentScheduler             │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 七、服务初始化顺序

在 `app/main.py` 的 `lifespan` 中:

```python
# 1. 数据库连接测试
async with engine.begin() as conn:
    await conn.execute(text("SELECT 1"))

# 2. 缓存系统初始化
cache_manager = CacheManager.get_instance()
cache_manager.set_storage_backend(DatabaseStorageBackend(async_session_factory))
await cache_manager.start()

# 3. 预测调度器启动
await prediction_scheduler.start()

# 4. Agent调度器启动
from app.services.agent.agent_scheduler import agent_scheduler
await agent_scheduler.start()

# 5. MQTT服务 (已废弃)
# 详见 docs/MQTT_CLEANUP_PLAN_20260720.md

# 6. 设备在线状态监控
app.state.device_liveness_task = asyncio.create_task(monitor_device_liveness())
```

---

## 八、配置参考

### 8.1 预测配置

```python
# app/core/config.py
TRAFFIC_PREDICTION_WINDOW = 10       # 历史窗口大小
CONGESTION_THRESHOLD_HIGH = 0.7      # 拥堵阈值高
CONGESTION_THRESHOLD_LOW = 0.3       # 拥堵阈值低
CONGESTION_THRESHOLD_HEAVY = 0.50    # 重度拥堵起点
CONGESTION_THRESHOLD_BLOCKED = 0.70  # 严重拥堵
```

### 8.2 缓存配置

```python
CACHE_FLUSH_INTERVAL = 300           # 刷新间隔
CACHE_IDLE_TIMEOUT = 600             # 空闲超时
CACHE_MAX_QUEUE_SIZE = 10000         # 最大队列
CACHE_BATCH_SIZE = 100              # 批量大小
```

### 8.3 LLM配置

```python
LLM_BASE_URL = "https://api.sophnet.com/v1"
LLM_MODEL = "Qwen3.5-27B"
LLM_MAX_TOKENS = 2048
LLM_TEMPERATURE = 0.7
LLM_ENABLED = True
```

### 8.4 视频流配置

```python
RTSP_TIMEOUT = 30                   # RTSP超时
WEBSOCKET_TIMEOUT = 60              # WebSocket超时
RTSP_HLS_DIR = "/tmp/hls_streams"   # HLS存储目录
HLS_IDLE_TIMEOUT = 300              # HLS空闲超时
```

---

## 九、Edge边缘服务 (edge/)

**目录**: `app/services/edge/`

**职责**: 云边协同 - 边缘设备自治

**能力**:
- 云端命令下发到边缘
- 边缘设备状态同步
- 边缘事件上报
- Edge LLM 推理（轻量模型部署）
- 离线自治模式

**配置**:
```python
EDGE_LLM_ENABLED = False              # Edge LLM开关
EDGE_LLM_MODEL = "qwen2.5-0.5b-instruct-q4_0.gguf"  # 边缘模型
EDGE_LLM_DEVICE_ID = "BM1684_001"     # 边缘设备ID（算能）
EDGE_LLM_TIMEOUT = 12.0               # Edge LLM超时
EDGE_LLM_MAX_TOKENS = 256             # Edge LLM最大token
```

---

## 十、添加新服务检查清单

新增服务时的检查清单：

- [ ] 在 `app/services/` 创建服务文件
- [ ] 服务类使用单例模式
- [ ] 在 `app/main.py` 的 `lifespan` 中初始化
- [ ] 关键操作使用结构化日志 `logger = logging.getLogger(__name__)`
- [ ] 异步方法使用 `async/await`
- [ ] 异常处理：捕获后记录日志
- [ ] 配置参数从 `settings` 读取
- [ ] 如需缓存，使用 `CacheManager` 单例
- [ ] 添加单元测试到 `tests/` 目录
- [ ] 更新本文档的对应章节
