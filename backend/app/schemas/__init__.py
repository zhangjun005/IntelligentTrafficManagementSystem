"""
Pydantic模式模块
"""
from .user import Token, TokenData, User, UserCreate, LoginRequest
from .intersection import (
    Camera, CameraCreate, CameraUpdate,
    Intersection, IntersectionCreate, IntersectionUpdate,
    Road, RoadCreate, RoadUpdate,
    Lane, LaneCreate, LaneUpdate
)
from .intersection_data_source import (
    IntersectionDataSource,
    IntersectionDataSourceCreate,
    IntersectionDataSourceUpdate,
    IntersectionDataSourceWithIntersection
)
from .vehicle import (
    Vehicle, VehicleCreate, VehicleUpdate,
    TrafficFlowData, TrafficFlowDataCreate,
    VehiclePassage, VehiclePassageCreate,
    BulkVehicleCreate, BulkTrafficFlowDataCreate,
    VehicleStatistics, TrafficStatistics
)
from .incident import (
    Incident, IncidentCreate, IncidentUpdate, IncidentResolve,
    IncidentImageResponse, IncidentImageCreate, ImageUploadRequest, ImageUploadResponse
)
from .emergency_vehicle import (
    EmergencyVehicle, EmergencyVehicleCreate, EmergencyVehicleUpdate
)
from .signal_control import (
    SignalCommand, SignalCommandCreate, SignalCommandResponse,
    SignalControlConfig, SignalControlConfigCreate, SignalControlConfigUpdate
)
from .device import (
    DeviceResponse, DeviceListResponse, DeviceCreate, DeviceUpdate,
    DeviceStatusUpdate, DeviceRegisterRequest, DeviceHeartbeatRequest,
    DeviceIntersectionCreate, DeviceIntersectionUpdate, DeviceIntersectionResponse,
    RTSPStreamCreate, RTSPStreamUpdate, RTSPStreamResponse,
    DeviceFlowUpdateRequest, DetectionData, SingleDetection,
    DeviceCommunicationLogResponse, DeviceControlCommand, DeviceControlResponse,
    OTAUpdateRequest, OTAUpdateResponse,
    DeviceRoadMappingCreate, DeviceRoadMappingUpdate, DeviceRoadMappingResponse
)
