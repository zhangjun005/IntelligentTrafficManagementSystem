"""
开发板 HTTP 客户端示例（运行时从服务器拉取命令示例）

设计要点：
- 启动时 GET /api/v1/devices/commands/specs
  → 得到服务器当前支持的全部命令及其 required_params / optional_params / example_params
- 启动时 GET /api/v1/devices/commands/categories
  → 得到命令分类
- 启动时 GET /api/v1/devices/commands/specs/{name}
  → 得到单个命令的完整规格（含 response_fields）
- 客户端不做任何命令硬编码：增删命令由服务端决定，开发板自动适配

通信方式：
- 开发板 -> 服务器: HTTP POST (注册、心跳、车流、事故/紧急/车牌/图片上报、ACK)
- 服务器 -> 开发板: HTTP GET 轮询 (获取待执行命令)

对齐的接口：
- 路由前缀:  /api/v1/devices, /api/v1/device-data
- Schema:    app/schemas/device.py
- 状态枚举:  DeviceCommand.status      ∈ {pending, acked, executed, failed, expired, cancelled}
             DeviceCommandAckRequest.status ∈ {acked, executed, failed}

作者: AI Assistant
更新: 2026-07-11 (按真实实现校正，命令示例从 /devices/commands/specs 动态获取)
"""
import requests
import time
import threading
import logging
import os
import base64
from datetime import datetime
from typing import Optional, Dict, List, Any, Callable, Literal
from dataclasses import dataclass, field

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(name)s - %(message)s'
)
logger = logging.getLogger('DeviceHTTPClient')


# ==================== 配置类 ====================

@dataclass
class DeviceConfig:
    """设备配置"""
    device_id: str
    device_name: str = ""
    device_type: str = "hybrid"               # traffic_controller / rtsp_gateway / hybrid
    firmware_version: str = "v1.0.0"

    # 服务器配置（注意：API_BASE 已是 /api/v1/devices 前缀）
    server_url: str = "http://localhost:8000"
    api_base: str = "/api/v1/devices"
    api_base_device_data: str = "/api/v1/device-data"

    # 轮询间隔（秒）
    heartbeat_interval: int = 60
    command_poll_interval: int = 5

    # HTTP 超时
    http_timeout_seconds: int = 10

    @property
    def devices_url(self) -> str:
        return f"{self.server_url}{self.api_base}"

    @property
    def device_data_url(self) -> str:
        return f"{self.server_url}{self.api_base_device_data}"

    @property
    def commands_specs_url(self) -> str:
        return f"{self.devices_url}/commands/specs"

    @property
    def commands_categories_url(self) -> str:
        return f"{self.devices_url}/commands/categories"


# ==================== 命令类 ====================

ACK_STATUS_LITERAL = Literal["acked", "executed", "failed"]


@dataclass
class DeviceCommand:
    """设备命令（与 DeviceCommandResponse 对齐）"""
    id: str                                  # 服务端为 String(50) UUID
    command: str
    device_id: str
    params: Dict[str, Any] = field(default_factory=dict)
    priority: int = 5
    status: str = "pending"                  # pending/acked/executed/failed/expired/cancelled
    created_at: Optional[str] = None
    executed_at: Optional[str] = None
    expired_at: Optional[str] = None


@dataclass
class CommandSpec:
    """
    命令规格（从 /api/v1/devices/commands/specs/{name} 动态加载）

    与 device_command_registry.CommandSpec 服务端定义保持一致。
    """
    name: str
    description: str
    category: str                            # traffic / ops / system / browser
    required_params: List[str] = field(default_factory=list)
    optional_params: List[str] = field(default_factory=list)
    example_params: Dict[str, Any] = field(default_factory=dict)
    response_fields: List[Dict[str, Any]] = field(default_factory=list)
    params_detail: List[Dict[str, Any]] = field(default_factory=list)
    since_version: str = "1.0.0"
    deprecated: bool = False
    replacement: Optional[str] = None

    def has_required(self, params: Dict[str, Any]) -> bool:
        """检查 params 是否满足 required_params"""
        missing = [p for p in self.required_params if p not in params]
        if missing:
            logger.warning(f"[{self.name}] 缺少必填参数: {missing}")
            return False
        return True

    def to_example_payload(self) -> Dict[str, Any]:
        """返回服务器提供的 example_params，可用于调试 / 自检"""
        return dict(self.example_params)


# ==================== HTTP 客户端类 ====================

class DeviceHTTPClient:
    """
    开发板 HTTP 客户端（运行时拉命令规格）

    与服务器采用 HTTP 轮询方式通信。所有命令参数说明、必填/可选字段、
    示例值都在启动时通过 GET /api/v1/devices/commands/specs 拉取，
    客户端不再硬编码命令清单。
    """

    def __init__(self, config: DeviceConfig):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': f'DeviceClient/{config.firmware_version}'
        })

        self._running = False
        self._registered = False

        # 命令规格缓存（启动时填充）
        self._command_specs: Dict[str, CommandSpec] = {}
        self._categories: List[Dict[str, Any]] = []

        # 回调
        self._command_handlers: Dict[str, Callable[[Dict], tuple]] = {}
        self._on_command: Optional[Callable[[DeviceCommand], None]] = None
        self._on_error: Optional[Callable[[str, Exception], None]] = None

        # 线程
        self._threads: List[threading.Thread] = []

        # 本地缓存
        self._intersections: List[Dict] = []
        self._road_mappings: Dict[str, str] = {}

    # ==================== 回调注册 ====================

    def set_command_handler(self, command: str,
                            handler: Callable[[Dict], tuple]):
        """
        注册命令处理器

        Args:
            command: 命令名（启动时通过 /devices/commands/specs 校验）
            handler: 处理函数，签名为
                params -> (success: bool, result: Optional[Dict], error_message: Optional[str])
        """
        self._command_handlers[command] = handler

    def on_command(self, callback: Callable[[DeviceCommand], None]):
        """所有命令的通用回调（dispatch 之前调用）"""
        self._on_command = callback

    def on_error(self, callback: Callable[[str, Exception], None]):
        """错误回调"""
        self._on_error = callback

    # ==================== 基础请求方法 ====================

    def _request(self, method: str, url: str, **kwargs) -> Optional[Dict]:
        """发送 HTTP 请求。成功返回 dict；失败返回 None。"""
        try:
            response = self.session.request(
                method, url,
                timeout=self.config.http_timeout_seconds,
                **kwargs
            )
            response.raise_for_status()
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP {response.status_code}: {url} - {e}")
            self._report_error("http_error", e)
            try:
                logger.debug(f"  -> body: {response.text[:300]}")
            except Exception:
                pass
        except requests.exceptions.ConnectionError as e:
            logger.error(f"连接服务器失败: {url} - {e}")
            self._report_error("connection_error", e)
        except requests.exceptions.Timeout as e:
            logger.error(f"请求超时: {url}")
            self._report_error("timeout", e)
        except Exception as e:
            logger.error(f"请求异常: {url} - {e}")
            self._report_error("unknown", e)
        return None

    def _report_error(self, error_type: str, error: Exception):
        if self._on_error:
            try:
                self._on_error(error_type, error)
            except Exception:
                pass

    # ==================== 命令规格拉取 ====================

    def fetch_command_specs(self) -> Dict[str, CommandSpec]:
        """
        GET /api/v1/devices/commands/specs
        返回服务器当前支持的命令规格集合。
        """
        result = self._request("GET", self.config.commands_specs_url)
        if not result:
            logger.error("无法加载命令规格（specs 接口不可达）")
            return {}

        specs: Dict[str, CommandSpec] = {}
        for c in result.get("supported_commands", []):
            spec = CommandSpec(
                name=c["name"],
                description=c.get("description", ""),
                category=c.get("category", "ops"),
                required_params=list(c.get("required_params") or []),
                optional_params=list(c.get("optional_params") or []),
                example_params=dict(c.get("example_params") or {}),
                response_fields=list(c.get("response_fields") or []),
                params_detail=list(c.get("params_detail") or []),
                since_version=c.get("since_version", "1.0.0"),
                deprecated=bool(c.get("deprecated", False)),
                replacement=c.get("replacement"),
            )
            specs[spec.name] = spec
        logger.info(
            f"已加载 {len(specs)} 个命令规格："
            f"{', '.join(s.name for s in specs.values())}"
        )
        return specs

    def fetch_command_categories(self) -> List[Dict[str, Any]]:
        """
        GET /api/v1/devices/commands/categories
        返回命令分类列表。
        """
        result = self._request("GET", self.config.commands_categories_url)
        if not result:
            return []
        categories = result.get("categories", [])
        logger.info(f"已加载 {len(categories)} 个命令分类")
        return categories

    def fetch_command_spec(self, name: str) -> Optional[CommandSpec]:
        """
        GET /api/v1/devices/commands/specs/{name}
        返回单个命令的完整规格（含 response_fields）。
        """
        url = f"{self.config.commands_specs_url}/{name}"
        result = self._request("GET", url)
        if not result:
            return None
        c = result.get("command", {})
        return CommandSpec(
            name=c["name"],
            description=c.get("description", ""),
            category=c.get("category", "ops"),
            required_params=list(c.get("required_params") or []),
            optional_params=list(c.get("optional_params") or []),
            example_params=dict(c.get("example_params") or {}),
            response_fields=list(c.get("response_fields") or []),
            params_detail=list(c.get("params_detail") or []),
            since_version=c.get("since_version", "1.0.0"),
            deprecated=bool(c.get("deprecated", False)),
            replacement=c.get("replacement"),
        )

    # ==================== 设备注册 ====================

    def register(self) -> bool:
        """
        POST /api/v1/devices/register
        Body: DeviceRegisterRequest
        """
        payload: Dict[str, Any] = {
            "device_id": self.config.device_id,
            "device_name": self.config.device_name or self.config.device_id,
            "device_type": self.config.device_type,
            "firmware_version": self.config.firmware_version,
            "hardware_info": {
                "cpu": "unknown",
                "memory": "unknown",
                "storage": "unknown"
            },
            "rtsp_streams": [],
            "network": {
                "ip": "0.0.0.0",
                "mac": "00:00:00:00:00:00",
                "signal_strength": -60
            },
            "location": {
                "latitude": 0.0,
                "longitude": 0.0,
                "address": ""
            }
        }

        logger.info(f"注册设备: {self.config.device_id}")
        url = f"{self.config.devices_url}/register"
        result = self._request("POST", url, json=payload)
        if result and result.get("status") == "ok":
            self._registered = True
            logger.info(f"注册成功: id={result.get('device_id')}")
            self._sync_config()
            return True
        logger.error(f"注册失败: {result}")
        return False

    def _sync_config(self):
        """注册成功后拉取路口 + 道路映射 + 命令规格"""
        self._intersections = self.fetch_intersections()
        self._road_mappings = self.fetch_road_mappings()
        self._command_specs = self.fetch_command_specs()
        self._categories = self.fetch_command_categories()

    # ==================== 心跳 ====================

    def send_heartbeat(self) -> bool:
        """
        POST /api/v1/devices/heartbeat
        Body: DeviceHeartbeatRequest
        """
        payload = {
            "device_id": self.config.device_id,
            "uptime": int(time.time()),
            "cpu_temp": self._get_cpu_temp(),
            "cpu_usage": self._get_cpu_usage(),
            "memory_usage": self._get_memory_usage(),
            "disk_usage": self._get_disk_usage(),
            "network_latency": 0,
            "signal_strength": -60,
            "battery_voltage": 12.0,
            "power_status": "normal",
            "managed_intersections_status": []
        }
        url = f"{self.config.devices_url}/heartbeat"
        result = self._request("POST", url, json=payload)
        return result is not None and result.get("status") == "ok"

    # 资源采集（带降级）
    def _get_cpu_temp(self) -> float:
        try:
            with open('/sys/class/thermal/thermal_zone0/temp') as f:
                return float(f.read().strip()) / 1000.0
        except Exception:
            return 45.0

    def _get_cpu_usage(self) -> float:
        try:
            import psutil
            return psutil.cpu_percent(interval=0.1)
        except Exception:
            return 30.0

    def _get_memory_usage(self) -> float:
        try:
            import psutil
            return psutil.virtual_memory().percent
        except Exception:
            return 50.0

    def _get_disk_usage(self) -> float:
        try:
            import psutil
            return psutil.disk_usage('/').percent
        except Exception:
            return 40.0

    # ==================== 配置拉取 ====================

    def fetch_intersections(self) -> List[Dict]:
        """
        GET /api/v1/devices/self/intersections?device_id=
        返回: {device_id, count, intersections:[{intersection_id, intersection_name, role, status}]}
        """
        url = f"{self.config.devices_url}/self/intersections"
        result = self._request("GET", url, params={"device_id": self.config.device_id})
        if result:
            items = result.get("intersections", [])
            logger.info(f"已同步 {len(items)} 个路口")
            return items
        return []

    def fetch_road_mappings(self) -> Dict[str, str]:
        """
        GET /api/v1/devices/self/roads?device_id=
        返回: {device_id, count, roads:[{intersection_id, road_id, device_road_key, ...}]}
        """
        url = f"{self.config.devices_url}/self/roads"
        result = self._request("GET", url, params={"device_id": self.config.device_id})
        mapping: Dict[str, str] = {}
        if result:
            for road in result.get("roads", []):
                key = road.get("device_road_key")
                road_id = road.get("road_id")
                if key and road_id:
                    mapping[key] = road_id
            logger.info(f"已同步 {len(mapping)} 个道路映射")
        return mapping

    # ==================== 命令轮询 ====================

    def poll_commands(self) -> List[DeviceCommand]:
        """
        GET /api/v1/devices/self/commands?device_id=&limit=
        返回: {device_id, commands:[DeviceCommandResponse], count}
        """
        url = f"{self.config.devices_url}/self/commands"
        result = self._request(
            "GET", url,
            params={"device_id": self.config.device_id, "limit": 10}
        )
        if not result:
            return []

        commands: List[DeviceCommand] = []
        for c in result.get("commands", []):
            commands.append(DeviceCommand(
                id=c["id"],
                device_id=c.get("device_id", self.config.device_id),
                command=c["command"],
                params=c.get("params") or {},
                priority=c.get("priority", 5),
                status=c.get("status", "pending"),
                created_at=c.get("created_at"),
                executed_at=c.get("executed_at"),
                expired_at=c.get("expired_at"),
            ))
        return commands

    def ack_command(
        self,
        command_id: str,
        status: ACK_STATUS_LITERAL,
        result: Optional[Dict] = None,
        error_message: Optional[str] = None,
    ) -> bool:
        """
        POST /api/v1/devices/self/commands/{command_id}/ack?device_id=
        Body: DeviceCommandAckRequest
            status ∈ {"acked","executed","failed"}
            status="failed" 时 error_message 必填
            status ∈ {"acked","executed"} 时不允许提供 error_message
        """
        if status == "failed" and not error_message:
            error_message = "unknown error"
        if status in ("acked", "executed") and error_message:
            error_message = None

        payload: Dict[str, Any] = {"status": status}
        if result is not None:
            payload["result"] = result
        if error_message:
            payload["error_message"] = error_message

        url = f"{self.config.devices_url}/self/commands/{command_id}/ack"
        api_result = self._request(
            "POST", url,
            params={"device_id": self.config.device_id},
            json=payload,
        )
        # 服务端响应: {"status":"ok","command_id","result":<new_status>}
        return api_result is not None and api_result.get("status") == "ok"

    # ==================== 车流上报 ====================

    def report_flow(
        self,
        detections: List[Dict],
        device_name: Optional[str] = None,
        managed_intersections: Optional[List[str]] = None,
        rtsp_streams: Optional[List[Dict]] = None,
    ) -> bool:
        """
        POST /api/v1/devices/flow-update
        Body: DeviceFlowUpdateRequest
            detections: [{
                intersection_id, camera_id?, timestamp?,
                detection_data: {
                    total_count, avg_speed, congestion_level,
                    vehicle_types?, per_road?, data_source?, confidence?
                }
            }]
        """
        if not detections:
            return True

        payload = {
            "device_id": self.config.device_id,
            "device_name": device_name or self.config.device_name,
            "managed_intersections":
                managed_intersections
                or [i.get("intersection_id") for i in self._intersections if i.get("intersection_id")],
            "rtsp_streams": rtsp_streams or [],
            "detections": detections,
        }
        url = f"{self.config.devices_url}/flow-update"
        result = self._request("POST", url, json=payload)
        if result and result.get("status") == "ok":
            logger.info(
                f"流量上报成功: {result.get('records_saved', 0)} 条"
                f"{' (auto_mapped: %d)' % result['auto_mapped_count'] if result.get('auto_mapped') else ''}"
            )
            return True
        return False

    # ==================== 事故/紧急/车牌/图片/过车 ====================

    def report_incident(
        self,
        intersection_id: str,
        incident_type: str,
        severity: str = "medium",
        road_id: Optional[str] = None,
        description: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        images: Optional[List[Dict]] = None,         # [{base64, file_name?, camera_id?, capture_time?}]
        image_base64: Optional[List[str]] = None,
        image_urls: Optional[List[str]] = None,
        camera_id: Optional[str] = None,
        capture_time: Optional[str] = None,
    ) -> bool:
        """
        POST /api/v1/device-data/incident-alert
        Body: DeviceIncidentAlert

        注意：还有一个独立端点 POST /api/v1/incidents/device-alert，
        那个只入库不触发信号决策。开发板上报事故请使用本接口（会自动入队 adjust_signal 命令）。
        """
        payload: Dict[str, Any] = {
            "device_id": self.config.device_id,
            "intersection_id": intersection_id,
            "incident_type": incident_type,
            "severity": severity,
        }
        if road_id:
            payload["road_id"] = road_id
        if description:
            payload["description"] = description
        if latitude is not None:
            payload["latitude"] = latitude
        if longitude is not None:
            payload["longitude"] = longitude
        if images:
            payload["images"] = images
        if image_base64:
            payload["image_base64"] = image_base64
        if image_urls:
            payload["image_urls"] = image_urls
        if camera_id:
            payload["camera_id"] = camera_id
        if capture_time:
            payload["capture_time"] = capture_time

        url = f"{self.config.device_data_url}/incident-alert"
        result = self._request("POST", url, json=payload)
        if result and result.get("status") == "ok":
            logger.info(
                f"事故已上报: id={result.get('incident_id')}, "
                f"信号联动={result.get('signal_adjusted')}, "
                f"命令数={result.get('commands_sent')}"
            )
            return True
        return False

    def report_emergency(
        self,
        intersection_id: str,
        vehicle_type: str,                            # ambulance / fire_truck / police
        plate_number: Optional[str] = None,
        road_id: Optional[str] = None,
        direction: Optional[str] = None,
        eta_seconds: int = 30,
        priority_level: int = 8,
    ) -> bool:
        """POST /api/v1/device-data/emergency-alert"""
        payload = {
            "device_id": self.config.device_id,
            "vehicle_type": vehicle_type,
            "intersection_id": intersection_id,
            "eta_seconds": eta_seconds,
            "priority_level": priority_level,
        }
        if plate_number:
            payload["plate_number"] = plate_number
        if road_id:
            payload["road_id"] = road_id
        if direction:
            payload["direction"] = direction
        url = f"{self.config.device_data_url}/emergency-alert"
        result = self._request("POST", url, json=payload)
        return result is not None and result.get("status") == "ok"

    def report_plates(self, plates: List[Dict], device_name: Optional[str] = None) -> bool:
        """
        POST /api/v1/device-data/plate-upload
        Body: PlateUploadRequest

        plates 中每条 plate 可以包含可选的 `image` 字段：
            {"base64": "...", "file_name": "front.jpg", "camera_id": "CAM_001"}
        带图（服务端会落盘到 plate_images 并写回 passage.image_id）。
        """
        if not plates:
            return True
        payload = {
            "device_id": self.config.device_id,
            "plates": plates,
        }
        if device_name or self.config.device_name:
            payload["device_name"] = device_name or self.config.device_name
        url = f"{self.config.device_data_url}/plate-upload"
        result = self._request("POST", url, json=payload)
        if result and result.get("status") == "ok":
            logger.info(
                f"车牌上报: saved={result.get('saved_count')}, "
                f"duplicate={result.get('duplicate_skipped_count')}, "
                f"image_saved={result.get('image_saved_count')}, "
                f"image_skipped={result.get('image_skipped_count')}"
            )
            return True
        return False

    @staticmethod
    def make_plate(
        plate_number: str,
        intersection_id: str,
        capture_time: Optional[datetime] = None,
        plate_color: Optional[str] = None,
        road_id: Optional[str] = None,
        lane_id: Optional[str] = None,
        direction: Optional[str] = None,
        vehicle_type: Optional[str] = None,
        speed: Optional[float] = None,
        confidence: Optional[float] = None,
        camera_id: Optional[str] = None,
        image_base64: Optional[str] = None,
        image_file_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        构造一条 plate 字典。

        用法:
            plate = DeviceHTTPClient.make_plate(
                plate_number="京A12345",
                intersection_id="INT_001",
                capture_time=datetime.now(),
                speed=45.5, confidence=0.98,
                image_base64=base64.b64encode(open("front.jpg","rb").read()).decode(),
                image_file_name="front.jpg",
            )
            client.report_plates([plate])

        注意：
        - capture_time 推荐带 tz（zoneinfo/pendulum/pytz）；naive datetime 视为 UTC 入库
        - image_* 可空；都不传则 plate 不带 image 字段
        """
        plate: Dict[str, Any] = {
            "plate_number": plate_number,
            "intersection_id": intersection_id,
        }
        if plate_color:
            plate["plate_color"] = plate_color
        if road_id:
            plate["road_id"] = road_id
        if lane_id:
            plate["lane_id"] = lane_id
        if direction:
            plate["direction"] = direction
        if vehicle_type:
            plate["vehicle_type"] = vehicle_type
        if speed is not None:
            plate["speed"] = speed
        if confidence is not None:
            plate["confidence"] = confidence
        if camera_id:
            plate["camera_id"] = camera_id
        if capture_time is not None:
            plate["capture_time"] = capture_time.isoformat()

        if image_base64:
            image_dict: Dict[str, Any] = {
                "base64": image_base64,
                "file_name": image_file_name or "plate.jpg",
            }
            if camera_id:
                image_dict["camera_id"] = camera_id
            plate["image"] = image_dict
        return plate

    @staticmethod
    def encode_image_file(image_path: str) -> str:
        """读磁盘图片文件，返回 base64 字符串。"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode()

    def upload_image(
        self,
        file_path: str,
        incident_id: Optional[str] = None,
        camera_id: Optional[str] = None,
    ) -> bool:
        """POST /api/v1/device-data/image-upload (multipart/form-data)"""
        try:
            with open(file_path, "rb") as f:
                files = {"file": (file_path.split("/")[-1], f, "image/jpeg")}
                data = {}
                if incident_id:
                    data["incident_id"] = incident_id
                if camera_id:
                    data["camera_id"] = camera_id
                url = f"{self.config.device_data_url}/image-upload"
                response = self.session.post(
                    url, files=files, data=data,
                    timeout=self.config.http_timeout_seconds,
                )
                response.raise_for_status()
                return response.json().get("success") is True
        except Exception as e:
            logger.error(f"图片上传失败: {e}")
            return False

    def check_passage(self, license_plate: str, intersection_id: str) -> Optional[Dict]:
        """
        POST /api/v1/device-data/check-passage
        Body: CheckPassageRequest
        响应: {allowed, reason, vehicle_id?, vehicle_type?}
        """
        payload = {
            "license_plate": license_plate,
            "intersection_id": intersection_id,
        }
        url = f"{self.config.device_data_url}/check-passage"
        return self._request("POST", url, json=payload)

    # ==================== 命令派发与执行 ====================

    def _execute_command(self, command: DeviceCommand):
        """
        派发命令到对应 handler。

        校验逻辑：
        1) 若 _command_specs 中已有该命令的 spec，校核 required_params
           （避免开发板拼错字段名导致服务器校验失败）
        2) 调用对应 handler，handler 返回 (success, result_dict, error_message)
        """
        spec = self._command_specs.get(command.command)
        if spec:
            if not spec.has_required(command.params or {}):
                missing = [p for p in spec.required_params if p not in (command.params or {})]
                return False, None, f"missing required params: {missing}"

        handler = self._command_handlers.get(command.command)
        if not handler:
            return False, None, f"no handler registered for command: {command.command}"

        try:
            outcome = handler(command.params or {})
            # 兼容两种 handler 返回签名：
            #   1) bool
            #   2) (success, result, error_message)
            if isinstance(outcome, tuple) and len(outcome) == 3:
                ok, result_dict, err = outcome
            else:
                ok = bool(outcome)
                result_dict, err = ({"ok": ok} if ok else None), (None if ok else "handler returned False")
            return ok, result_dict, err
        except Exception as e:
            logger.error(f"执行命令 {command.command} 异常: {e}")
            return False, None, str(e)

    # ==================== 主循环 ====================

    def _heartbeat_loop(self):
        while self._running:
            self.send_heartbeat()
            time.sleep(self.config.heartbeat_interval)

    def _command_poll_loop(self):
        while self._running:
            try:
                commands = self.poll_commands()
                for cmd in commands:
                    logger.info(f"收到命令: {cmd.command} (id={cmd.id})")
                    if self._on_command:
                        try:
                            self._on_command(cmd)
                        except Exception as e:
                            logger.error(f"on_command 回调异常: {e}")

                    success, result_dict, err = self._execute_command(cmd)
                    if success:
                        self.ack_command(cmd.id, status="executed", result=result_dict)
                    else:
                        self.ack_command(
                            cmd.id, status="failed",
                            error_message=err or "execution failed",
                            result=result_dict,
                        )
            except Exception as e:
                logger.error(f"命令轮询异常: {e}")
            time.sleep(self.config.command_poll_interval)

    # ==================== 启动/停止 ====================

    def start(self, auto_register: bool = True) -> bool:
        if self._running:
            logger.warning("客户端已在运行中")
            return True

        logger.info(f"启动设备客户端: {self.config.device_id}")

        if auto_register and not self._registered:
            if not self.register():
                logger.error("注册失败，无法启动")
                return False

        self._running = True
        self._threads = [
            threading.Thread(target=self._heartbeat_loop, daemon=True, name="heartbeat"),
            threading.Thread(target=self._command_poll_loop, daemon=True, name="command-poll"),
        ]
        for t in self._threads:
            t.start()
        logger.info("客户端已启动")
        return True

    def stop(self):
        if not self._running:
            return
        logger.info("停止设备客户端...")
        self._running = False
        for t in self._threads:
            t.join(timeout=5)
        self._threads.clear()
        self.session.close()
        logger.info("设备客户端已停止")

    def is_running(self) -> bool:
        return self._running


# ==================== 使用示例 ====================

def example():
    """
    使用示例：演示动态加载命令规格 + 自动注册 handler。

    注意：handler 注册的命令名应来自启动后 _command_specs 中的 key，
    即 'adjust_signal' / 'restart_process' / 'sync_time' / 'get_status' /
        'start_detection' / 'stop_detection' 等（具体取决于服务器当前支持）。
    运维平台下发的命令格式为 ops_<operation>，operation ∈
        restart / reboot / view_log / check_process / sync_time /
        clear_cache / check_network / pull_code / start_detection / stop_detection。
    """

    config = DeviceConfig(
        device_id="DEV_001",
        device_name="测试设备01",
        device_type="hybrid",
        firmware_version="v2.0.0",
        server_url="http://127.0.0.1:8000",
        heartbeat_interval=60,
        command_poll_interval=5,
    )

    client = DeviceHTTPClient(config)

    # ===== 信号调整 =====
    def handle_adjust_signal(params: Dict):
        """
        spec 必填: intersection_id, road_id, adjust_signal
                  (adjust_signal: 0=恢复正常 / 1=延长绿灯)
        spec 可选: reason, priority, valid_seconds, source
        spec 示例: {"intersection_id":"INT_001","road_id":"R001",
                    "adjust_signal":1,"reason":"congestion_relief",
                    "priority":5,"valid_seconds":300,"source":"prediction"}
        """
        logger.info(f"[signal] 路口={params.get('intersection_id')} "
                    f"道路={params.get('road_id')} "
                    f"动作={params.get('adjust_signal')}")
        # TODO: 与本地 STM32 信号机通信
        return True, {"applied": True}, None

    # ===== 进程重启 =====
    def handle_restart_process(params: Dict):
        """
        spec 必填: process_name
        spec 可选: reason
        spec 示例: {"process_name":"main_service","reason":"配置更新"}
        """
        logger.info(f"[restart] 进程={params.get('process_name')}")
        # TODO: supervisorctl restart <process_name>
        return True, {"new_pid": 12345}, None

    # ===== 同步时间 =====
    def handle_sync_time(params: Dict):
        """spec 可选: ntp_server; 示例: {"ntp_server":"time.google.com"}"""
        import subprocess
        ntp = params.get("ntp_server", "ntp1.aliyun.com")
        try:
            subprocess.run(["ntpdate", ntp], check=True, timeout=10)
            return True, {"offset_ms": 0}, None
        except Exception as e:
            return False, None, f"ntpdate failed: {e}"

    # ===== 获取状态 =====
    def handle_get_status(params: Dict):
        """spec 无参"""
        client.send_heartbeat()
        return True, {"cpu_usage": 30, "memory_usage": 50}, None

    # ===== 启动 / 停止检测 =====
    def handle_start_detection(params: Dict):
        """spec 可选: intersection_id, detection_type, sensitivity, source"""
        logger.info(f"[detection] 启动: {params}")
        return True, {"started_at": datetime.now().isoformat()}, None

    def handle_stop_detection(params: Dict):
        """spec 可选: intersection_id, detection_type, reason"""
        logger.info(f"[detection] 停止: {params}")
        return True, {"stopped_at": datetime.now().isoformat()}, None

    # ===== 运维命令 (ops_*) =====
    def handle_ops_restart(params: Dict):
        """params 必含 task_id, operation"""
        logger.info(f"[ops_restart] task={params.get('task_id')}")
        return True, {"status": "success"}, None

    def handle_ops_pull_code(params: Dict):
        logger.info(f"[ops_pull_code] task={params.get('task_id')}")
        return True, {"status": "success"}, None

    # 绑定：建议在注册完成、_command_specs 填充后再绑定
    # 这样可以校验：handler 注册的命令名是否与服务器一致
    def bind_handlers():
        # 注册所有已知命令的 handler（名字要跟 /commands/specs 匹配）
        client.set_command_handler("adjust_signal", handle_adjust_signal)
        client.set_command_handler("restart_process", handle_restart_process)
        client.set_command_handler("sync_time", handle_sync_time)
        client.set_command_handler("get_status", handle_get_status)
        client.set_command_handler("start_detection", handle_start_detection)
        client.set_command_handler("stop_detection", handle_stop_detection)
        client.set_command_handler("ops_restart", handle_ops_restart)
        client.set_command_handler("ops_pull_code", handle_ops_pull_code)

        # 提示：未注册的命令在派发时会因 _execute_command 失败
        # 在 ACK 中上报 "no handler registered for command: <name>"
        # 服务器侧会落到 ops 服务做记录

    bind_handlers()
    client.on_error(lambda etype, err: logger.error(f"客户端错误: {etype}: {err}"))

    if client.start():
        try:
            while client.is_running():
                time.sleep(1)
        except KeyboardInterrupt:
            client.stop()


if __name__ == "__main__":
    example()