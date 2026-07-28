"""
设备数据上报 API 端点

用于接收开发板上报的车流量数据和事故报警。

注意：此端点保留用于向后兼容，新的设备管理功能请使用 /devices 端点。
"""
import base64
import hashlib
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app import crud
from app.core import deps
from app.models.vehicle import TrafficFlowData, Vehicle, VehiclePassage, PlateImage
from app.models.device import LicensePlateRecord
from app.models.incident import Incident
from app.models.signal_control import SignalCommand
from app.services.signal_decision import SignalDecisionService, SignalCommand as SignalCmd
from app.services.device_command_service import device_command_service
from app.utils.time import beijing_now
from app.schemas.vehicle import VehicleCreate

router = APIRouter()
logger = logging.getLogger(__name__)


def _public_media_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return url
    marker = "/api/v1/"
    index = url.find(marker)
    return url[index:] if index >= 0 else url


class DetectionData(BaseModel):
    """
    车流检测数据结构
    
    用于描述路口/道路的车流检测数据。
    """
    total_count: int = Field(..., description="检测到的总车流量")
    avg_speed: float = Field(..., description="平均车速 (km/h)", ge=0)
    congestion_level: float = Field(..., description="拥堵等级 (0.0-1.0)", ge=0, le=1)
    vehicle_types: Optional[dict[str, int]] = Field(
        default=None,
        description="各类型车辆数量，键为 car/truck/bus/motorcycle"
    )
    per_road: Optional[dict[str, int]] = Field(
        default=None,
        description="按道路统计的车流量，键为道路ID，值为该道路的车流量"
    )
    data_source: Optional[str] = Field(default="device", description="数据来源标识")
    confidence: Optional[int] = Field(default=100, description="检测置信度 (0-100)", ge=0, le=100)


class DeviceFlowUpdate(BaseModel):
    """设备流量上报（单路口版本，向后兼容）"""
    device_id: str = Field(..., description="设备ID")
    intersection_id: str = Field(..., description="路口ID")
    camera_id: Optional[str] = Field(default=None, description="摄像头ID")
    detection_data: DetectionData = Field(..., description="车流检测数据")
    timestamp: Optional[datetime] = Field(default=None, description="检测时间戳")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_id": "device_001",
                "intersection_id": "intersection_001",
                "camera_id": "camera_001",
                "detection_data": {
                    "total_count": 150,
                    "avg_speed": 35.5,
                    "congestion_level": 0.65,
                    "vehicle_types": {
                        "car": 120,
                        "truck": 15,
                        "bus": 10,
                        "motorcycle": 5
                    },
                    "per_road": {
                        "road_N": 50,
                        "road_S": 60,
                        "road_E": 25,
                        "road_W": 15
                    },
                    "data_source": "device",
                    "confidence": 95
                },
                "timestamp": "2026-04-06T08:11:42.269Z"
            }
        }
    )


class DeviceIncidentAlert(BaseModel):
    """设备事故报警"""
    device_id: str
    intersection_id: str
    road_id: Optional[str] = None
    incident_type: str
    severity: str = "medium"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    description: Optional[str] = None
    
    # 图片相关字段（支持两种方式）
    images: Optional[List[dict]] = Field(
        default=None,
        description="事故图片列表，每项包含 base64 数据或 url"
    )
    image_base64: Optional[List[str]] = Field(
        default=None,
        description="图片 Base64 数据列表（可选，与 images 互斥）"
    )
    image_urls: Optional[List[str]] = Field(
        default=None,
        description="图片 URL 列表（可选，与 images 互斥）"
    )
    
    # 元数据
    camera_id: Optional[str] = Field(None, description="摄像头ID")
    capture_time: Optional[datetime] = Field(None, description="拍摄时间")


class CheckPassageRequest(BaseModel):
    """车辆通行权限查询"""
    license_plate: str
    intersection_id: str


class CheckPassageResponse(BaseModel):
    """车辆通行权限响应"""
    allowed: bool
    reason: str
    vehicle_id: Optional[str] = None
    vehicle_type: Optional[str] = None


class DeviceEmergencyAlert(BaseModel):
    """设备紧急车辆上报"""
    device_id: str
    vehicle_type: str = Field(..., description="车辆类型: ambulance, fire_truck, police")
    plate_number: Optional[str] = Field(None, description="车牌号")
    intersection_id: str
    road_id: Optional[str] = Field(None, description="道路ID")
    direction: Optional[str] = Field(None, description="来向方向")
    eta_seconds: Optional[int] = Field(30, description="预计到达秒数")
    priority_level: int = Field(8, description="优先级 1-10", ge=1, le=10)


class DeviceSignalCommand(BaseModel):
    junction: int = Field(..., ge=1, le=2)
    road: int = Field(..., ge=1, le=2)
    road_id: int = Field(..., ge=0, le=3)
    adjust_signal: int = Field(..., ge=0, le=7)


class DeviceSignalStatus(BaseModel):
    device_id: str
    intersection_id: str
    command_id: str
    control_mode: str = "auto_edge"
    decision_source: str = "flow"
    reason: Optional[str] = None
    timestamp: Optional[datetime] = None
    commands: List[DeviceSignalCommand]
    execution: Optional[dict] = None


class PlateImageUploadData(BaseModel):
    """车牌抓拍图片（可选；本地版，与 schemas.device.PlateImageData 字段相同）"""
    base64: str = Field(..., description="图片 base64；支持 data:image/...;base64,XXX 形式")
    file_name: Optional[str] = Field(None, description="原始文件名；缺省由服务端生成")
    camera_id: Optional[str] = Field(None)
    capture_time: Optional[datetime] = Field(None)


class PlateUploadItem(BaseModel):
    """车牌上传条目"""
    plate_number: str = Field(..., description="车牌号")
    plate_color: Optional[str] = Field(None, description="车牌颜色")
    intersection_id: Optional[str] = Field(None, description="路口ID")
    road_id: Optional[str] = Field(None, description="道路ID")
    lane_id: Optional[str] = Field(None, description="车道ID")
    direction: Optional[str] = Field(None, description="行驶方向")
    vehicle_type: Optional[str] = Field(None, description="车辆类型")
    vehicle_color: Optional[str] = Field(None, description="车身颜色")
    vehicle_brand: Optional[str] = Field(None, description="车辆品牌")
    speed: Optional[float] = Field(None, description="车速 (km/h)")
    confidence: Optional[float] = Field(None, ge=0, description="识别置信度")
    capture_time: Optional[datetime] = Field(None, description="抓拍时间")
    camera_id: Optional[str] = Field(None, description="摄像头ID")
    extra_data: Optional[dict] = Field(None, description="扩展字段")
    # === 新增：可选车牌抓拍图 ===
    image: Optional[PlateImageUploadData] = Field(
        None,
        description="可选抓拍图；存在则保存到 plate_images 并写回 passage.image_id/image_url",
    )
    vehicle_image: Optional[PlateImageUploadData] = Field(None, description="车辆裁图")
    plate_image: Optional[PlateImageUploadData] = Field(None, description="车牌裁图")


class PlateUploadRequest(BaseModel):
    """车牌上传请求"""
    device_id: str = Field(..., description="设备ID")
    device_name: Optional[str] = Field(None, description="设备名称")
    plates: List[PlateUploadItem] = Field(..., description="车牌列表")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_id": "DEV_001",
                "device_name": "路口1号设备",
                "plates": [
                    {
                        "plate_number": "京A12345",
                        "plate_color": "蓝",
                        "intersection_id": "INT_001",
                        "lane_id": "L1",
                        "direction": "北向南",
                        "vehicle_type": "car",
                        "speed": 45.5,
                        "confidence": 0.98,
                        "capture_time": "2026-06-02T10:00:00+08:00",
                        "camera_id": "CAM_001"
                    }
                ]
            }
        }
    )


@router.post("/flow-update")
async def receive_flow_update(
    data: DeviceFlowUpdate,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    接收设备上报的车流量数据（已废弃，建议改用 /devices/flow-update）。

    注意: /devices/flow-update (device.py) 提供了更好的自动路口映射能力，
    优先使用该接口。2026-07-21
    """
    flow_data = TrafficFlowData(
        timestamp=data.timestamp or beijing_now(),
        intersection_id=data.intersection_id,
        camera_id=data.camera_id or data.device_id,
        detection_data=data.detection_data.model_dump(),
        detection_metadata={
            "source": "device",
            "device_id": data.device_id
        }
    )
    db.add(flow_data)
    await db.commit()
    await db.refresh(flow_data)

    # 失效相关缓存
    from app.services.traffic_cache import traffic_cache
    await traffic_cache.invalidate_flow(
        intersection_id=data.intersection_id,
        camera_id=data.camera_id
    )

    return {"status": "ok", "data_id": str(flow_data.id)}


@router.post("/plate-upload")
async def upload_plate_records(
    request: PlateUploadRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    车牌上传接口。

    行为：
    1. 对每条上报车牌：精确查 vehicles 表。
       - 命中 → 复用该车辆，刷新 last_seen / type
       - 未命中 → 在 vehicles 表里做"省份+编辑距离"模糊匹配
         - 模糊命中 → 复用该车辆，passage 关联到匹配车辆；但本次上报车牌号不入 vehicles（"修正值"用于关联，不污染基础表）
         - 模糊未命中 → 视为外部车辆，不写 vehicles 和 vehicle_passages
    2. 所有识别结果写 license_plate_records 和 plate_images，供实时页面展示
    3. 命中或模糊命中的车辆继续写 vehicle_passages
    """
    saved_count = 0
    duplicate_skipped_count = 0
    external_skipped_count = 0
    external_saved_count = 0
    fuzzy_matched_count = 0
    passage_created_count = 0
    image_saved_count = 0
    image_skipped_count = 0
    items: List[dict] = []
    latest_capture_time: Optional[datetime] = None

    for plate in request.plates:
        # 服务器入库时间，用于 last_seen / passage.timestamp 等业务时间
        server_time = datetime.now(timezone.utc).replace(tzinfo=None)
        # 设备上报的 capture_time，存原值作为参考
        capture_time = plate.capture_time
        if capture_time:
            if capture_time.tzinfo:
                capture_time = capture_time.astimezone(timezone.utc).replace(tzinfo=None)
        else:
            capture_time = server_time
        latest_capture_time = max(latest_capture_time, capture_time) if latest_capture_time else capture_time

        # 1. 先精确查 vehicles
        vehicle = await crud.vehicle.get_by_license_plate(db, license_plate=plate.plate_number)
        matched_plate = plate.plate_number
        matched_by_fuzzy = False

        # 2. 精确没命中 → 模糊匹配
        if not vehicle:
            fuzzy_vehicle, fuzzy_matched_plate = await _find_similar_vehicle(db, plate.plate_number)
            if fuzzy_vehicle:
                vehicle = fuzzy_vehicle
                matched_plate = fuzzy_matched_plate
                matched_by_fuzzy = True
                fuzzy_matched_count += 1

        # 3. 外部车牌保留识别记录和抓拍图，不创建车辆和通行记录
        if not vehicle:
            external_saved_count += 1

        # 4. 所有识别结果写 license_plate_records（5s 桶去重）
        record_id = _build_plate_record_id(
            request.device_id,
            plate.plate_number,
            plate.intersection_id,
            plate.lane_id,
            capture_time,
        )
        existing_record = await db.get(LicensePlateRecord, record_id)
        if existing_record:
            duplicate_skipped_count += 1
            record = existing_record
            # 已有记录：不再写 license_plate_records，但 passage 和图片仍需写入（更新入口时间与图片）
        else:
            # 原始车牌记录以"检测值"入库，便于回溯；车辆匹配使用"修正值"
            record = LicensePlateRecord(
                id=record_id,
                device_id=request.device_id,
                plate_number=plate.plate_number,
                plate_color=plate.plate_color,
                intersection_id=plate.intersection_id,
                road_id=plate.road_id,
                lane_id=plate.lane_id,
                direction=plate.direction,
                vehicle_type=plate.vehicle_type,
                vehicle_color=plate.vehicle_color,
                vehicle_brand=plate.vehicle_brand,
                speed=plate.speed,
                confidence=plate.confidence if plate.confidence is not None else 1.0,
                capture_time=capture_time,
                extra_data={
                    "device_name": request.device_name,
                    "camera_id": plate.camera_id,
                    "extra_data": plate.extra_data,
                    "matched_plate": matched_plate,
                    "fuzzy_matched": matched_by_fuzzy,
                    "external": vehicle is None,
                },
            )
            db.add(record)
            await db.flush()
            saved_count += 1

        # 5. 已登记车辆继续生成通行记录，外部车辆只保留识别结果
        passage = None
        if vehicle:
            vehicle.last_seen = server_time
            if not vehicle.type and plate.vehicle_type:
                vehicle.type = _normalize_vehicle_type(plate.vehicle_type)
            db.add(vehicle)

            passage = VehiclePassage(
                vehicle_id=vehicle.id,
                intersection_id=plate.intersection_id or "UNKNOWN",
                camera_id=plate.camera_id or request.device_id,
                timestamp=server_time,
                direction=plate.direction,
                speed=int(round(plate.speed)) if plate.speed is not None else None,
                confidence=_normalize_confidence(plate.confidence),
                road_id=plate.road_id,
                track_id=str(plate.extra_data.get("track_id")) if plate.extra_data and plate.extra_data.get("track_id") is not None else None,
                sequence=None,
                prev_intersection_id=None,
                next_intersection_id=None,
            )
            db.add(passage)
            await db.flush()
            passage_created_count += 1

        # 保存车辆裁图和车牌裁图。image字段继续兼容旧设备。
        image_id = None
        image_url = None
        vehicle_image_url = None
        plate_image_url = None
        image_inputs = [
            ("vehicle", plate.vehicle_image),
            ("plate", plate.plate_image or plate.image),
        ]
        for image_kind, image_data in image_inputs:
            if image_data is None:
                continue
            default_filename = f"{image_kind}_{record_id[:8]}.jpg"
            saved_img = await _save_plate_image(
                db,
                record_id=record_id,
                passage_id=passage.id if passage else None,
                base64_data=image_data.base64,
                file_name=image_data.file_name or default_filename,
                camera_id=image_data.camera_id,
                capture_time=image_data.capture_time,
            )
            if saved_img:
                image_saved_count += 1
                if image_kind == "vehicle":
                    vehicle_image_url = saved_img["file_url"]
                    image_id = saved_img["id"]
                    image_url = saved_img["file_url"]
                else:
                    plate_image_url = saved_img["file_url"]
                    if image_id is None:
                        image_id = saved_img["id"]
                        image_url = saved_img["file_url"]
            else:
                image_skipped_count += 1
        if passage:
            passage.image_id = image_id
            passage.image_url = image_url
        record.extra_data = {
            **(record.extra_data or {}),
            "vehicle_image_url": vehicle_image_url,
            "plate_image_url": plate_image_url,
        }

        items.append({
            "plate_number": plate.plate_number,
            "matched_plate": matched_plate if matched_by_fuzzy else plate.plate_number,
            "fuzzy_matched": matched_by_fuzzy,
            "record_id": record_id,
            "passage_id": str(passage.id) if passage else None,
            "saved": True,
            "duplicate": False,
            "external": vehicle is None,
            "image_id": str(image_id) if image_id else None,
            "image_url": image_url,
            "vehicle_image_url": vehicle_image_url,
            "plate_image_url": plate_image_url,
        })

    await db.commit()

    return {
        "status": "ok",
        "device_id": request.device_id,
        "saved_count": saved_count,
        "duplicate_skipped_count": duplicate_skipped_count,
        "external_skipped_count": external_skipped_count,
        "external_saved_count": external_saved_count,
        "fuzzy_matched_count": fuzzy_matched_count,
        "passage_created_count": passage_created_count,
        "image_saved_count": image_saved_count,
        "image_skipped_count": image_skipped_count,
        "items": items,
        "latest_capture_time": latest_capture_time.isoformat() if latest_capture_time else None,
    }


async def _save_plate_image(
    db: AsyncSession,
    record_id: str,
    passage_id: Optional[UUID],
    base64_data: str,
    file_name: str,
    camera_id: Optional[str] = None,
    capture_time: Optional[datetime] = None,
) -> Optional[dict]:
    """保存车牌抓拍图到 plate_images（不与 incident_images 共享）。"""
    try:
        if "," in base64_data:
            base64_data = base64_data.split(",")[1]

        image_bytes = base64.b64decode(base64_data)
        file_size = len(image_bytes)

        image_hash = hashlib.sha256(image_bytes).hexdigest()

        # 用 hash 去重（如果已有同 hash 图，跳过保存，复用旧记录）
        from sqlalchemy import select
        existing = (await db.execute(
            select(PlateImage).where(
                PlateImage.image_hash == image_hash,
                PlateImage.record_id == record_id,
            )
        )).scalar_one_or_none()
        if existing:
            logger.info(f"[PlateImage] 图片已存在（hash={image_hash[:8]}），复用")
            return {"id": existing.id, "file_url": _public_media_url(existing.file_url), "file_path": existing.file_path}

        file_ext = file_name.split(".")[-1] if "." in file_name else "jpg"
        unique_name = f"{record_id[:8]}_{uuid.uuid4().hex[:8]}.{file_ext}"
        upload_dir = os.path.join(os.getcwd(), "uploads", "plates")
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, unique_name)
        with open(file_path, "wb") as f:
            f.write(image_bytes)

        file_url = f"/api/v1/device-data/plate-images/{unique_name}"

        img = PlateImage(
            record_id=record_id,
            passage_id=passage_id,
            file_name=file_name,
            file_path=file_path,
            file_url=file_url,
            file_size=file_size,
            mime_type=f"image/{file_ext if file_ext != 'jpg' else 'jpeg'}",
            image_hash=image_hash,
            capture_time=capture_time,
            camera_id=camera_id,
        )
        db.add(img)
        await db.flush()

        logger.info(f"[PlateImage] 已保存: {file_name}, size={file_size}")
        return {"id": img.id, "file_url": file_url, "file_path": file_path}
    except Exception as e:
        logger.error(f"[PlateImage] 保存失败: {e}")
        return None


def _normalize_vehicle_type(vehicle_type: Optional[str]) -> str:
    allowed_types = {
        "car", "truck", "bus", "motorcycle", "emergency", "dangerous", "taxi", "rideshare", "private"
    }
    normalized = (vehicle_type or "car").strip().lower()
    return normalized if normalized in allowed_types else "car"


def _normalize_confidence(confidence: Optional[float]) -> int:
    if confidence is None:
        return 100
    if confidence <= 1:
        return max(0, min(100, int(round(confidence * 100))))
    return max(0, min(100, int(round(confidence))))


def _normalize_capture_time(capture_time: Optional[datetime]) -> Optional[datetime]:
    if capture_time is None:
        return None
    if capture_time.tzinfo is not None:
        return capture_time.astimezone(timezone.utc).replace(tzinfo=None)
    return capture_time


async def _find_similar_vehicle(db: AsyncSession, plate_number: str):
    """
    在 vehicles 表中查找与 plate_number 最相似的车牌。

    策略：
    1. 第 1 个字符（省份简称）必须完全一致，否则不匹配
    2. 字符长度差 ≤ 2
    3. 编辑距离（Levenshtein）最小，且 ≤ 2
    4. 多个候选时，返回编辑距离最小的一个

    返回: (Vehicle, matched_plate) 或 (None, plate_number)
    """
    from sqlalchemy import select
    if not plate_number or len(plate_number) < 4:
        return None, plate_number

    province = plate_number[0]

    def levenshtein(a: str, b: str) -> int:
        if a == b:
            return 0
        if len(a) == 0:
            return len(b)
        if len(b) == 0:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            curr = [i] + [0] * len(b)
            for j, cb in enumerate(b, 1):
                curr[j] = min(
                    prev[j] + 1,
                    curr[j - 1] + 1,
                    prev[j - 1] + (0 if ca == cb else 1),
                )
            prev = curr
        return prev[-1]

    result = await db.execute(
        select(Vehicle.license_plate).where(
            Vehicle.license_plate.like(f"{province}%")
        )
    )
    candidates = [row[0] for row in result.all()]

    if not candidates:
        return None, plate_number

    len_diff = abs(len(plate_number) - 1)
    best = None
    best_dist = None
    for cand in candidates:
        diff = abs(len(cand) - len(plate_number))
        if diff > 2:
            continue
        d = levenshtein(cand, plate_number)
        if d > 2:
            continue
        if best_dist is None or d < best_dist:
            best = cand
            best_dist = d

    if best is None:
        return None, plate_number

    vehicle = await crud.vehicle.get_by_license_plate(db, license_plate=best)
    return vehicle, best


def _build_plate_record_id(
    device_id: str,
    plate_number: str,
    intersection_id: Optional[str],
    lane_id: Optional[str],
    capture_time: datetime,
) -> str:
    """生成车牌记录 ID。

    修复 (2026-07-16)：原先把 capture_time.isoformat() 直接拼进 hash，导致
    同一辆车在几毫秒~几秒内被多次拍到时，r.id 会随时间变化——plate_images
    .record_id 与 r.id 错位，前端 LEFT JOIN 看到 image_url 一直为空。

    现在把 capture_time 量化到 5 秒桶：同一辆车在同一车道同一路口 5 秒内的
    所有截图共享同一个 record_id，真正实现"一条过车记录可挂多张抓拍图"。
    """
    if capture_time is not None:
        bucket_seconds = 5
        if capture_time.tzinfo is not None:
            naive = capture_time.astimezone(timezone.utc).replace(tzinfo=None)
        else:
            naive = capture_time
        epoch = int(naive.timestamp())
        bucket_ts = (epoch // bucket_seconds) * bucket_seconds
        bucket_dt = datetime.fromtimestamp(bucket_ts, tz=timezone.utc).replace(tzinfo=None)
        capture_key = bucket_dt.isoformat()
    else:
        capture_key = ""

    base = "|".join([
        device_id,
        plate_number,
        intersection_id or "",
        lane_id or "",
        capture_key,
    ])
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:40]  # noqa: S324




# ==================== 图片处理辅助函数 ====================

async def _save_base64_image(
    db: AsyncSession,
    incident_id: UUID,
    base64_data: str,
    file_name: str,
    camera_id: Optional[str] = None,
    capture_time: Optional[datetime] = None
) -> Optional[dict]:
    """保存 Base64 图片并返回结果"""
    from app.models.incident import IncidentImage
    
    try:
        # 解码 Base64
        if "," in base64_data:
            base64_data = base64_data.split(",")[1]
        
        image_bytes = base64.b64decode(base64_data)
        file_size = len(image_bytes)
        
        # 计算哈希用于去重
        image_hash = hashlib.sha256(image_bytes).hexdigest()
        
        # 检查是否已存在相同图片
        existing = await db.execute(
            select(IncidentImage.id).where(IncidentImage.image_hash == image_hash)
        )
        if existing.scalar():
            logger.info(f"[IncidentImage] 图片已存在，跳过保存")
            return None
        
        # 生成文件路径
        file_ext = file_name.split(".")[-1] if "." in file_name else "jpg"
        unique_name = f"{incident_id}_{uuid.uuid4().hex[:8]}.{file_ext}"
        upload_dir = os.path.join(os.getcwd(), "uploads", "incidents")
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, unique_name)
        
        # 保存文件
        with open(file_path, "wb") as f:
            f.write(image_bytes)
        
        file_url = f"/api/v1/device-data/images/{unique_name}"
        
        # 创建数据库记录
        image_record = IncidentImage(
            id=uuid.uuid4(),
            incident_id=incident_id,
            file_name=file_name,
            file_path=file_path,
            file_url=file_url,
            file_size=file_size,
            mime_type=f"image/{file_ext if file_ext != 'jpg' else 'jpeg'}",
            image_hash=image_hash,
            capture_time=capture_time,
            camera_id=camera_id
        )
        db.add(image_record)
        await db.flush()
        
        logger.info(f"[IncidentImage] 图片已保存: {file_name}, size={file_size}")
        
        return {
            "id": image_record.id,
            "file_url": file_url,
            "file_path": file_path
        }
    except Exception as e:
        logger.error(f"[IncidentImage] 保存图片失败: {e}")
        return None


# ==================== 图片访问接口 ====================

@router.get("/images/{file_name:path}")
async def get_incident_image(
    file_name: str,
):
    """获取事故图片"""
    # 文件名格式: {uuid_prefix}_{original_filename}
    file_path = os.path.join(os.getcwd(), "uploads", "incidents", file_name)
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="图片不存在")
    
    return FileResponse(file_path)


@router.get("/plate-images/{file_name:path}")
async def get_plate_image(
    file_name: str,
):
    """获取车牌抓拍图片（uploads/plates/）"""
    file_path = os.path.join(os.getcwd(), "uploads", "plates", file_name)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="车牌图片不存在")

    return FileResponse(file_path)


@router.post("/image-upload")
async def upload_incident_image(
    incident_id: Optional[UUID] = None,
    camera_id: Optional[str] = None,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    上传事故图片（multipart/form-data 方式）
    
    开发板可以使用此接口上传图片文件。
    """
    from app.models.incident import IncidentImage
    
    # 验证事故是否存在（如果提供了 incident_id）
    if incident_id:
        incident = await crud.incident.get(db, id=incident_id)
        if not incident:
            raise HTTPException(status_code=404, detail="事故不存在")
    
    try:
        # 读取文件内容
        content = await file.read()
        file_size = len(content)
        
        # 计算哈希
        image_hash = hashlib.sha256(content).hexdigest()
        
        # 生成文件路径
        unique_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
        upload_dir = os.path.join(os.getcwd(), "uploads", "incidents")
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, unique_name)
        
        # 保存文件
        with open(file_path, "wb") as f:
            f.write(content)
        
        file_url = f"/api/v1/device-data/images/{unique_name}"
        
        # 获取 MIME 类型
        mime_type = file.content_type or "image/jpeg"
        
        # 如果没有提供 incident_id，返回图片 ID 供后续关联
        if not incident_id:
            # 保存到临时存储，稍后关联
            image_record = IncidentImage(
                id=uuid.uuid4(),
                incident_id=None,  # 稍后关联
                file_name=file.filename,
                file_path=file_path,
                file_url=file_url,
                file_size=file_size,
                mime_type=mime_type,
                image_hash=image_hash,
                camera_id=camera_id
            )
            db.add(image_record)
            await db.commit()
            
            return {
                "success": True,
                "image_id": str(image_record.id),
                "file_url": file_url,
                "message": "图片上传成功，请在事故上报时关联此图片ID"
            }
        
        # 直接关联到事故
        image_record = IncidentImage(
            id=uuid.uuid4(),
            incident_id=incident_id,
            file_name=file.filename,
            file_path=file_path,
            file_url=file_url,
            file_size=file_size,
            mime_type=mime_type,
            image_hash=image_hash,
            camera_id=camera_id
        )
        db.add(image_record)
        await db.commit()
        
        return {
            "success": True,
            "image_id": str(image_record.id),
            "file_url": file_url,
            "incident_id": str(incident_id),
            "message": "图片上传并关联成功"
        }
    except Exception as e:
        logger.error(f"[IncidentImage] 上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")


@router.post("/incident-alert")
async def receive_incident_alert(
    alert: DeviceIncidentAlert,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    接收设备上报的事故报警
    自动创建事故记录并触发响应
    
    支持以下图片上传方式：
    1. images: 图片对象列表，每个对象包含 base64 数据
    2. image_base64: Base64 编码的图片数据列表
    3. image_urls: 已存在的图片 URL 列表
    """
    # 创建事故记录
    incident = Incident(
        intersection_id=alert.intersection_id,
        road_id=alert.road_id,
        incident_type=alert.incident_type,
        severity=alert.severity,
        latitude=alert.latitude,
        longitude=alert.longitude,
        description=alert.description,
        source="device",
        start_time=beijing_now()
    )
    db.add(incident)
    await db.flush()  # 获取 incident.id

    # 处理图片
    image_ids = []
    image_urls = []
    
    # 1. 处理 images 列表（推荐方式）
    if alert.images:
        for img_data in alert.images:
            if isinstance(img_data, dict) and img_data.get("base64"):
                image_result = await _save_base64_image(
                    db=db,
                    incident_id=incident.id,
                    base64_data=img_data["base64"],
                    file_name=img_data.get("file_name", f"incident_{incident.id}_{uuid.uuid4().hex[:8]}.jpg"),
                    camera_id=img_data.get("camera_id", alert.camera_id),
                    capture_time=beijing_now()
                )
                if image_result:
                    image_ids.append(str(image_result["id"]))
                    image_urls.append(image_result["file_url"])
    
    # 2. 处理 image_base64 列表
    if alert.image_base64:
        for idx, base64_data in enumerate(alert.image_base64):
            image_result = await _save_base64_image(
                db=db,
                incident_id=incident.id,
                base64_data=base64_data,
                file_name=f"incident_{incident.id}_{idx}.jpg",
                camera_id=alert.camera_id,
                capture_time=beijing_now()
            )
            if image_result:
                image_ids.append(str(image_result["id"]))
                image_urls.append(image_result["file_url"])
    
    # 3. 处理 image_urls 列表
    if alert.image_urls:
        from app.models.incident import IncidentImage
        for idx, url in enumerate(alert.image_urls):
            image_record = IncidentImage(
                id=uuid.uuid4(),  # 预生成 UUID
                incident_id=incident.id,
                file_name=url.split("/")[-1] if "/" in url else f"url_image_{idx}.jpg",
                file_path="",
                file_url=url,
                camera_id=alert.camera_id,
                capture_time=beijing_now()
            )
            db.add(image_record)
            image_ids.append(str(image_record.id))  # 使用预生成的 UUID
            image_urls.append(url)

    await db.commit()

    # 获取活跃事故
    incidents = await crud.incident.get_active_by_intersection(db, alert.intersection_id)
    incident_dicts = [
        {
            "id": str(i.id),
            "incident_type": i.incident_type,
            "severity": i.severity,
            "road_id": i.road_id,
            "estimated_duration": i.estimated_duration
        }
        for i in incidents
    ]

    # 获取紧急车辆
    vehicles = await crud.emergency_vehicle.get_approaching(db, alert.intersection_id)
    vehicle_dicts = [
        {
            "id": str(v.id),
            "vehicle_type": v.vehicle_type,
            "road_id": v.road_id,
            "eta_seconds": v.eta_seconds
        }
        for v in vehicles
    ]

    # 获取预测数据
    from app.services.prediction_hybrid import traffic_predictor
    
    prediction_dicts = []
    try:
        flow_data = await crud.traffic_flow_data.get_recent_data(
            db, intersection_id=alert.intersection_id, hours=1
        )
        
        if flow_data and len(flow_data) >= 3:
            data_list = [
                {
                    'intersection_id': d.intersection_id,
                    'timestamp': d.timestamp,
                    'total_count': d.detection_data.get('total_count', 0),
                    'avg_speed': d.detection_data.get('avg_speed', 45),
                    'congestion_level': d.detection_data.get('congestion_level', 0),
                }
                for d in flow_data
            ]
            
            predictions = await traffic_predictor.predict_next_n_periods(
                data_list, n_periods=6, intersection_id=alert.intersection_id
            )
            
            roads = await crud.road.get_by_intersection(db, intersection_id=alert.intersection_id)
            road_ids = [r.id for r in roads] if roads else []
            
            for pred in predictions:
                for road_id in road_ids:
                    prediction_dicts.append({
                        'road_id': road_id,
                        'congestion_level': pred.get('congestion_level', 0),
                        'predicted_flow': pred.get('predicted_flow', 0),
                        'timestamp': pred.get('timestamp')
                    })
    except Exception as e:
        logger.warning(f"预测数据获取失败: {e}")
        prediction_dicts = []

    # 生成并发送信号响应
    service = SignalDecisionService()
    commands = await service.decide_signals(
        alert.intersection_id,
        prediction_dicts,
        incident_dicts,
        vehicle_dicts
    )

    # 写入 HTTP 命令队列
    signal_adjusted = False
    for cmd in commands:
        try:
            queued_command = await device_command_service.create_signal_command(
                db,
                signal_command=cmd,
                log_result="queued"
            )
            if queued_command:
                signal_adjusted = True
        except ValueError as e:
            logger.warning(f"事故联动信号命令入队失败: {e}")

    return {
        "status": "ok",
        "incident_id": str(incident.id),
        "image_ids": image_ids,
        "image_count": len(image_ids),
        "signal_adjusted": signal_adjusted,
        "commands_sent": len(commands)
    }


@router.get("/health")
async def device_health_check():
    """设备健康检查端点"""
    return {
        "status": "ok",
        "timestamp": beijing_now().isoformat()
    }


@router.post("/signal-status")
async def receive_signal_status(
    report: DeviceSignalStatus,
    db: AsyncSession = Depends(deps.get_db),
):
    execution = report.execution or {}
    execution_matches = str(execution.get("command_id") or report.command_id) == report.command_id
    execution_status = str(execution.get("status") or "") if execution_matches else ""
    if execution_matches and execution.get("executed") and execution_status == "executed":
        status = "executed"
    elif execution_status == "failed":
        status = "failed"
    elif execution_status == "waiting_serial":
        status = "waiting_serial"
    else:
        status = "pending"

    event_time = report.timestamp or beijing_now()
    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=timezone(timedelta(hours=8)))
    records = []
    for command in report.commands:
        command_type = f"edge_{report.command_id[:16]}_{command.road_id}"
        signal = (
            await db.execute(
                select(SignalCommand)
                .where(SignalCommand.intersection_id == report.intersection_id)
                .where(SignalCommand.source == report.control_mode)
                .where(SignalCommand.command_type == command_type)
                .limit(1)
            )
        ).scalar_one_or_none()
        if signal is None:
            signal = SignalCommand(
                intersection_id=report.intersection_id,
                road_id=command.road_id,
                command_type=command_type,
                source=report.control_mode,
                valid_from=event_time,
            )
            db.add(signal)
        signal.adjust_signal = command.adjust_signal
        signal.congestion_reason = (report.reason or report.decision_source)[:100]
        signal.priority = 5
        signal.status = status
        signal.sent_at = event_time
        signal.valid_until = event_time + timedelta(seconds=300)
        signal.executed_at = beijing_now() if status == "executed" else None
        records.append(signal)

    device = await crud.device.get(db, device_id=report.device_id)
    if device:
        if status == "executed":
            device.power_status = "stm32_online"
        elif status == "waiting_serial":
            device.power_status = "stm32_offline"
        elif status == "failed":
            device.power_status = "stm32_error"

    await db.commit()
    for signal in records:
        await db.refresh(signal)
    return {
        "status": "ok",
        "hardware_status": status,
        "records": [str(signal.id) for signal in records],
    }


@router.post("/emergency-alert")
async def receive_emergency_alert(
    alert: DeviceEmergencyAlert,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    接收设备上报的紧急车辆信息
    自动创建紧急车辆记录并触发绿波通道
    """
    from app.schemas.emergency_vehicle import EmergencyVehicleCreate
    from app.models.emergency_vehicle import EmergencyVehicle
    
    # 检查是否已有相同车牌在接近中
    if alert.plate_number:
        existing = await crud.emergency_vehicle.get_by_plate(db, alert.plate_number)
        if existing:
            return {
                "status": "ok",
                "message": "该车辆已在接近中",
                "vehicle_id": str(existing.id)
            }
    
    # 创建紧急车辆记录
    vehicle_data = EmergencyVehicleCreate(
        vehicle_type=alert.vehicle_type,
        plate_number=alert.plate_number,
        intersection_id=alert.intersection_id,
        road_id=alert.road_id,
        direction=alert.direction,
        priority_level=alert.priority_level,
        eta_seconds=alert.eta_seconds,
        require_green_corridor=True
    )
    
    db_vehicle = await crud.emergency_vehicle.create(
        db, obj_in=vehicle_data, detected_at=beijing_now()
    )
    
    logger.info(
        f"紧急车辆上报: device={alert.device_id}, type={alert.vehicle_type}, "
        f"intersection={alert.intersection_id}, road={alert.road_id}"
    )
    
    # 获取该路口当前的紧急车辆列表
    approaching = await crud.emergency_vehicle.get_approaching(db, alert.intersection_id)
    vehicle_dicts = [
        {
            "id": str(v.id),
            "vehicle_type": v.vehicle_type,
            "road_id": v.road_id,
            "eta_seconds": v.eta_seconds
        }
        for v in approaching
    ]
    
    # 获取活跃事故
    incidents = await crud.incident.get_active_by_intersection(db, alert.intersection_id)
    incident_dicts = [
        {
            "id": str(i.id),
            "incident_type": i.incident_type,
            "severity": i.severity,
            "road_id": i.road_id,
            "estimated_duration": i.estimated_duration
        }
        for i in incidents
    ]
    
    # 生成信号决策
    service = SignalDecisionService()
    commands = await service.decide_signals(
        alert.intersection_id,
        [],  # 事故响应不依赖预测
        incident_dicts,
        vehicle_dicts
    )
    
    # 写入 HTTP 命令队列
    signal_adjusted = False
    for cmd in commands:
        try:
            queued_command = await device_command_service.create_signal_command(
                db,
                signal_command=cmd,
                log_result="queued"
            )
            if queued_command:
                signal_adjusted = True
        except ValueError as e:
            logger.warning(f"紧急车辆联动信号命令入队失败: {e}")
    
    return {
        "status": "ok",
        "vehicle_id": str(db_vehicle.id),
        "approaching_count": len(approaching),
        "signal_adjusted": signal_adjusted,
        "commands_sent": len(commands)
    }


@router.patch("/{vehicle_id}/clear")
async def clear_emergency_vehicle(
    vehicle_id: UUID,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    清除紧急车辆记录（车辆已通过路口）
    """
    vehicle = await crud.emergency_vehicle.get(db, id=vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="紧急车辆不存在")
    
    await crud.emergency_vehicle.update_status(db, vehicle_id=vehicle_id, status="passed")
    
    logger.info(f"紧急车辆已通过: id={vehicle_id}")
    
    return {"status": "ok", "message": "紧急车辆已清除"}


@router.post("/check-passage", response_model=CheckPassageResponse)
async def check_vehicle_passage(
    request: CheckPassageRequest,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    检查车辆是否有通行权限
    - 外部车辆（数据库中不存在）：不予放行
    - 危险品车辆（type='dangerous'）：不予放行
    - 其他车辆：予以放行
    """
    # 查询车辆
    vehicle = await crud.vehicle.get_by_license_plate(db, license_plate=request.license_plate)
    
    if not vehicle:
        return CheckPassageResponse(
            allowed=False,
            reason="外部车辆",
            vehicle_id=None,
            vehicle_type=None
        )
    
    if vehicle.type == "dangerous":
        return CheckPassageResponse(
            allowed=False,
            reason="危险品车辆禁止通行",
            vehicle_id=str(vehicle.id),
            vehicle_type=vehicle.type
        )
    
    return CheckPassageResponse(
        allowed=True,
        reason="车辆类型正常",
        vehicle_id=str(vehicle.id),
        vehicle_type=vehicle.type
    )
