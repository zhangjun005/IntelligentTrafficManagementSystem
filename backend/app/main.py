"""
智能交通管理系统后端 - 主入口文件
"""
import asyncio
from contextlib import asynccontextmanager
import mimetypes
import os
import re
import time
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from sqlalchemy import text

from app.api.api_v1.api import api_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import engine, get_db, async_session_factory
from app.services.simulator import simulator_service
from app.services.prediction_scheduler import prediction_scheduler
from app.services.cache import CacheManager, DatabaseStorageBackend


async def monitor_device_liveness():
    """Mark devices offline when heartbeats stop."""
    from sqlalchemy import update
    from app.models.device import Device

    while True:
        try:
            cutoff = datetime.now() - timedelta(seconds=settings.DEVICE_OFFLINE_TIMEOUT_SECONDS)
            async with async_session_factory() as db:
                await db.execute(
                    update(Device)
                    .where(Device.last_heartbeat.is_not(None))
                    .where(Device.last_heartbeat < cutoff)
                    .where(Device.status != "offline")
                    .values(status="offline")
                )
                await db.commit()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"设备在线状态检查失败: {exc}")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 数据库连接测试
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        print("✅ 数据库连接正常")
    except Exception as e:
        print(f"⚠️  数据库连接测试失败: {e}")

    # 初始化缓存存储后端
    try:
        cache_manager = CacheManager.get_instance()
        cache_manager.set_storage_backend(DatabaseStorageBackend(async_session_factory))
        await cache_manager.start()
        print("✅ 缓存系统初始化成功")
    except Exception as e:
        print(f"⚠️  初始化缓存系统时出错: {e}")


    try:
        await prediction_scheduler.start()
        print("✅ 预测调度器启动成功")
    except Exception as e:
        print(f"⚠️  启动预测调度器时出错: {e}")

    # Agent V3: 启动 Agent 大中小调度器
    try:
        from app.services.agent.agent_scheduler import agent_scheduler
        await agent_scheduler.start()
        print("✅ Agent 调度器启动成功（大/中/小 cron 已注册）")
    except Exception as e:
        print(f"⚠️  启动 Agent 调度器时出错: {e}")

    # MQTT 服务已废弃 (2026-07-20): 设备通信改用 HTTP 轮询模式
    # 详见 docs/MQTT_CLEANUP_PLAN_20260720.md
    # 原代码已注释保留，便于回退
    # 启动 MQTT 服务
    # print("🚀 正在启动 MQTT 服务...")
    # try:
    #     from app.services.mqtt_gateway import init_mqtt_services, start_mqtt_listener
    #     mqtt_subscriber, mqtt_publisher = await init_mqtt_services()
    #     if mqtt_subscriber and mqtt_publisher:
    #         mqtt_listener_task = await start_mqtt_listener()
    #         app.state.mqtt_listener_task = mqtt_listener_task
    #         print("✅ MQTT 服务启动成功")
    #     else:
    #         print("⚠️  MQTT 服务初始化失败")
    # except Exception as e:
    #     print(f"⚠️  启动 MQTT 服务时出错: {e}")

    # 创建不存在的表
    try:
        async with engine.begin() as conn:
            # incidents 表
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS incidents (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    intersection_id VARCHAR(50) NOT NULL,
                    road_id VARCHAR(50),
                    incident_type VARCHAR(50) NOT NULL,
                    severity VARCHAR(20) DEFAULT 'medium',
                    latitude DECIMAL(10, 8),
                    longitude DECIMAL(11, 8),
                    description TEXT,
                    status VARCHAR(20) DEFAULT 'active',
                    source VARCHAR(50),
                    start_time TIMESTAMP WITH TIME ZONE NOT NULL,
                    end_time TIMESTAMP WITH TIME ZONE,
                    impact_level INTEGER DEFAULT 0,
                    estimated_duration INTEGER,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE
                )
            """))
            
            # emergency_vehicles 表
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS emergency_vehicles (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    vehicle_id VARCHAR(50),
                    vehicle_type VARCHAR(30),
                    plate_number VARCHAR(20),
                    intersection_id VARCHAR(50) NOT NULL,
                    road_id VARCHAR(50),
                    direction VARCHAR(20),
                    priority_level INTEGER DEFAULT 5,
                    status VARCHAR(20) DEFAULT 'approaching',
                    eta_seconds INTEGER,
                    require_green_corridor BOOLEAN DEFAULT TRUE,
                    detected_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    cleared_at TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            # signal_commands 表
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS signal_commands (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    intersection_id VARCHAR(50) NOT NULL,
                    road_id VARCHAR(50) NOT NULL,
                    adjust_signal INTEGER DEFAULT 0,
                    congestion_reason VARCHAR(100),
                    command_type VARCHAR(30),
                    priority INTEGER DEFAULT 5,
                    source VARCHAR(50),
                    status VARCHAR(20) DEFAULT 'pending',
                    valid_from TIMESTAMP WITH TIME ZONE NOT NULL,
                    valid_until TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    sent_at TIMESTAMP WITH TIME ZONE,
                    executed_at TIMESTAMP WITH TIME ZONE
                )
            """))
            
            # signal_control_configs 表
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS signal_control_configs (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    intersection_id VARCHAR(50) NOT NULL UNIQUE,
                    control_mode VARCHAR(30) DEFAULT 'auto',
                    enable_prediction_adjustment BOOLEAN DEFAULT TRUE,
                    enable_incident_response BOOLEAN DEFAULT TRUE,
                    enable_emergency_priority BOOLEAN DEFAULT TRUE,
                    congestion_threshold DECIMAL(3, 2) DEFAULT 0.6,
                    prediction_confidence_threshold DECIMAL(3, 2) DEFAULT 0.7,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE
                )
            """))
            
            # 创建索引
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_incidents_intersection_id ON incidents(intersection_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_incidents_road_id ON incidents(road_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_emergency_vehicles_intersection_id ON emergency_vehicles(intersection_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_signal_commands_intersection_id ON signal_commands(intersection_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_signal_commands_road_id ON signal_commands(road_id)
            """))

            # plate_images：车牌抓拍图（独立表，不与 incident_images 共享）
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS plate_images (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    record_id VARCHAR(50) NOT NULL,
                    passage_id UUID,
                    file_name VARCHAR(255) NOT NULL,
                    file_path VARCHAR(500) NOT NULL,
                    file_url VARCHAR(500),
                    file_size INTEGER,
                    mime_type VARCHAR(50) DEFAULT 'image/jpeg',
                    image_hash VARCHAR(64),
                    capture_time TIMESTAMP WITH TIME ZONE,
                    camera_id VARCHAR(50),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_plate_images_record_id ON plate_images(record_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_plate_images_passage_id ON plate_images(passage_id)
            """))
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_plate_images_image_hash ON plate_images(image_hash)
            """))

            # vehicle_passages：加 image_id / image_url 列（幂等）
            await conn.execute(text("""
                ALTER TABLE vehicle_passages ADD COLUMN IF NOT EXISTS image_id UUID
            """))
            await conn.execute(text("""
                ALTER TABLE vehicle_passages ADD COLUMN IF NOT EXISTS image_url VARCHAR(500)
            """))

        print("✅ 数据库表创建完成")
    except Exception as e:
        print(f"⚠️  创建表时出错: {e}")

    app.state.device_liveness_task = asyncio.create_task(monitor_device_liveness())

    yield

    # MQTT 服务已废弃 (2026-07-20): 见上方 lifespan 启动部分说明
    # 原代码已注释保留，便于回退
    # 应用关闭时，确保停止 MQTT 服务
    # print("🛑 正在停止 MQTT 服务...")
    # try:
    #     if hasattr(app.state, 'mqtt_listener_task') and app.state.mqtt_listener_task:
    #         app.state.mqtt_listener_task.cancel()
    #         try:
    #             await app.state.mqtt_listener_task
    #         except asyncio.CancelledError:
    #             pass
    #
    #     from app.services.mqtt_gateway import shutdown_mqtt_services
    #     await shutdown_mqtt_services()
    #     print("✅ MQTT 服务已停止")
    # except Exception as e:
    #     print(f"⚠️  停止 MQTT 服务时出错: {e}")

    # 应用关闭时，确保停止预测调度器
    print("🛑 正在停止预测调度器...")
    try:
        await prediction_scheduler.stop()
    except Exception as e:
        print(f"⚠️  停止预测调度器时出错: {e}")

    # 应用关闭时，确保停止 Agent 调度器
    print("🛑 正在停止 Agent 调度器...")
    try:
        from app.services.agent.agent_scheduler import agent_scheduler
        await agent_scheduler.stop()
    except Exception as e:
        print(f"⚠️  停止 Agent 调度器时出错: {e}")

    # 应用关闭时，确保停止模拟器
    print("🛑 正在停止模拟器服务...")
    try:
        async for db in get_db():
            await simulator_service.stop(db)
            break
    except Exception as e:
        print(f"⚠️  停止模拟器时出错: {e}")

    # 关闭数据库连接池
    if hasattr(app.state, "device_liveness_task"):
        app.state.device_liveness_task.cancel()
        try:
            await app.state.device_liveness_task
        except asyncio.CancelledError:
            pass
    await engine.dispose()
    print("✅ 应用已正常关闭")


# 创建FastAPI应用
app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

# 设置CORS
if settings.BACKEND_CORS_ORIGINS:
    # 将URL对象转换为字符串
    allowed_origins = [str(origin) for origin in settings.BACKEND_CORS_ORIGINS]
    print(f"Setting CORS with origins: {allowed_origins}")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# 设置日志
setup_logging()

# 包含API路由
app.include_router(api_router, prefix=settings.API_V1_STR)

# HLS 流静态文件服务 - 带访问跟踪
HLS_DIR = settings.RTSP_HLS_DIR
os.makedirs(HLS_DIR, exist_ok=True)

STATIC_MEDIA_DIR = settings.STATIC_VIDEO_DIR
os.makedirs(STATIC_MEDIA_DIR, exist_ok=True)

class HLSAwareStaticFiles(StaticFiles):
    """带 HLS 访问感知的静态文件服务，禁止浏览器缓存实时流分片"""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)

        # 提取 stream_id
        match = re.match(r'^([^/]+)/', path)
        if match:
            stream_id = match.group(1)
            try:
                from app.services.rtsp_proxy import rtsp_proxy_service
                rtsp_proxy_service.touch_hls_access(stream_id)
            except Exception:
                pass

        # 禁止浏览器缓存 HLS 分片，否则 304 会导致直播定格/卡死
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        response.headers["X-Accel-Buffering"] = "no"

        return response

# 挂载 HLS 静态文件
app.mount("/hls", HLSAwareStaticFiles(directory=HLS_DIR, html=False), name="hls")


def parse_range_header(range_header: str, file_size: int):
    match = re.match(r"bytes=(\d*)-(\d*)$", range_header.strip())
    if not match:
        return None

    start_str, end_str = match.groups()
    if start_str == "" and end_str == "":
        return None

    if start_str == "":
        length = int(end_str)
        if length <= 0:
            return None
        start = max(file_size - length, 0)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1

    if start >= file_size or start < 0:
        return "invalid"

    end = min(end, file_size - 1)
    if end < start:
        return "invalid"

    return start, end


def iter_file_chunk(file_path: str, start: int, end: int, chunk_size: int = 1024 * 1024):
    with open(file_path, "rb") as file_obj:
        file_obj.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = file_obj.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@app.api_route("/static-media/{file_name:path}", methods=["GET", "HEAD"])
async def serve_static_media(file_name: str, request: Request):
    file_path = os.path.join(STATIC_MEDIA_DIR, file_name)
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="静态媒体不存在")

    file_size = os.path.getsize(file_path)
    media_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=3600",
    }

    range_header = request.headers.get("range")
    if range_header:
        parsed = parse_range_header(range_header, file_size)
        if parsed == "invalid":
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{file_size}"})
        if parsed:
            start, end = parsed
            content_length = end - start + 1
            range_headers = {
                **headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(content_length),
                "Content-Type": media_type,
            }
            if request.method == "HEAD":
                return Response(status_code=206, headers=range_headers)
            return StreamingResponse(
                iter_file_chunk(file_path, start, end),
                status_code=206,
                media_type=media_type,
                headers=range_headers,
            )

    headers.update({
        "Content-Length": str(file_size),
        "Content-Type": media_type,
    })
    if request.method == "HEAD":
        return Response(status_code=200, headers=headers)
    return FileResponse(file_path, media_type=media_type, headers=headers)


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "simulator_running": simulator_service.is_running,
        "prediction_scheduler_running": prediction_scheduler.is_running,
        "prediction_scheduler_status": prediction_scheduler.get_status()
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
