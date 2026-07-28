"""
设备通信服务

支持 HTTP 命令轮询和模拟两种通信模式。
HTTP 模式下命令统一落到 device_commands 队列，由开发板主动轮询获取。
MQTT/TCP 模式已废弃 (2026-07-21)，相关代码已清除。
"""
import logging
from typing import Optional, Protocol, Dict

from app.db.session import AsyncSessionLocal
from app.core.config import settings
from app.services.device_command_service import device_command_service
from app.services.signal_decision import SignalCommand
from app.utils.time import beijing_now

logger = logging.getLogger(__name__)


class DeviceProtocol(Protocol):
    """设备通信协议接口"""

    async def connect(self) -> bool:
        """连接设备"""
        ...

    async def disconnect(self) -> None:
        """断开连接"""
        ...

    async def send_signal(self, command: SignalCommand) -> bool:
        """发送信号指令"""
        ...

    async def get_device_status(self) -> dict:
        """获取设备状态"""
        ...


class SimulatedCommunicator:
    """模拟通信器 (开发/测试用)"""

    async def connect(self) -> bool:
        logger.info("[Simulated] 已连接 (模拟)")
        return True

    async def disconnect(self) -> None:
        logger.info("[Simulated] 已断开 (模拟)")

    async def send_signal(self, command: SignalCommand) -> bool:
        logger.info(
            f"[SIMULATED SIGNAL] "
            f"intersection={command.intersection_id}, "
            f"road_id={command.road_id}, "
            f"adjust_signal={command.adjust_signal}, "
            f"reason={command.reason}, "
            f"source={command.source}, "
            f"priority={command.priority}, "
            f"valid_seconds={command.valid_seconds}"
        )
        return True

    async def get_device_status(self) -> dict:
        return {
            "status": "online",
            "mode": "simulated",
            "last_update": beijing_now().isoformat()
        }


class HTTPDeviceCommunicator:
    """基于 HTTP 轮询命令队列的设备通信"""

    async def connect(self) -> bool:
        return True

    async def disconnect(self) -> None:
        return None

    async def send_signal(self, command: SignalCommand) -> bool:
        try:
            async with AsyncSessionLocal() as db:
                queued = await device_command_service.create_signal_command(
                    db,
                    signal_command=command,
                    log_result="queued"
                )
                return queued is not None
        except Exception as e:
            logger.error(f"[HTTP Queue] 信号命令入队失败: {e}", exc_info=True)
            return False

    async def send_control_command(
        self,
        device_id: str,
        command: str,
        params: Optional[Dict] = None,
    ) -> bool:
        try:
            async with AsyncSessionLocal() as db:
                queued = await device_command_service.create_command(
                    db,
                    device_id=device_id,
                    command=command,
                    params=params or {},
                    log_result="queued"
                )
                return queued is not None
        except Exception as e:
            logger.error(f"[HTTP Queue] 控制命令入队失败: {e}", exc_info=True)
            return False

    async def get_device_status(self) -> dict:
        return {
            "status": "online",
            "mode": "http",
            "transport": "device_commands_polling",
            "last_update": beijing_now().isoformat()
        }


class DeviceCommunicationService:
    """设备通信服务管理器 (HTTP 模式)"""

    def __init__(self, mode: str = None):
        if mode is None:
            mode = settings.DEVICE_COMMUNICATION_MODE
        self.mode = mode
        self._communicator: DeviceProtocol = self._create_communicator()

    def _create_communicator(self) -> DeviceProtocol:
        if self.mode == "http":
            return HTTPDeviceCommunicator()
        return SimulatedCommunicator()

    async def connect(self) -> bool:
        return await self._communicator.connect()

    async def disconnect(self) -> None:
        await self._communicator.disconnect()

    async def send_signal(self, command: SignalCommand) -> bool:
        return await self._communicator.send_signal(command)

    async def send_signals(self, commands: list) -> dict:
        results = {
            "total": len(commands),
            "success": 0,
            "failed": 0,
            "details": []
        }
        for cmd in commands:
            success = await self.send_signal(cmd)
            if success:
                results["success"] += 1
            else:
                results["failed"] += 1
            results["details"].append({
                "intersection_id": cmd.intersection_id,
                "road_id": cmd.road_id,
                "success": success
            })
        return results

    async def get_device_status(self) -> dict:
        return await self._communicator.get_device_status()

    async def send_clear_signal(self, intersection_id: str, road_id: str = None) -> bool:
        if road_id:
            command = SignalCommand(
                intersection_id=intersection_id,
                road_id=road_id,
                adjust_signal=0,
                reason="恢复正常",
                source="system",
                priority=1,
                valid_seconds=0
            )
            return await self.send_signal(command)
        else:
            logger.info(f"[Device] 清除路口 {intersection_id} 的所有信号")
            return True

    async def send_control_command(
        self,
        device_id: str,
        command: str,
        params: dict = None
    ) -> bool:
        if self.mode == "http":
            communicator = self._communicator
            if hasattr(communicator, "send_control_command"):
                return await communicator.send_control_command(device_id, command, params)
            return False
        logger.info(
            f"[SIMULATED CONTROL] device={device_id}, command={command}, params={params}"
        )
        return True


# 全局服务实例 (默认 HTTP 模式)
_default_mode = settings.DEVICE_COMMUNICATION_MODE
device_communication_service = DeviceCommunicationService(mode=_default_mode)
