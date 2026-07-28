"""
API路由聚合
"""
from fastapi import APIRouter

from app.api.api_v1.endpoints import (
    auth, intersection, road, vehicle, camera, lane, traffic, users, simulator,
    prediction, intersection_data_source, incident, signal_control, device,
    emergency_vehicle, ai, video, device_data, static_video, broadcast,
    agent, device_ops, flow_cache, command_api, plate, edge, cache_monitor
)

api_router = APIRouter()

# 包含各个模块的路由
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(intersection.router, prefix="/intersections", tags=["intersections"])
api_router.include_router(intersection_data_source.router, prefix="/intersection-sources", tags=["intersection-sources"])
api_router.include_router(road.router, prefix="/roads", tags=["roads"])
api_router.include_router(vehicle.router, prefix="/vehicles", tags=["vehicles"])
api_router.include_router(camera.router, prefix="/cameras", tags=["cameras"])
api_router.include_router(lane.router, prefix="/lanes", tags=["lanes"])
api_router.include_router(traffic.router, prefix="/traffic", tags=["traffic"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(simulator.router, prefix="/simulator", tags=["simulator"])
api_router.include_router(prediction.router, prefix="/predict", tags=["prediction"])
api_router.include_router(incident.router, prefix="/incidents", tags=["incidents"])
api_router.include_router(signal_control.router, prefix="/signal", tags=["signal-control"])
api_router.include_router(broadcast.router, prefix="/broadcast", tags=["broadcast"])
api_router.include_router(device.router, prefix="/devices", tags=["device-management"])
api_router.include_router(device_ops.router, prefix="/device-ops", tags=["device-ops"])
api_router.include_router(device_data.router, prefix="/device-data", tags=["device-data"])
api_router.include_router(command_api.router, prefix="/commands", tags=["command-management"])
api_router.include_router(emergency_vehicle.router, prefix="/emergency-vehicles", tags=["emergency-vehicles"])
api_router.include_router(ai.router, prefix="/ai", tags=["AI智能助手"])
api_router.include_router(agent.router, prefix="/agent", tags=["AI Agent"])
api_router.include_router(edge.router, tags=["Edge Agent"])
api_router.include_router(video.router, prefix="/video", tags=["video-stream"])
api_router.include_router(static_video.router, prefix="/static-videos", tags=["static-videos"])
api_router.include_router(flow_cache.router)
api_router.include_router(plate.router, prefix="/plates", tags=["plates"])
api_router.include_router(cache_monitor.router, prefix="/cache", tags=["cache-monitor"])
