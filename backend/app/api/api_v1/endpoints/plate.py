"""
车牌查询 API 端点
"""
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app import crud
from app.core import deps

router = APIRouter()


def _public_media_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    marker = "/api/v1/"
    index = url.find(marker)
    return url[index:] if index >= 0 else url


@router.get("/recent")
async def get_recent_plates(
    intersection_id: Optional[str] = Query(None, description="路口ID筛选"),
    minutes: int = Query(5, ge=1, le=1440, description="最近多少分钟"),
    limit: int = Query(50, ge=1, le=200, description="返回数量"),
    dedupe: bool = Query(
        True,
        description=(
            "是否按 (路口, 车牌号) 去重。"
            "True(默认): 同一辆车同一路口只取最新一条，便于看车辆清单；"
            "False: 不去重，按时间流返回原始识别记录，便于看车流量。"
        ),
    ),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    查询最近上传的车牌记录。

    可用于前端展示 5 分钟窗口内的车牌识别结果。

    每条 plate 附带：
        - image_id
        - image_url
    （LEFT OUTER JOIN plate_images；无图时为 None）

    SQL 直接用 text() 写，是为了：
      - 显式 cast $1::timestamptz，避免 SQLAlchemy+asyncpg 默认 cast 到 timestamptz 失败
    """
    start_time = datetime.now(timezone.utc) - timedelta(minutes=minutes)

    # 用 SQL 的 EXTRACT/EPOCH 排序可避免 timezone-aware 参数与 timestamptz 列比较时的 cast 痛点
    # 这里采用 raw SQL + 显式 ::timestamptz cast
    intersection_clause = ""
    params: dict = {"start_time": start_time, "limit": limit}
    if intersection_id:
        intersection_clause = "AND r.intersection_id = :intersection_id"
        params["intersection_id"] = intersection_id

    # SELECT 字段抽出来，分支 A/B 共用，避免漏字段
    plate_fields = """
        r.id, r.device_id, r.plate_number, r.plate_color,
        r.intersection_id, r.road_id, r.lane_id, r.direction,
        r.vehicle_type, r.vehicle_color, r.vehicle_brand,
        r.speed, r.confidence,
        r.capture_time AS record_capture_time,
        r.created_at AS record_created_at,
        r.extra_data,
        (SELECT pi.id FROM plate_images pi WHERE pi.record_id = r.id
         ORDER BY CASE WHEN pi.file_name ILIKE '%vehicle%' THEN 0 ELSE 1 END, pi.created_at
         LIMIT 1) AS image_id,
        (SELECT pi.file_url FROM plate_images pi WHERE pi.record_id = r.id
         ORDER BY CASE WHEN pi.file_name ILIKE '%vehicle%' THEN 0 ELSE 1 END, pi.created_at
         LIMIT 1) AS image_file_url,
        (SELECT pi.file_url FROM plate_images pi WHERE pi.record_id = r.id
         AND pi.file_name ILIKE '%vehicle%' ORDER BY pi.created_at LIMIT 1) AS vehicle_image_url,
        (SELECT pi.file_url FROM plate_images pi WHERE pi.record_id = r.id
         AND pi.file_name ILIKE '%plate%' ORDER BY pi.created_at LIMIT 1) AS plate_image_url
    """

    if dedupe:
        # 分支 A：按 (路口, 车牌) 去重 + 最新优先
        sql = text(f"""
            WITH ranked_records AS (
                SELECT
                    r.*,
                    ROW_NUMBER() OVER (
                        PARTITION BY r.intersection_id, r.plate_number
                        ORDER BY r.created_at DESC
                    ) AS row_num
                FROM license_plate_records r
                WHERE r.created_at >= CAST(:start_time AS TIMESTAMP WITH TIME ZONE)
                  AND r.plate_number IS NOT NULL
                  AND BTRIM(r.plate_number) <> ''
                  {intersection_clause}
            )
            SELECT
                {plate_fields}
            FROM ranked_records r
            WHERE r.row_num = 1
            ORDER BY r.created_at DESC
            LIMIT :limit
        """)
    else:
        # 分支 B：不去重，按时间流返回原始识别记录
        sql = text(f"""
            SELECT
                {plate_fields}
            FROM license_plate_records r
            WHERE r.created_at >= CAST(:start_time AS TIMESTAMP WITH TIME ZONE)
              AND r.plate_number IS NOT NULL
              AND BTRIM(r.plate_number) <> ''
              {intersection_clause}
            ORDER BY r.created_at DESC
            LIMIT :limit
        """)

    result = await db.execute(sql, params)
    rows = result.mappings().all()

    plates = []
    for row in rows:
        extra = row.get("extra_data")
        camera_id = extra.get("camera_id") if isinstance(extra, dict) else None

        capture = row["record_capture_time"]
        plates.append({
            "plate_number": row["plate_number"],
            "plate_color": row["plate_color"],
            "vehicle_type": row["vehicle_type"],
            "vehicle_color": row["vehicle_color"],
            "vehicle_brand": row["vehicle_brand"],
            "speed": row["speed"],
            "confidence": row["confidence"],
            "intersection_id": row["intersection_id"],
            "road_id": row["road_id"],
            "lane_id": row["lane_id"],
            "direction": row["direction"],
            "capture_time": capture.isoformat() if capture else None,
            "camera_id": camera_id,
            "image_id": str(row["image_id"]) if row["image_id"] else None,
            "image_url": _public_media_url(row["image_file_url"]),
            "vehicle_image_url": _public_media_url(row["vehicle_image_url"]),
            "plate_image_url": _public_media_url(row["plate_image_url"]),
        })

    return {
        "plates": plates,
        "total": len(plates),
        "minutes": minutes,
        "intersection_id": intersection_id,
        "dedupe": dedupe,
    }
