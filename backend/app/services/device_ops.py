"""
设备运维服务

提供设备运维相关功能：
- 健康评分计算
- 运维操作管理
- 设备状态聚合
- 告警管理
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from enum import Enum

from app.core.config import settings

logger = logging.getLogger(__name__)


class HealthLevel(str, Enum):
    """健康等级"""
    EXCELLENT = "excellent"  # 90-100
    GOOD = "good"           # 70-89
    WARNING = "warning"      # 50-69
    DANGER = "danger"       # 30-49
    CRITICAL = "critical"   # 0-29


class DeviceOpsService:
    """设备运维服务"""

    # 运维操作类型
    OPERATIONS = {
        "restart": {
            "name": "重启进程",
            "description": "重启设备上的主程序进程",
            "icon": "Refresh",
            "confirm": True,
            "timeout": 60
        },
        "reboot": {
            "name": "重启设备",
            "description": "重启整个设备系统",
            "icon": "RefreshLeft",
            "confirm": True,
            "timeout": 120
        },
        "view_log": {
            "name": "查看日志",
            "description": "获取设备最近的日志",
            "icon": "Document",
            "confirm": False,
            "timeout": 30
        },
        "check_process": {
            "name": "检查进程",
            "description": "检查关键进程状态",
            "icon": "Monitor",
            "confirm": False,
            "timeout": 30
        },
        "sync_time": {
            "name": "同步时间",
            "description": "同步设备系统时间",
            "icon": "Timer",
            "confirm": False,
            "timeout": 30
        },
        "clear_cache": {
            "name": "清理缓存",
            "description": "清理设备缓存文件",
            "icon": "Delete",
            "confirm": True,
            "timeout": 60
        },
        "check_network": {
            "name": "网络检测",
            "description": "检测设备网络连接状态",
            "icon": "Connection",
            "confirm": False,
            "timeout": 30
        },
        "pull_code": {
            "name": "拉取代码",
            "description": "从远程仓库拉取最新代码",
            "icon": "Download",
            "confirm": True,
            "timeout": 300
        },
        "start_detection": {
            "name": "启动检测",
            "description": "启动路口交通流量检测",
            "icon": "VideoPlay",
            "confirm": False,
            "timeout": 30
        },
        "stop_detection": {
            "name": "停止检测",
            "description": "停止路口交通流量检测",
            "icon": "VideoPause",
            "confirm": True,
            "timeout": 30
        }
    }

    # 关键进程列表（设备应该运行的进程）
    CRITICAL_PROCESSES = [
        "traffic_monitor",
        "mqtt_client",
        "signal_control",
        "main"
    ]

    def __init__(self):
        # 待办：运维任务记录（后续可存入数据库）
        self._operation_tasks: Dict[str, Dict] = {}

    def calculate_health_score(
        self,
        device: Any,
        check_timeout: bool = True
    ) -> Dict[str, Any]:
        """
        计算设备健康评分

        评分规则：
        - 基础分: 100
        - 心跳超时 (-20)
        - CPU 温度 > 70°C (-15)
        - CPU 使用率 > 90% (-10)
        - 内存使用率 > 90% (-10)
        - 磁盘使用率 > 85% (-10)
        - 电源异常 (-15)
        - 进程异常 (-10)
        - 信号强度 < -90dBm (-10)

        Args:
            device: 设备对象
            check_timeout: 是否检查心跳超时

        Returns:
            包含 score, level, issues 的字典
        """
        score = 100
        issues = []

        if device.status == "offline":
            return {
                "score": 0,
                "level": HealthLevel.CRITICAL.value,
                "issues": ["设备离线"],
                "device_id": device.id,
                "last_check": datetime.now().isoformat(),
            }
        if device.status == "error":
            score = 20
            issues.append("设备状态异常")

        # 1. 检查心跳超时
        if check_timeout and device.last_heartbeat:
            timeout_seconds = (datetime.now() - device.last_heartbeat).total_seconds()
            if timeout_seconds > settings.DEVICE_OFFLINE_TIMEOUT_SECONDS:
                score -= 20
                issues.append(f"心跳超时 ({int(timeout_seconds)}秒)")

        # 2. 检查温度
        if device.cpu_temp:
            if device.cpu_temp > 80:
                score -= 20
                issues.append(f"温度过高: {device.cpu_temp}°C")
            elif device.cpu_temp > 70:
                score -= 15
                issues.append(f"温度偏高: {device.cpu_temp}°C")

        # 3. 检查 CPU 使用率
        if device.cpu_usage:
            if device.cpu_usage > 90:
                score -= 15
                issues.append(f"CPU过载: {device.cpu_usage}%")
            elif device.cpu_usage > 80:
                score -= 10
                issues.append(f"CPU偏高: {device.cpu_usage}%")

        # 4. 检查内存使用率
        if device.memory_usage:
            if device.memory_usage > 90:
                score -= 15
                issues.append(f"内存不足: {device.memory_usage}%")
            elif device.memory_usage > 80:
                score -= 10
                issues.append(f"内存偏高: {device.memory_usage}%")

        # 5. 检查磁盘使用率
        if device.disk_usage:
            if device.disk_usage > 90:
                score -= 15
                issues.append(f"磁盘不足: {device.disk_usage}%")
            elif device.disk_usage > 85:
                score -= 10
                issues.append(f"磁盘偏高: {device.disk_usage}%")

        # 6. 检查电源状态
        if device.power_status and device.power_status not in ["normal", "ok", "online"]:
            score -= 15
            issues.append(f"电源异常: {device.power_status}")

        # 7. 检查信号强度
        if device.signal_strength:
            if device.signal_strength < -90:
                score -= 10
                issues.append(f"信号弱: {device.signal_strength}dBm")

        # 8. 检查进程状态（如果设备上报了进程信息）
        extra_info = device.extra_info or {}
        processes = extra_info.get("processes", [])
        if processes:
            stopped_critical = []
            for proc in processes:
                proc_name = proc.get("name", "")
                proc_status = proc.get("status", "")
                if proc_name in self.CRITICAL_PROCESSES and proc_status != "running":
                    stopped_critical.append(proc_name)

            if stopped_critical:
                score -= 10
                issues.append(f"进程异常: {', '.join(stopped_critical)}")

        # 确保分数在 0-100 范围内
        score = max(0, min(100, score))

        # 确定健康等级
        if score >= 90:
            level = HealthLevel.EXCELLENT
        elif score >= 70:
            level = HealthLevel.GOOD
        elif score >= 50:
            level = HealthLevel.WARNING
        elif score >= 30:
            level = HealthLevel.DANGER
        else:
            level = HealthLevel.CRITICAL

        return {
            "score": score,
            "level": level.value,
            "issues": issues,
            "device_id": device.id,
            "last_check": datetime.now().isoformat()
        }

    def get_device_status_summary(self, device: Any) -> Dict[str, Any]:
        """
        获取设备状态摘要

        Args:
            device: 设备对象

        Returns:
            设备状态摘要
        """
        health = self.calculate_health_score(device)

        # 计算运行时间
        uptime_str = "未知"
        if device.uptime_seconds:
            days = device.uptime_seconds // 86400
            hours = (device.uptime_seconds % 86400) // 3600
            minutes = (device.uptime_seconds % 3600) // 60
            if days > 0:
                uptime_str = f"{days}天 {hours}小时"
            elif hours > 0:
                uptime_str = f"{hours}小时 {minutes}分钟"
            else:
                uptime_str = f"{minutes}分钟"

        # 获取进程信息
        extra_info = device.extra_info or {}
        processes = extra_info.get("processes", [])

        # 获取代码版本
        code_version = extra_info.get("code_version") or device.firmware_version
        code_commit = extra_info.get("code_commit", "")
        code_branch = extra_info.get("code_branch", "")

        return {
            "device_id": device.id,
            "device_name": device.device_name or device.id,
            "status": device.status,
            "health_score": health["score"],
            "health_level": health["level"],
            "health_issues": health["issues"],
            "uptime": uptime_str,
            "uptime_seconds": device.uptime_seconds,
            "cpu_temp": device.cpu_temp,
            "cpu_usage": device.cpu_usage,
            "memory_usage": device.memory_usage,
            "disk_usage": device.disk_usage,
            "power_status": device.power_status,
            "signal_strength": device.signal_strength,
            "ip_address": device.ip_address,
            "last_heartbeat": device.last_heartbeat.isoformat() if device.last_heartbeat else None,
            "code_version": code_version,
            "code_commit": code_commit,
            "code_branch": code_branch,
            "process_count": len(processes),
            "processes": processes[:10] if processes else [],  # 最多显示10个
            "last_check": datetime.now().isoformat()
        }

    def get_available_operations(self) -> List[Dict[str, Any]]:
        """获取可用的运维操作列表"""
        return [
            {
                "id": op_id,
                "name": op["name"],
                "description": op["description"],
                "icon": op["icon"],
                "confirm_required": op["confirm"],
                "timeout": op["timeout"]
            }
            for op_id, op in self.OPERATIONS.items()
        ]

    def create_operation_task(
        self,
        device_id: str,
        operation: str,
        operator: str = "system",
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        创建运维任务

        Args:
            device_id: 设备ID
            operation: 操作类型
            operator: 操作者
            params: 操作参数

        Returns:
            任务信息
        """
        task_id = str(uuid.uuid4())

        task = {
            "task_id": task_id,
            "device_id": device_id,
            "operation": operation,
            "operator": operator,
            "params": params or {},
            "status": "pending",  # pending, sending, executing, completed, failed
            "progress": 0,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "completed_at": None,
            "result": None,
            "error": None
        }

        self._operation_tasks[task_id] = task
        logger.info(f"创建运维任务: {task_id} - {device_id}/{operation}")

        return task

    def update_task_status(
        self,
        task_id: str,
        status: str,
        progress: int = None,
        result: str = None,
        error: str = None
    ) -> Optional[Dict]:
        """更新任务状态"""
        if task_id not in self._operation_tasks:
            return None

        task = self._operation_tasks[task_id]
        task["status"] = status
        task["updated_at"] = datetime.now().isoformat()

        if progress is not None:
            task["progress"] = progress

        if result is not None:
            task["result"] = result

        if error is not None:
            task["error"] = error

        if status in ["completed", "failed"]:
            task["completed_at"] = datetime.now().isoformat()

        return task

    def get_task(self, task_id: str) -> Optional[Dict]:
        """获取任务信息"""
        return self._operation_tasks.get(task_id)

    def get_device_tasks(
        self,
        device_id: str,
        limit: int = 10
    ) -> List[Dict]:
        """获取设备的最近运维任务"""
        tasks = [
            t for t in self._operation_tasks.values()
            if t["device_id"] == device_id
        ]
        # 按时间倒序
        tasks.sort(key=lambda x: x["created_at"], reverse=True)
        return tasks[:limit]

    def build_mqtt_command(
        self,
        device_id: str,
        task_id: str,
        operation: str,
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        构建 MQTT 运维命令

        Args:
            device_id: 设备ID
            task_id: 任务ID
            operation: 操作类型
            params: 操作参数

        Returns:
            MQTT 命令负载
        """
        command_map = {
            "restart": "restart_process",
            "reboot": "system_reboot",
            "view_log": "get_log",
            "check_process": "list_processes",
            "sync_time": "sync_ntp",
            "clear_cache": "clear_temp",
            "check_network": "network_diag",
            "pull_code": "git_pull",
            "start_detection": "start_traffic_detection",
            "stop_detection": "stop_traffic_detection"
        }

        command_type = command_map.get(operation, operation)

        payload = {
            "command": "operate",
            "operation": command_type,
            "task_id": task_id,
            "params": params or {},
            "timestamp": datetime.now().isoformat()
        }

        return payload

    def parse_operation_result(
        self,
        device_id: str,
        payload: Dict
    ) -> Optional[Dict]:
        """
        解析设备运维结果

        Args:
            device_id: 设备ID
            payload: 设备返回的负载

        Returns:
            解析结果
        """
        task_id = payload.get("task_id")
        if not task_id:
            return None

        status = payload.get("status", "unknown")
        output = payload.get("output", "")
        error = payload.get("error")

        # 更新任务状态
        if status == "success":
            self.update_task_status(task_id, "completed", 100, output)
        elif status == "failed":
            self.update_task_status(task_id, "failed", error=error or "未知错误")
        elif status == "executing":
            progress = payload.get("progress", 0)
            self.update_task_status(task_id, "executing", progress)

        return self.get_task(task_id)


# 全局实例
device_ops_service = DeviceOpsService()
