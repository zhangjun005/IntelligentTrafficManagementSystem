"""
[DEPRECATED] MQTT 网关服务

本模块已废弃，设备通信改用 HTTP 轮询模式 (device_commands 队列)。

废弃时间: 2026-07-20
替代方案: HTTP 轮询
清理计划: docs/MQTT_CLEANUP_PLAN_20260720.md

本文件保留以便回退或将来需要 MQTT 功能时复用。
"""
import asyncio
import json
import logging
import re
import uuid
from datetime import datetime
from typing import Optional

import aiomqtt
from pydantic import ValidationError

from app.core.config import settings
from app.utils.time import beijing_now
from app.db.session import AsyncSessionLocal
from app import crud
from app.services.flow_buffer import flow_buffer_service

logger = logging.getLogger(__name__)


class MQTTSubscriber:
    """
    MQTT 消息订阅器
    
    订阅设备上报的主题，解析消息并调用相应处理器。
    """

    def __init__(
        self,
        broker_url: str = "mqtt://emqx:1883",
        client_id: str = "server_mqtt_gateway"
    ):
        self.broker_url = broker_url.replace("mqtt://", "")
        self.client_id = client_id
        self._client: Optional[aiomqtt.Client] = None
        self._connected = False
        self._handlers: dict = {}

    def register_handler(self, topic_pattern: str, handler):
        """注册消息处理器"""
        self._handlers[topic_pattern] = handler
        logger.info(f"注册 MQTT 处理器: {topic_pattern}")

    async def connect(self) -> bool:
        """连接 MQTT Broker"""
        try:
            # 解析 broker URL 获取 hostname 和 port
            match = re.match(r'([^:]+):(\d+)', self.broker_url)
            if match:
                hostname = match.group(1)
                port = int(match.group(2))
            else:
                hostname = self.broker_url
                port = 1883
            
            self._client = aiomqtt.Client(
                hostname=hostname,
                port=port,
                identifier=self.client_id,
                clean_session=True
            )
            await asyncio.wait_for(
                self._client.__aenter__(),
                timeout=10.0
            )
            self._connected = True
            logger.info(f"[MQTT] 已连接到 {self.broker_url}")
            return True
        except asyncio.TimeoutError:
            logger.error(f"[MQTT] 连接超时: {self.broker_url}")
            return False
        except Exception as e:
            logger.error(f"[MQTT] 连接失败: {e}")
            return False

    async def disconnect(self) -> None:
        """断开连接"""
        if self._client:
            try:
                await self._client.__aexit__(None, None, None)
            except Exception as e:
                logger.error(f"[MQTT] 断开连接时出错: {e}")
            self._client = None
            self._connected = False
            logger.info("[MQTT] 已断开连接")

    async def start_listening(self) -> None:
        """开始监听消息（带自动重连）"""
        reconnect_delay = 5  # 初始重连延迟（秒）
        max_reconnect_delay = 60  # 最大重连延迟
        
        while True:
            try:
                # 尝试连接
                if not self._connected or not self._client:
                    connected = await self.connect()
                    if not connected:
                        logger.warning(f"[MQTT] 连接失败，{reconnect_delay}秒后重试...")
                        await asyncio.sleep(reconnect_delay)
                        reconnect_delay = min(reconnect_delay * 2, max_reconnect_delay)
                        continue
                
                # 重置重连延迟
                reconnect_delay = 5
                
                logger.info("[MQTT] 开始监听消息...")
                
                # 定义默认的主题处理器
                default_handlers = {
                    # 标准格式: traffic/device/{device_id}/xxx
                    "traffic/device/+/register": self._handle_device_register,
                    "traffic/device/+/heartbeat": self._handle_device_heartbeat,
                    "traffic/device/+/data": self._handle_device_data,
                    "traffic/device/+/incident": self._handle_device_incident,
                    "traffic/device/+/result": self._handle_device_result,
                    "traffic/device/+/ai-response": self._handle_edge_ai_response,
                    # 兼容格式: traffic/heartbeat/{device_id}
                    "traffic/heartbeat/+": self._handle_heartbeat_simple,
                }
                
                # 订阅所有主题
                for topic in default_handlers.keys():
                    try:
                        await self._client.subscribe(topic, qos=1)
                        logger.info(f"[MQTT] 已订阅主题: {topic}")
                    except Exception as e:
                        logger.error(f"[MQTT] 订阅主题失败 {topic}: {e}")
                
                # 注册处理器
                self._handlers.update(default_handlers)
                
                # 开始监听
                async for message in self._client.messages:
                    await self._process_message(message)
                    
            except asyncio.CancelledError:
                logger.info("[MQTT] 监听任务被取消")
                raise
            except Exception as e:
                logger.error(f"[MQTT] 监听异常: {e}")
                self._connected = False
                if self._client:
                    try:
                        await self._client.__aexit__(None, None, None)
                    except:
                        pass
                    self._client = None
                
                logger.info(f"[MQTT] {reconnect_delay}秒后尝试重连...")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, max_reconnect_delay)

    async def _process_message(self, message: aiomqtt.Message) -> None:
        """处理接收到的消息"""
        try:
            # aiomqtt 的 Topic 对象需要转换为字符串
            topic = str(message.topic)
            payload_str = message.payload.decode("utf-8")
            
            logger.debug(f"[MQTT] 收到消息 - Topic: {topic}, Payload: {payload_str[:200]}")

            # 解析 JSON
            try:
                payload = json.loads(payload_str)
            except json.JSONDecodeError as e:
                logger.error(f"[MQTT] JSON 解析失败: {e}, Payload: {payload_str}")
                return

            # 查找匹配的处理器
            for pattern, handler in self._handlers.items():
                if self._match_topic(topic, pattern):
                    await handler(topic, payload)
                    return

            logger.warning(f"[MQTT] 无匹配处理器: {topic}")

        except Exception as e:
            logger.error(f"[MQTT] 消息处理异常: {e}", exc_info=True)

    def _match_topic(self, topic: str, pattern: str) -> bool:
        """匹配主题模式（支持 + 单层通配符）"""
        topic_parts = topic.split("/")
        pattern_parts = pattern.split("/")
        
        if len(topic_parts) != len(pattern_parts):
            return False
        
        for t, p in zip(topic_parts, pattern_parts):
            if p == "+":
                continue
            if p != t:
                return False
        
        return True

    async def _handle_edge_ai_response(self, topic: str, payload: dict) -> None:
        request_id = payload.get("request_id")
        future = _edge_llm_waiters.get(request_id)
        if future and not future.done():
            future.set_result(payload)
        else:
            logger.warning(f"[MQTT] 收到过期的板端LLM响应: {request_id}")

    async def _handle_device_register(self, topic: str, payload: dict) -> None:
        """处理设备注册消息"""
        device_id = self._extract_device_id(topic)
        logger.info(f"[MQTT] 处理设备注册: {device_id}")
        
        try:
            async with AsyncSessionLocal() as db:
                # 导入在这里避免循环导入
                from app.schemas.device import DeviceRegisterRequest
                
                # 构建注册请求
                register_data = DeviceRegisterRequest(
                    device_id=device_id,
                    device_name=payload.get("device_name"),
                    device_type=payload.get("device_type", "hybrid"),
                    firmware_version=payload.get("firmware_version"),
                    hardware_info=payload.get("hardware_info"),
                    managed_intersections=payload.get("managed_intersections", []),
                    rtsp_streams=payload.get("rtsp_streams", []),
                    network=payload.get("network"),
                    location=payload.get("location")
                )
                
                # 调用 CRUD 注册
                device = await crud.device.register(db, register_data=register_data)
                
                logger.info(f"[MQTT] 设备注册成功: {device_id}")
                
                # 发布成功响应
                await self.publish_device_response(device_id, "register", {
                    "status": "ok",
                    "code": 0,
                    "device_id": device_id,
                    "message": "注册成功",
                    "registered_at": beijing_now().isoformat()
                })
                
        except ValidationError as e:
            logger.error(f"[MQTT] 设备注册数据验证失败: {e}")
            await self.publish_device_response(device_id, "register", {
                "status": "error",
                "code": 400,
                "message": f"数据验证失败: {e}"
            })
        except Exception as e:
            logger.error(f"[MQTT] 设备注册处理异常: {e}", exc_info=True)
            await self.publish_device_response(device_id, "register", {
                "status": "error",
                "code": 500,
                "message": f"注册失败: {str(e)}"
            })

    async def _handle_device_heartbeat(self, topic: str, payload: dict) -> None:
        """处理设备心跳消息"""
        device_id = self._extract_device_id(topic)

        try:
            async with AsyncSessionLocal() as db:
                from app.schemas.device import DeviceStatusUpdate, DeviceHeartbeatRequest, DeviceCreate

                # 构建心跳请求
                heartbeat = DeviceHeartbeatRequest(
                    device_id=device_id,
                    uptime=payload.get("uptime"),
                    cpu_temp=payload.get("cpu_temp"),
                    cpu_usage=payload.get("cpu_usage"),
                    memory_usage=payload.get("memory_usage"),
                    disk_usage=payload.get("disk_usage"),
                    network_latency=payload.get("network_latency"),
                    signal_strength=payload.get("signal_strength"),
                    battery_voltage=payload.get("battery_voltage"),
                    power_status=payload.get("power_status"),
                    managed_intersections_status=payload.get("managed_intersections_status", [])
                )

                # 检查设备是否存在，不存在则自动注册
                device = await crud.device.get(db, device_id=device_id)
                if not device:
                    logger.info(f"[MQTT] 心跳设备不存在，自动注册: {device_id}")
                    # 自动创建设备
                    device_data = DeviceCreate(
                        id=device_id,
                        device_name=payload.get("device_name") or device_id,
                        device_type=payload.get("device_type") or "hybrid",
                        firmware_version=payload.get("firmware_version") or payload.get("code_version"),
                        hardware_info=payload.get("hardware_info"),
                        communication_mode="mqtt"
                    )
                    device = await crud.device.create(db, obj_in=device_data)
                    logger.info(f"[MQTT] 设备自动注册成功: {device_id}")
                
                # 更新设备状态
                status_update = DeviceStatusUpdate(
                    uptime_seconds=heartbeat.uptime,
                    cpu_temp=heartbeat.cpu_temp,
                    cpu_usage=heartbeat.cpu_usage,
                    memory_usage=heartbeat.memory_usage,
                    disk_usage=heartbeat.disk_usage,
                    signal_strength=heartbeat.signal_strength,
                    power_status=heartbeat.power_status,
                    managed_intersections_status=[
                        status.model_dump() for status in heartbeat.managed_intersections_status
                    ]
                )
                
                await crud.device.update_status(db, device_id=device_id, status_update=status_update)
                
                logger.debug(f"[MQTT] 设备心跳处理成功: {device_id}")
                
                # 发布成功响应
                await self.publish_device_response(device_id, "heartbeat", {
                    "status": "ok",
                    "code": 0,
                    "server_time": beijing_now().isoformat()
                })

        except Exception as e:
            logger.error(f"[MQTT] 设备心跳处理异常: {e}", exc_info=True)
            await self.publish_device_response(device_id, "heartbeat", {
                "status": "error",
                "code": 500,
                "message": f"心跳处理失败: {str(e)}"
            })

    async def _handle_heartbeat_simple(self, topic: str, payload: dict) -> None:
        """处理简化格式的心跳 (traffic/heartbeat/{device_id})

        兼容格式:
        - 发送: traffic/heartbeat/{device_id} -> {"seq": 1, "timestamp": 1234567890}
        - 响应: traffic/heartbeat_response/{device_id} -> {"seq": 1, "timestamp": 1234567891}
        """
        # 提取设备ID: traffic/heartbeat/{device_id}
        parts = topic.split("/")
        device_id = parts[2] if len(parts) >= 3 else ""

        try:
            seq = payload.get("seq", 0)
            client_timestamp = payload.get("timestamp", 0)

            # 记录日志
            logger.info(f"[MQTT] 收到简化心跳: device={device_id}, seq={seq}")

            # 可选：自动注册设备
            async with AsyncSessionLocal() as db:
                device = await crud.device.get(db, device_id=device_id)
                if not device:
                    from app.schemas.device import DeviceCreate
                    device_data = DeviceCreate(
                        id=device_id,
                        device_name=f"设备_{device_id[:8]}",
                        device_type="hybrid",
                        communication_mode="mqtt"
                    )
                    await crud.device.create(db, obj_in=device_data)
                    logger.info(f"[MQTT] 简化心跳自动注册设备: {device_id}")

            # 发送响应到 traffic/heartbeat_response/{device_id}
            import time
            response_topic = f"traffic/heartbeat_response/{device_id}"
            response_payload = {
                "seq": seq,
                "timestamp": int(time.time())
            }

            await self.publish(response_topic, response_payload, qos=1)
            logger.info(f"[MQTT] 心跳响应已发送: {response_topic}")

        except Exception as e:
            logger.error(f"[MQTT] 简化心跳处理异常: {e}", exc_info=True)

    async def _handle_device_data(self, topic: str, payload: dict) -> None:
        """处理设备检测数据上报（使用 FlowBuffer 进行 5 分钟窗口缓存）"""
        device_id = self._extract_device_id(topic)
        
        try:
            # 注册设备与路口的关联
            device_name = payload.get("device_name")
            managed_intersections = payload.get("managed_intersections", [])
            
            # 解析检测数据
            detections_data = payload.get("detections", [])
            
            # 实时处理计数器
            realtime_count = 0
            
            for det in detections_data:
                intersection_id = det.get("intersection_id")
                camera_id = det.get("camera_id")
                detection_data = det.get("detection_data", {})

                # 注册设备关联
                if intersection_id:
                    flow_buffer_service.register_device(
                        device_id=device_id,
                        intersection_id=intersection_id,
                        device_name=device_name
                    )

                # 提取车辆数据（批量统计数据）
                vehicle_data = {
                    "speed": detection_data.get("avg_speed", 45.0),
                    "congestion_level": detection_data.get("congestion_level", 0.0),
                    "total_count": detection_data.get("total_count", 1),
                    "vehicle_types": detection_data.get("vehicle_types", {}),
                    "per_road": detection_data.get("per_road", {})
                }

                # 通过 FlowBuffer 处理（实时 + 窗口聚合）
                flow_buffer_service.process_detection(
                    intersection_id=intersection_id,
                    camera_id=camera_id,
                    vehicle_data=vehicle_data,
                    device_id=device_id,
                    device_name=device_name
                )
                realtime_count += 1
            
            logger.info(
                f"[MQTT] 设备数据上报: {device_id}, "
                f"实时处理 {realtime_count} 条, "
                f"intersections={len(set(d.get('intersection_id') for d in detections_data))}"
            )
            
            # 发布成功响应
            await self.publish_device_response(device_id, "data", {
                "status": "ok",
                "code": 0,
                "realtime_count": realtime_count,
                "window_mode": "5min",
                "server_time": beijing_now().isoformat()
            })
            
        except Exception as e:
            logger.error(f"[MQTT] 设备数据处理异常: {e}", exc_info=True)
            await self.publish_device_response(device_id, "data", {
                "status": "error",
                "code": 500,
                "message": f"数据处理失败: {str(e)}"
            })

    async def _handle_device_result(self, topic: str, payload: dict) -> None:
        """处理设备执行结果上报"""
        device_id = self._extract_device_id(topic)
        
        try:
            async with AsyncSessionLocal() as db:
                # 记录指令执行结果
                command = payload.get("command")
                result_status = payload.get("status", "success")
                
                await crud.device.log_communication(
                    db,
                    device_id=device_id,
                    log_type="control",
                    direction="uplink",
                    command=command,
                    payload=payload,
                    result=result_status
                )
                
                logger.info(f"[MQTT] 设备执行结果: {device_id}, command={command}, status={result_status}")
                
        except Exception as e:
            logger.error(f"[MQTT] 设备结果处理异常: {e}", exc_info=True)

    async def _handle_device_incident(self, topic: str, payload: dict) -> None:
        """处理设备事故报警上报（支持图片）"""
        device_id = self._extract_device_id(topic)
        
        try:
            async with AsyncSessionLocal() as db:
                from app.models.incident import Incident, IncidentImage
                from app.services.signal_decision import SignalDecisionService
                
                # 获取 intersection_id，如果没有则尝试通过 road_id 查询
                intersection_id = payload.get("intersection_id")
                road_id = payload.get("road_id")
                
                if not intersection_id and road_id:
                    # 尝试通过 road_id 直接查询道路
                    from sqlalchemy import select
                    from app.models.intersection import Road
                    result = await db.execute(select(Road).where(Road.id == road_id))
                    road = result.scalars().first()
                    if road:
                        intersection_id = road.start_intersection_id or road.end_intersection_id
                
                if not intersection_id:
                    logger.warning(f"[MQTT] 事故上报缺少 intersection_id: {device_id}")
                    await self.publish_device_response(device_id, "incident", {
                        "status": "error",
                        "code": 400,
                        "message": "缺少 intersection_id 字段"
                    })
                    return
                
                # 创建事故记录
                incident = Incident(
                    intersection_id=intersection_id,
                    road_id=road_id,
                    incident_type=payload.get("incident_type"),
                    severity=payload.get("severity", "medium"),
                    latitude=payload.get("latitude"),
                    longitude=payload.get("longitude"),
                    description=payload.get("description"),
                    source="device",
                    start_time=datetime.now()
                )
                db.add(incident)
                await db.flush()  # 获取 incident.id

                # 处理图片
                image_ids = []
                camera_id = payload.get("camera_id")

                # 1. 处理 images 列表（Base64）
                images_list = payload.get("images", [])
                for idx, img_data in enumerate(images_list):
                    if isinstance(img_data, dict) and img_data.get("base64"):
                        image_result = await self._save_mqtt_image(
                            db=db,
                            incident_id=incident.id,
                            base64_data=img_data["base64"],
                            file_name=img_data.get("file_name", f"mqtt_incident_{idx}.jpg"),
                            camera_id=img_data.get("camera_id", camera_id)
                        )
                        if image_result:
                            image_ids.append(str(image_result["id"]))

                # 2. 处理 image_base64 列表
                image_base64_list = payload.get("image_base64", [])
                for idx, base64_data in enumerate(image_base64_list):
                    image_result = await self._save_mqtt_image(
                        db=db,
                        incident_id=incident.id,
                        base64_data=base64_data,
                        file_name=f"mqtt_incident_{idx}.jpg",
                        camera_id=camera_id
                    )
                    if image_result:
                        image_ids.append(str(image_result["id"]))

                # 3. 处理 image_urls 列表
                image_urls = payload.get("image_urls", [])
                for url in image_urls:
                    image_record = IncidentImage(
                        id=uuid.uuid4(),
                        incident_id=incident.id,
                        file_name=url.split("/")[-1] if "/" in url else url,
                        file_path="",
                        file_url=url,
                        camera_id=camera_id
                    )
                    db.add(image_record)
                    image_ids.append(str(image_record.id))

                await db.commit()
                
                logger.info(
                    f"[MQTT] 事故报警: device={device_id}, "
                    f"intersection={payload.get('intersection_id')}, "
                    f"type={payload.get('incident_type')}, "
                    f"images={len(image_ids)}"
                )

                # 生成信号响应
                incidents = await crud.incident.get_active_by_intersection(
                    db, payload.get("intersection_id")
                )
                incident_dicts = [
                    {
                        "id": str(i.id),
                        "incident_type": i.incident_type,
                        "severity": i.severity,
                        "road_id": i.road_id
                    }
                    for i in incidents
                ]
                
                vehicles = await crud.emergency_vehicle.get_approaching(
                    db, payload.get("intersection_id")
                )
                vehicle_dicts = [
                    {"id": str(v.id), "vehicle_type": v.vehicle_type, "road_id": v.road_id}
                    for v in vehicles
                ]
                
                # 发送到设备
                from app.services.device_communication import DeviceCommunicationService
                service = SignalDecisionService()
                commands = await service.decide_signals(
                    payload.get("intersection_id"), [], incident_dicts, vehicle_dicts
                )
                
                comm_service = DeviceCommunicationService()
                signal_adjusted = False
                for cmd in commands:
                    success = await comm_service.send_signal(cmd)
                    if success:
                        signal_adjusted = True

                # 发布响应
                await self.publish_device_response(device_id, "incident", {
                    "status": "ok",
                    "code": 0,
                    "incident_id": str(incident.id),
                    "image_ids": image_ids,
                    "image_count": len(image_ids),
                    "signal_adjusted": signal_adjusted,
                    "message": "事故已记录"
                })
                
        except Exception as e:
            logger.error(f"[MQTT] 事故处理异常: {e}", exc_info=True)
            await self.publish_device_response(device_id, "incident", {
                "status": "error",
                "code": 500,
                "message": f"事故处理失败: {str(e)}"
            })

    async def _save_mqtt_image(
        self, db, incident_id, base64_data: str, file_name: str, camera_id: str = None
    ):
        """保存 MQTT 消息中的 Base64 图片"""
        from app.models.incident import IncidentImage
        from app.core.config import settings
        import base64
        import hashlib
        import os
        import uuid
        
        try:
            if "," in base64_data:
                base64_data = base64_data.split(",")[1]
            
            image_bytes = base64.b64decode(base64_data)
            file_size = len(image_bytes)
            image_hash = hashlib.sha256(image_bytes).hexdigest()
            
            file_ext = file_name.split(".")[-1] if "." in file_name else "jpg"
            unique_name = f"{incident_id}_{uuid.uuid4().hex[:8]}.{file_ext}"
            upload_dir = os.path.join(os.getcwd(), "uploads", "incidents")
            os.makedirs(upload_dir, exist_ok=True)
            file_path = os.path.join(upload_dir, unique_name)
            
            with open(file_path, "wb") as f:
                f.write(image_bytes)
            
            server_host = getattr(settings, "SERVER_HOST", "http://localhost:8000")
            file_url = f"{server_host}/api/v1/device-data/images/{incident_id}/{unique_name}"
            
            image_record = IncidentImage(
                id=uuid.uuid4(),
                incident_id=incident_id,
                file_name=file_name,
                file_path=file_path,
                file_url=file_url,
                file_size=file_size,
                mime_type=f"image/{file_ext if file_ext != 'jpg' else 'jpeg'}",
                image_hash=image_hash,
                camera_id=camera_id
            )
            db.add(image_record)
            await db.flush()
            
            logger.info(f"[MQTT] 图片已保存: {file_name}, size={file_size}")
            return {"id": image_record.id, "file_url": file_url}
        except Exception as e:
            logger.error(f"[MQTT] 图片保存失败: {e}")
            return None

    def _extract_device_id(self, topic: str) -> str:
        """从主题中提取设备ID"""
        parts = topic.split("/")
        if len(parts) >= 3:
            return parts[2]  # traffic/device/{device_id}/xxx
        return ""

    async def publish_device_response(
        self, 
        device_id: str, 
        response_type: str, 
        payload: dict
    ) -> bool:
        """向设备发布响应消息
        
        优先使用全局 mqtt_publisher，如果不可用则使用自身的连接。
        Topic 格式: traffic/device/{device_id}/{response_type}/response
        例如: traffic/device/DEV_001/register/response
        """
        topic = f"traffic/device/{device_id}/{response_type}/response"
        
        # 优先使用全局发布器
        global mqtt_publisher
        if mqtt_publisher and await mqtt_publisher.publish(topic, payload):
            return True
        
        # 降级到自身连接
        return await self.publish(topic, payload)

    async def publish(self, topic: str, payload: dict, qos: int = 1) -> bool:
        """发布 MQTT 消息"""
        if not self._client or not self._connected:
            logger.warning(f"[MQTT] 未连接，无法发布消息到 {topic}")
            return False

        try:
            message = json.dumps(payload, default=str)
            await self._client.publish(topic, message, qos=qos)
            logger.debug(f"[MQTT] 已发布响应到 {topic}")
            return True
        except Exception as e:
            logger.error(f"[MQTT] 发布响应失败: {e}")
            return False


class MQTTPublisher:
    """
    MQTT 消息发布器
    
    用于向设备下发控制指令和信号调整命令。
    """

    def __init__(
        self,
        broker_url: str = "mqtt://emqx:1883",
        client_id: str = "server_mqtt_publisher"
    ):
        self.broker_url = broker_url.replace("mqtt://", "")
        self.client_id = client_id
        self._client: Optional[aiomqtt.Client] = None
        self._connected = False

    async def connect(self) -> bool:
        """连接 MQTT Broker"""
        try:
            # 解析 broker URL 获取 hostname 和 port
            match = re.match(r'([^:]+):(\d+)', self.broker_url)
            if match:
                hostname = match.group(1)
                port = int(match.group(2))
            else:
                hostname = self.broker_url
                port = 1883
            
            self._client = aiomqtt.Client(
                hostname=hostname,
                port=port,
                identifier=self.client_id,
                clean_session=True
            )
            await asyncio.wait_for(
                self._client.__aenter__(),
                timeout=10.0
            )
            self._connected = True
            logger.info(f"[MQTT Publisher] 已连接到 {self.broker_url}")
            return True
        except Exception as e:
            logger.error(f"[MQTT Publisher] 连接失败: {e}")
            return False

    async def disconnect(self) -> None:
        """断开连接"""
        if self._client:
            try:
                await self._client.__aexit__(None, None, None)
            except Exception:
                pass
            self._client = None
            self._connected = False

    async def send_signal_command(
        self,
        device_id: str,
        intersection_id: str,
        road_id: str,
        adjust_signal: int,
        reason: str,
        priority: int = 5,
        valid_seconds: int = 300
    ) -> bool:
        """发送信号调整指令到设备"""
        topic = f"traffic/command/{device_id}"
        payload = {
            "command": "adjust_signal",
            "intersection_id": intersection_id,
            "road_id": road_id,
            "adjust_signal": adjust_signal,
            "reason": reason,
            "priority": priority,
            "valid_seconds": valid_seconds,
            "timestamp": beijing_now().isoformat()
        }
        return await self.publish(topic, payload, qos=2)

    async def send_control_command(
        self,
        device_id: str,
        command: str,
        params: Optional[dict] = None
    ) -> bool:
        """发送控制指令到设备"""
        topic = f"traffic/command/{device_id}"
        payload = {
            "command": command,
            "params": params or {},
            "timestamp": beijing_now().isoformat()
        }
        return await self.publish(topic, payload, qos=2)

    async def publish(self, topic: str, payload: dict, qos: int = 1, max_retries: int = 3) -> bool:
        """发布 MQTT 消息（带自动重连和重试）"""
        for attempt in range(max_retries):
            try:
                if not self._client or not self._connected:
                    logger.info(f"[MQTT Publisher] 尝试连接... (尝试 {attempt + 1}/{max_retries})")
                    if not await self.connect():
                        await asyncio.sleep(1)
                        continue
                
                message = json.dumps(payload, default=str)
                await self._client.publish(topic, message, qos=qos)
                logger.debug(f"[MQTT Publisher] 已发布消息到 {topic}")
                return True
            except Exception as e:
                logger.warning(f"[MQTT Publisher] 发布失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                self._connected = False
                if self._client:
                    try:
                        await self._client.__aexit__(None, None, None)
                    except:
                        pass
                    self._client = None
                if attempt < max_retries - 1:
                    await asyncio.sleep(1)
        
        logger.error(f"[MQTT Publisher] 消息发布失败: {topic}")
        return False


# 全局 MQTT 服务实例
mqtt_subscriber: Optional[MQTTSubscriber] = None
mqtt_publisher: Optional[MQTTPublisher] = None
_edge_llm_waiters: dict = {}


async def _aggregation_callback(aggregated_data: dict) -> None:
    """
    FlowBuffer 聚合数据回调：写入数据库
    
    当 5 分钟窗口到期时，FlowBuffer 会调用此函数将聚合数据写入数据库。
    """
    try:
        async with AsyncSessionLocal() as db:
            from app.models.vehicle import TrafficFlowData
            
            flow_data = TrafficFlowData(
                timestamp=aggregated_data.get("timestamp"),
                intersection_id=aggregated_data.get("intersection_id"),
                camera_id=aggregated_data.get("camera_id"),
                detection_data=aggregated_data.get("detection_data", {}),
                detection_metadata={
                    "source": "mqtt_buffered",
                    "window_aggregation": True,
                    "device_id": aggregated_data.get("metadata", {}).get("device_id"),
                    "device_name": aggregated_data.get("metadata", {}).get("device_name"),
                    "window_start": aggregated_data.get("metadata", {}).get("window_start"),
                    "window_end": aggregated_data.get("metadata", {}).get("window_end"),
                    "duration_minutes": aggregated_data.get("metadata", {}).get("duration_minutes"),
                }
            )
            db.add(flow_data)
            await db.commit()
            
            logger.info(
                f"[FlowBuffer] 数据库写入成功: {aggregated_data.get('intersection_id')}, "
                f"total={aggregated_data.get('detection_data', {}).get('total_count', 0)}"
            )
    except Exception as e:
        logger.error(f"[FlowBuffer] 数据库写入失败: {e}", exc_info=True)


async def init_mqtt_services() -> tuple:
    """
    初始化 MQTT 服务
    
    返回:
        (mqtt_subscriber, mqtt_publisher)
    """
    global mqtt_subscriber, mqtt_publisher

    # 注册 FlowBuffer 聚合回调（5分钟窗口到期时写入数据库）
    flow_buffer_service.add_aggregation_callback(_aggregation_callback)
    await flow_buffer_service.start_timer()
    logger.info("✅ FlowBuffer 定时器已启动")

    broker_url = getattr(settings, 'MQTT_BROKER_URL', 'mqtt://emqx:1883')

    # 初始化订阅器
    mqtt_subscriber = MQTTSubscriber(
        broker_url=broker_url,
        client_id="server_mqtt_gateway"
    )
    connected = await mqtt_subscriber.connect()
    if connected:
        logger.info("✅ MQTT 订阅服务初始化成功")
    else:
        logger.warning("⚠️ MQTT 订阅服务初始化失败，将使用 HTTP API")

    # 初始化发布器
    mqtt_publisher = MQTTPublisher(
        broker_url=broker_url,
        client_id="server_mqtt_publisher"
    )
    connected = await mqtt_publisher.connect()
    if connected:
        logger.info("✅ MQTT 发布服务初始化成功")
    else:
        logger.warning("⚠️ MQTT 发布服务初始化失败，将使用 HTTP API")

    return mqtt_subscriber, mqtt_publisher


async def shutdown_mqtt_services() -> None:
    """关闭 MQTT 服务"""
    global mqtt_subscriber, mqtt_publisher

    # 停止 FlowBuffer 定时器
    await flow_buffer_service.stop_timer()
    
    # 强制结算所有缓冲数据
    flow_buffer_service.flush_all()
    logger.info("[FlowBuffer] 所有缓冲数据已强制结算")

    if mqtt_subscriber:
        await mqtt_subscriber.disconnect()
        mqtt_subscriber = None

    if mqtt_publisher:
        await mqtt_publisher.disconnect()
        mqtt_publisher = None

    logger.info("MQTT 服务已关闭")


async def start_mqtt_listener() -> Optional[asyncio.Task]:
    """启动 MQTT 消息监听（后台任务）"""
    global mqtt_subscriber
    
    if mqtt_subscriber and mqtt_subscriber._connected:
        task = asyncio.create_task(mqtt_subscriber.start_listening())
        logger.info("MQTT 监听任务已启动")
        return task
    else:
        logger.warning("MQTT 订阅器未连接，无法启动监听")
        return None


async def send_command_to_device(
    device_id: str,
    command: str,
    params: Optional[dict] = None
) -> bool:
    """
    向指定设备发送控制指令
    
    Args:
        device_id: 设备ID
        command: 命令类型 (adjust_signal/restart/reset/upgrade/config)
        params: 命令参数
    
    Returns:
        是否发送成功
    """
    global mqtt_publisher
    
    if mqtt_publisher:
        return await mqtt_publisher.send_control_command(device_id, command, params)
    
    logger.warning(f"[MQTT] 无法发送指令到 {device_id}: MQTT publisher 未初始化")
    return False


async def request_edge_llm(
    device_id: str,
    messages: list,
    timeout: float = 12.0,
    max_tokens: int = 256,
    temperature: float = 0.4,
) -> dict:
    """通过MQTT请求板端LLM并等待对应响应。"""
    request_id = uuid.uuid4().hex
    future = asyncio.get_running_loop().create_future()
    _edge_llm_waiters[request_id] = future
    try:
        sent = await send_command_to_device(
            device_id,
            "edge_llm_query",
            {
                "request_id": request_id,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        )
        if not sent:
            raise RuntimeError("板端LLM命令发送失败")
        return await asyncio.wait_for(future, timeout=timeout)
    finally:
        _edge_llm_waiters.pop(request_id, None)
