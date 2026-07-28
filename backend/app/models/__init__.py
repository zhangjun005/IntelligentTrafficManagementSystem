"""
模型模块初始化
"""
from .intersection import Camera, Intersection, Lane, Road
from .user import User
from .vehicle import TrafficFlowData, Vehicle, VehiclePassage
from .simulator_config import SimulatorConfig, SimulatorStatus
from .intersection_data_source import IntersectionDataSource
from .incident import Incident
from .emergency_vehicle import EmergencyVehicle
from .emergency_plan import EmergencyPlan, PlanActivationLog
from .signal_control import SignalCommand, SignalControlConfig
from .device import Device, DeviceIntersection, DeviceRTSPStream, DeviceCommunicationLog, DeviceCommand
from .static_video import StaticVideo
from .broadcast import BroadcastRecord
from .agent_session import AgentSession
from .agent_report import AgentReport
from .system_prompt import SystemPrompt

# 导入所有模型以便Alembic能发现它们
__all__ = [
    "User",
    "Intersection",
    "Road",
    "Lane",
    "Camera",
    "Vehicle",
    "TrafficFlowData",
    "VehiclePassage",
    "SimulatorConfig",
    "SimulatorStatus",
    "IntersectionDataSource",
    "Incident",
    "EmergencyVehicle",
    "EmergencyPlan",
    "PlanActivationLog",
    "SignalCommand",
    "SignalControlConfig",
    "Device",
    "DeviceIntersection",
    "DeviceRTSPStream",
    "DeviceCommunicationLog",
    "DeviceCommand",
    "StaticVideo",
    "BroadcastRecord",
]
