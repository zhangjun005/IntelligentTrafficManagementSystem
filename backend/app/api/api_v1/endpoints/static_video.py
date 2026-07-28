"""
静态视频 API 端点

提供静态视频的上传、删除、列表和播放控制功能。
支持与 RTSP 流自由切换。
"""
import asyncio
import mimetypes
import os
import uuid
import logging
import subprocess
import json
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.core.config import settings
from app.models.static_video import StaticVideo

router = APIRouter()
logger = logging.getLogger(__name__)
video_conversion_semaphore = asyncio.Semaphore(1)

# 静态视频存储目录 - 2026-07-20 从 os.getenv 迁移至 settings
STATIC_VIDEO_DIR = settings.STATIC_VIDEO_DIR

# 确保目录存在
os.makedirs(STATIC_VIDEO_DIR, exist_ok=True)


def resolve_static_media_path(video: StaticVideo, quality: Optional[str] = None) -> Path:
    media_path = Path(video.file_path)
    suffix = media_path.suffix.lower()

    if suffix in {".gif", ".webp", ".apng"}:
        return media_path

    normalized_quality = (quality or "").lower()
    if normalized_quality in {"480p", "720p"}:
        candidate_path = media_path.with_name(f"{media_path.stem}_{normalized_quality}{media_path.suffix}")
        if candidate_path.exists():
            return candidate_path
        logger.warning("静态视频派生文件不存在，回退原文件: %s", candidate_path)

    return media_path


def build_static_media_payload(video: StaticVideo, quality: Optional[str] = None) -> dict:
    media_path = resolve_static_media_path(video, quality)
    suffix = media_path.suffix.lower()
    mime_type = mimetypes.guess_type(str(media_path))[0] or "application/octet-stream"
    media_type = "video"

    if suffix in {".gif", ".webp", ".apng"}:
        media_type = "image"

    return {
        "media_url": f"/static-media/{media_path.name}",
        "media_type": media_type,
        "mime_type": mime_type,
        "selected_quality": quality if media_path != Path(video.file_path) else "source",
        "loop": True,
        "muted": True,
        "autoplay": True,
        "playsinline": True,
    }


def generate_video_variants(file_path: str) -> None:
    """为静态视频生成低分辨率低帧率派生文件，减轻前端解码和绘制压力。"""
    source_path = Path(file_path)
    if source_path.suffix.lower() not in {".mp4", ".avi", ".mkv", ".mov", ".flv", ".webm"}:
        return

    variant_configs = {
        "720p": {
            "height": 720,
            "fps": 15,
            "video_bitrate": "1200k",
            "maxrate": "1500k",
            "bufsize": "2400k",
            "audio_bitrate": "96k",
        },
        "480p": {
            "height": 480,
            "fps": 15,
            "video_bitrate": "500k",
            "maxrate": "700k",
            "bufsize": "1000k",
            "audio_bitrate": "64k",
        },
    }

    for quality, config in variant_configs.items():
        output_path = source_path.with_name(f"{source_path.stem}_{quality}{source_path.suffix}")
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(source_path),
            "-vf",
            f"fps={config['fps']},scale=-2:{config['height']}:flags=lanczos",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "25",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-b:v",
            config["video_bitrate"],
            "-maxrate",
            config["maxrate"],
            "-bufsize",
            config["bufsize"],
            "-an",
            str(output_path),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            if output_path.exists():
                output_path.unlink()
            raise RuntimeError(f"生成 {quality} 派生文件失败: {result.stderr.strip()}")

        logger.info("静态视频派生文件生成完成: %s -> %s", quality, output_path)


def get_video_metadata(file_path: str) -> dict:
    """使用 ffprobe 获取视频元数据"""
    cmd = [
        'ffprobe',
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        '-show_streams',
        file_path
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            streams = data.get('streams', [])
            format_info = data.get('format', {})

            # 找到视频流
            video_stream = None
            for stream in streams:
                if stream.get('codec_type') == 'video':
                    video_stream = stream
                    break

            if video_stream:
                # 解析帧率
                fps_str = video_stream.get('r_frame_rate', '0/1')
                try:
                    num, denom = fps_str.split('/')
                    fps = float(num) / float(denom) if float(denom) > 0 else 0
                except:
                    fps = 0

                return {
                    'duration': float(format_info.get('duration', 0)),
                    'width': video_stream.get('width', 0),
                    'height': video_stream.get('height', 0),
                    'fps': round(fps, 2),
                    'codec': video_stream.get('codec_name', 'unknown')
                }
    except Exception as e:
        logger.warning(f"获取视频元数据失败: {e}")

    return {}


# ==================== 静态视频管理 ====================

@router.get("/", response_model=List[dict])
async def list_static_videos(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取所有静态视频列表
    """
    videos = await crud.static_video.get_multi(db, skip=skip, limit=limit)
    return [
        {
            "id": v.id,
            "name": v.name,
            "filename": v.filename,
            "file_size": v.file_size,
            "duration": v.duration,
            "width": v.width,
            "height": v.height,
            "fps": v.fps,
            "codec": v.codec,
            "status": v.status,
            "play_count": v.play_count,
            "tags": v.tags,
            "description": v.description,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            **build_static_media_payload(v, "720p"),
        }
        for v in videos
    ]


@router.get("/{video_id}")
async def get_static_video(
    video_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    获取单个静态视频详情
    """
    video = await crud.static_video.get(db, id=video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")

    return {
        "id": video.id,
        "name": video.name,
        "filename": video.filename,
        "file_path": video.file_path,
        "file_size": video.file_size,
        "duration": video.duration,
        "width": video.width,
        "height": video.height,
        "fps": video.fps,
        "codec": video.codec,
        "status": video.status,
        "play_count": video.play_count,
        "tags": video.tags,
        "description": video.description,
        "created_at": video.created_at.isoformat() if video.created_at else None,
        **build_static_media_payload(video, "720p"),
    }


@router.post("/", response_model=dict)
async def upload_static_video(
    name: str = Query(..., description="视频显示名称"),
    file: UploadFile = File(..., description="视频文件"),
    tags: Optional[str] = Query(None, description="标签，逗号分隔"),
    description: Optional[str] = Query(None, description="视频描述"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    上传静态视频

    支持格式: MP4, AVI, MKV, MOV, FLV, WEBM, GIF, WEBP, APNG
    """
    # 验证文件类型
    allowed_extensions = {'.mp4', '.avi', '.mkv', '.mov', '.flv', '.webm', '.gif', '.webp', '.apng'}
    file_ext = os.path.splitext(file.filename)[1].lower()

    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式。仅支持: {', '.join(allowed_extensions)}"
        )

    # 生成唯一ID和文件路径
    video_id = f"sv_{uuid.uuid4().hex[:12]}"
    safe_filename = f"{video_id}{file_ext}"
    file_path = os.path.join(STATIC_VIDEO_DIR, safe_filename)

    # 保存文件
    try:
        file_size = 0
        with open(file_path, 'wb') as f:
            while chunk := await file.read(1024 * 1024):
                await asyncio.to_thread(f.write, chunk)
                file_size += len(chunk)

        # FFprobe 和 FFmpeg 放在线程中等待，避免阻塞唯一的 API 事件循环。
        # 单任务限制可防止多次上传同时占满服务器 CPU。
        async with video_conversion_semaphore:
            metadata = await asyncio.to_thread(get_video_metadata, file_path)
            await asyncio.to_thread(generate_video_variants, file_path)

        # 创建数据库记录
        video = await crud.static_video.create(
            db,
            obj_in={
                "id": video_id,
                "name": name,
                "filename": file.filename,
                "file_path": file_path,
                "file_size": file_size,
                "duration": metadata.get('duration'),
                "width": metadata.get('width'),
                "height": metadata.get('height'),
                "fps": metadata.get('fps'),
                "codec": metadata.get('codec'),
                "status": "ready",
                "tags": tags,
                "description": description,
            }
        )

        logger.info(f"静态视频上传成功: {video_id} -> {file_path}")

        return {
            "id": video.id,
            "name": video.name,
            "filename": video.filename,
            "file_size": video.file_size,
            "duration": video.duration,
            "width": video.width,
            "height": video.height,
            "status": video.status,
            "message": "上传成功"
        }

    except Exception as e:
        # 清理已上传的文件
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")


@router.delete("/{video_id}")
async def delete_static_video(
    video_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    删除静态视频
    """
    video = await crud.static_video.get(db, id=video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")

    # 删除文件
    if os.path.exists(video.file_path):
        os.remove(video.file_path)
        logger.info(f"删除视频文件: {video.file_path}")

    # 删除数据库记录
    await crud.static_video.remove(db, id=video_id)

    return {"message": "删除成功", "id": video_id}


@router.post("/{video_id}/play")
async def play_static_video(
    video_id: str,
    quality: str = Query("720p", description="视频质量: 720p/480p"),
    db: AsyncSession = Depends(deps.get_db),
):
    """
    启动静态视频播放，返回 HLS URL

    这个接口会被 video.py 的 get_hls_url 调用，用于切换到静态视频源。
    """
    video = await crud.static_video.get(db, id=video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")

    if video.status != "ready":
        raise HTTPException(status_code=400, detail=f"视频状态不正确: {video.status}")

    if not os.path.exists(video.file_path):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    # 更新播放次数
    video.play_count += 1

    return {
        "video_id": video_id,
        "quality": quality,
        "stream_id": f"static_{video_id}",
        "message": "演示媒体已就绪",
        **build_static_media_payload(video, quality),
    }


@router.post("/{video_id}/stop")
async def stop_static_video(
    video_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    停止静态视频播放
    """
    from app.services.rtsp_proxy import rtsp_proxy_service

    video = await crud.static_video.get(db, id=video_id)
    if not video:
        raise HTTPException(status_code=404, detail="视频不存在")

    # 停止 HLS 输出
    rtsp_proxy_service.stop_static_video_hls(f"static_{video_id}")

    return {"message": "播放已停止", "video_id": video_id}
