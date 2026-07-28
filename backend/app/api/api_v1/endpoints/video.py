"""
视频流 API 端点

提供视频流管理和播放功能。
"""
import asyncio
import logging
import mimetypes
import os
import socket
import time
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.core import deps
from app.services.mediamtx_service import mediamtx_service
from app.services.rtsp_proxy import rtsp_proxy_service, StreamConfig, probe_rtsp_codec, is_raw_stream_supported
from app.schemas.device import RTSPStreamResponse
from app.api.api_v1.endpoints.static_video import build_static_media_payload

router = APIRouter()
logger = logging.getLogger(__name__)

RTSP_PROBE_SUCCESS_TTL = 60
RTSP_PROBE_FAILURE_TTL = 5
rtsp_probe_cache: Dict[str, Tuple[float, Optional[Dict]]] = {}
rtsp_probe_locks: Dict[str, asyncio.Lock] = {}


async def _probe_rtsp_codec_cached(rtsp_url: str) -> Optional[Dict]:
    """在线程中探测RTSP，并抑制同一地址的重复探测。"""
    normalized_url = _normalize_rtsp_url(rtsp_url)
    if not normalized_url:
        return None

    now = time.monotonic()
    cached = rtsp_probe_cache.get(normalized_url)
    if cached and cached[0] > now:
        return cached[1]

    lock = rtsp_probe_locks.setdefault(normalized_url, asyncio.Lock())
    async with lock:
        now = time.monotonic()
        cached = rtsp_probe_cache.get(normalized_url)
        if cached and cached[0] > now:
            return cached[1]

        result = await asyncio.to_thread(probe_rtsp_codec, normalized_url)
        ttl = RTSP_PROBE_SUCCESS_TTL if result else RTSP_PROBE_FAILURE_TTL
        rtsp_probe_cache[normalized_url] = (time.monotonic() + ttl, result)

        if len(rtsp_probe_cache) > 64:
            current = time.monotonic()
            for url, entry in list(rtsp_probe_cache.items()):
                if entry[0] <= current:
                    rtsp_probe_cache.pop(url, None)
                    rtsp_probe_locks.pop(url, None)

        return result


async def _register_stream_nonblocking(config: StreamConfig) -> bool:
    if config.rtsp_url and not config.rtsp_url.startswith("testsrc") and not config.codec_name:
        codec_info = await _probe_rtsp_codec_cached(config.rtsp_url)
        if codec_info:
            config.set_codec_info(codec_info)
    return rtsp_proxy_service.register_stream(config, auto_probe=False)


def _normalize_camera_lookup_id(stream_id: str) -> str:
    return stream_id[4:] if stream_id.startswith("cam_") else stream_id


def _is_mediamtx_rtsp_path_online(stream_name: str) -> bool:
    rtsp_base = mediamtx_service.rtsp_base_url
    if not rtsp_base:
        return False

    parsed = rtsp_base.split("://", 1)
    address = parsed[1] if len(parsed) == 2 else parsed[0]
    host_port = address.split("/", 1)[0]

    if ":" not in host_port:
        return False

    host, port_text = host_port.rsplit(":", 1)
    try:
        port = int(port_text)
    except ValueError:
        return False

    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def _normalize_rtsp_url(rtsp_url: Optional[str]) -> Optional[str]:
    if rtsp_url is None:
        return None
    normalized = rtsp_url.strip()
    return normalized or None


def _extract_mediamtx_path_from_rtsp_url(rtsp_url: Optional[str]) -> Optional[str]:
    normalized = _normalize_rtsp_url(rtsp_url)
    if not normalized:
        return None

    try:
        parsed = urlparse(normalized)
    except ValueError:
        return None

    path_segments = [segment.strip() for segment in parsed.path.split("/") if segment.strip()]
    if not path_segments:
        return None

    return path_segments[-1]


async def _resolve_stream_source(db: AsyncSession, stream_id: str) -> Tuple[Optional[str], str, Optional[str]]:
    rtsp_url = None
    camera_name = stream_id
    custom_stream_name = None

    stream = await crud.device.get_stream(db, stream_id=stream_id)
    if stream:
        rtsp_url = _normalize_rtsp_url(stream.rtsp_url)
        camera_name = stream.stream_name or stream_id
        custom_stream_name = stream.stream_name
    else:
        camera_id = _normalize_camera_lookup_id(stream_id)
        camera = await crud.camera.get(db, id=camera_id)
        if camera:
            rtsp_url = _normalize_rtsp_url(camera.rtsp_url)
            camera_name = camera.name or camera_id

    return rtsp_url, camera_name, custom_stream_name


# ==================== 流管理 ====================

@router.get("/streams")
async def list_streams(
    db: AsyncSession = Depends(deps.get_db),
):
    """获取所有视频流"""
    streams = rtsp_proxy_service.get_all_stream_ids()
    return {
        "total": len(streams),
        "streams": [rtsp_proxy_service.get_stream_status(stream_id) for stream_id in streams]
    }


@router.get("/streams/{stream_id}/status")
async def get_stream_status(
    stream_id: str,
):
    """获取指定流的状态"""
    status = rtsp_proxy_service.get_stream_status(stream_id)
    if status.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="流不存在")
    return status


@router.post("/streams/{stream_id}/start")
async def start_stream(
    stream_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """启动视频流"""
    # 从数据库获取流配置
    stream = await crud.device.get_stream(db, stream_id=stream_id)
    if not stream:
        raise HTTPException(status_code=404, detail="流配置不存在")
    
    # 注册到代理服务
    config = StreamConfig(
        stream_id=stream_id,
        rtsp_url=stream.rtsp_url,
        fps=stream.fps,
        resolution=stream.resolution,
        buffer_seconds=stream.buffer_seconds
    )
    
    await _register_stream_nonblocking(config)
    
    # 如果有 RTSP URL，尝试启动
    if stream.rtsp_url:
        rtsp_proxy_service.start_rtsp_pull(stream_id)
    
    return {
        "status": "ok",
        "stream_id": stream_id,
        "message": "流已启动"
    }


@router.post("/streams/{stream_id}/stop")
async def stop_stream(
    stream_id: str,
):
    """停止视频流"""
    rtsp_proxy_service.stop_rtsp_pull(stream_id)
    
    return {
        "status": "ok",
        "stream_id": stream_id,
        "message": "流已停止"
    }


@router.post("/streams/{stream_id}/restart")
async def restart_stream(
    stream_id: str,
):
    """重启视频流"""
    rtsp_proxy_service.stop_rtsp_pull(stream_id)
    rtsp_proxy_service.start_rtsp_pull(stream_id)
    
    return {
        "status": "ok",
        "stream_id": stream_id,
        "message": "流已重启"
    }


# ==================== 编码探测 ====================

@router.get("/streams/{stream_id}/probe")
async def probe_stream_codec(
    stream_id: str,
    db: AsyncSession = Depends(deps.get_db),
):
    """
    探测视频流的编码信息

    返回流的编码类型、分辨率、帧率等信息。
    支持的编码类型：
    - h264: H.264 编码，可直接复制（零转码）
    - hevc/h265: HEVC(H.265) 编码，可直接复制
    - mjpeg: Motion JPEG，需要转码
    - 其他: 需要转码
    """
    # 从数据库获取流配置
    stream = await crud.device.get_stream(db, stream_id=stream_id)
    if not stream:
        raise HTTPException(status_code=404, detail="流配置不存在")

    if not stream.rtsp_url:
        raise HTTPException(status_code=400, detail="流未配置 RTSP 地址")

    # 探测编码
    codec_info = await _probe_rtsp_codec_cached(stream.rtsp_url)

    if not codec_info:
        raise HTTPException(status_code=500, detail="无法探测编码信息，请检查 RTSP 地址是否可访问")

    return {
        "stream_id": stream_id,
        "codec_name": codec_info.get("codec_name"),
        "width": codec_info.get("width"),
        "height": codec_info.get("height"),
        "fps": codec_info.get("fps"),
        "pix_fmt": codec_info.get("pix_fmt"),
        "profile": codec_info.get("profile"),
        "bit_rate": codec_info.get("bit_rate"),
        "can_use_copy_mode": is_raw_stream_supported(codec_info.get("codec_name", "")),
        "recommendation": "建议使用零转码模式（HLS -c copy）" if is_raw_stream_supported(codec_info.get("codec_name", "")) else "需要转码为 H.264"
    }


# ==================== HLS 流 ====================

@router.get("/streams/{stream_id}/playback")
async def get_playback_info(
    stream_id: str,
    db: AsyncSession = Depends(deps.get_db),
    source_type: str = Query(None, description="视频源类型: rtsp/static/test"),
    static_video_id: str = Query(None, description="静态视频ID"),
    quality: str = Query("720p", description="视频质量: 720p/480p"),
    force_transcode: bool = Query(False, description="是否强制转码"),
    use_test_stream: bool = Query(False, description="RTSP不可用时使用测试流"),
):
    """获取统一播放描述，供前端优先使用 WebRTC，失败回退 HLS。"""
    if source_type == "static":
        if not static_video_id:
            raise HTTPException(status_code=400, detail="静态视频模式需要提供 static_video_id")

        video = await crud.static_video.get(db, id=static_video_id)
        if not video:
            raise HTTPException(status_code=404, detail="静态视频不存在")
        if video.status != "ready":
            raise HTTPException(status_code=400, detail=f"视频状态不正确: {video.status}")
        if not os.path.exists(video.file_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")

        return {
            "stream_id": stream_id,
            **build_static_media_payload(video, quality),
            "source_type": "static",
            "static_video_id": static_video_id,
            "quality": quality,
            "mode": f"静态视频 ({video.name})",
            "status": "ready",
            "preferred_protocol": None,
            "fallback_order": [],
            "protocols": {},
            "recommendation": "使用轻量静态演示媒体直链播放",
        }

    effective_source_type = "test" if source_type == "test" or use_test_stream else (source_type or "rtsp")
    rtsp_url, camera_name, custom_stream_name = await _resolve_stream_source(db, stream_id)

    resolved_path_suffix = (
        _extract_mediamtx_path_from_rtsp_url(rtsp_url)
        or custom_stream_name
        or stream_id
    )
    stream_name = mediamtx_service.build_stream_name(
        resolved_path_suffix,
        source_type=effective_source_type,
    )
    published_path_fallback = False
    if effective_source_type == "rtsp" and not rtsp_url:
        published_path_fallback = await asyncio.to_thread(_is_mediamtx_rtsp_path_online, stream_name)

    if effective_source_type == "rtsp" and not rtsp_url and not published_path_fallback:
        raise HTTPException(status_code=404, detail="流配置不存在或未配置 RTSP 地址")

    codec_name = None
    use_copy_mode = False
    recommendation = "优先 WebRTC，失败回退 HLS"

    if published_path_fallback:
        camera_name = f"{camera_name} (MediaMTX 已发布)"
        recommendation = "检测到已发布的 RTSP 路径，前端可直接使用 WebRTC/HLS 播放"

    if effective_source_type == "rtsp" and rtsp_url:
        codec_info = await _probe_rtsp_codec_cached(rtsp_url)
        codec_name = codec_info.get("codec_name") if codec_info else None
        use_copy_mode = bool(codec_name and is_raw_stream_supported(codec_name) and not force_transcode)
        recommendation = "零转码模式 CPU 占用极低，前端优先 WebRTC，失败回退 HLS" if use_copy_mode else recommendation

    descriptor = mediamtx_service.build_playback_descriptor(
        stream_id=stream_id,
        source_type=effective_source_type,
        stream_name=stream_name,
        codec_name=codec_name,
        mode="测试流（演示模式）" if effective_source_type == "test" else f"实时视频 ({camera_name})",
        recommendation=recommendation,
        include_webrtc=True,
        include_hls=True,
        extra={
            "camera_name": camera_name,
            "use_copy_mode": use_copy_mode,
            "force_transcode": force_transcode,
        },
    )

    return descriptor


@router.get("/streams/{stream_id}/hls-url")
async def get_hls_url(
    stream_id: str,
    db: AsyncSession = Depends(deps.get_db),
    source_type: str = Query(None, description="视频源类型: rtsp/static/test"),
    static_video_id: str = Query(None, description="静态视频ID"),
    quality: str = Query("720p", description="视频质量: 720p/480p"),
    force_transcode: bool = Query(False, description="是否强制转码"),
    use_test_stream: bool = Query(False, description="RTSP不可用时使用测试流"),
):
    """
    获取 HLS 流地址，支持视频源自由切换

    source_type 优先级:
    1. source_type=static + static_video_id → 使用静态视频
    2. source_type=rtsp → 使用 RTSP 流
    3. source_type=test → 使用测试流
    4. 不传参数 → 使用摄像头默认配置

    切换示例:
    - /streams/cam_1/hls-url?source_type=static&static_video_id=sv_xxx&quality=720p
    - /streams/cam_1/hls-url?source_type=rtsp
    - /streams/cam_1/hls-url?source_type=test
    """
    # 保存视频源配置到数据库
    camera_obj = await crud.camera.get(db, id=_normalize_camera_lookup_id(stream_id))
    if camera_obj:
        update_data = {
            "video_source_type": source_type or "rtsp",
            "video_source_id": static_video_id if source_type == "static" else None,
            "video_quality": quality if source_type == "static" else "720p"
        }
        await crud.camera.update(db, db_obj=camera_obj, obj_in=update_data)
        logger.info(f"保存视频源配置: {stream_id} -> {update_data}")

    # 1. 静态视频模式
    if source_type == "static":
        if not static_video_id:
            raise HTTPException(status_code=400, detail="静态视频模式需要提供 static_video_id")

        # 获取静态视频信息
        video = await crud.static_video.get(db, id=static_video_id)
        if not video:
            raise HTTPException(status_code=404, detail="静态视频不存在")

        if video.status != "ready":
            raise HTTPException(status_code=400, detail=f"视频状态不正确: {video.status}")

        if not os.path.exists(video.file_path):
            raise HTTPException(status_code=404, detail="视频文件不存在")

        return {
            "stream_id": stream_id,
            **build_static_media_payload(video, quality),
            "source_type": "static",
            "static_video_id": static_video_id,
            "quality": quality,
            "mode": f"静态视频 ({video.name})",
            "recommendation": "使用轻量静态演示媒体直链播放",
        }

    # 2. 测试流模式
    if source_type == "test" or use_test_stream:
        hls_url = rtsp_proxy_service.get_or_create_test_stream(stream_id)
        if hls_url:
            logger.info(f"切换到测试流: {stream_id}")
            return {
                "stream_id": stream_id,
                "hls_url": hls_url,
                "full_url": f"/hls/{stream_id}/index.m3u8",
                "source_type": "test",
                "mode": "测试流（演示模式）",
                "recommendation": "使用测试视频流"
            }
        raise HTTPException(status_code=500, detail="启动测试流失败")

    # 3. RTSP 实时流模式（默认）
    rtsp_url = None
    camera_name = stream_id

    # 尝试从 DeviceRTSPStream 获取
    stream = await crud.device.get_stream(db, stream_id=stream_id)
    if stream:
        rtsp_url = stream.rtsp_url
        camera_name = stream.stream_name or stream_id
    else:
        # 尝试从 Camera 获取（支持 cam_Cxxx 格式）
        if stream_id.startswith("cam_"):
            camera_id = stream_id.replace("cam_", "")
            camera = await crud.camera.get(db, id=camera_id)
            if camera:
                rtsp_url = camera.rtsp_url
                camera_name = camera.name or camera_id

    if not rtsp_url:
        raise HTTPException(status_code=404, detail="流配置不存在或未配置 RTSP 地址")

    # 注册流配置
    config = StreamConfig(
        stream_id=stream_id,
        rtsp_url=rtsp_url,
        fps=25,
        resolution="640x480",
        buffer_seconds=5
    )

    # 确保流已注册（会触发编码探测）
    await _register_stream_nonblocking(config)

    # 获取编码信息
    codec_name = config.codec_name
    use_copy_mode = config.is_raw_stream_supported() and not force_transcode

    # 启动 HLS 输出
    hls_url = rtsp_proxy_service.start_hls_output(stream_id, force_transcode=force_transcode)

    if not hls_url:
        raise HTTPException(status_code=500, detail="无法启动 HLS 输出")

    logger.info(f"切换到 RTSP 流: {stream_id}")

    return {
        "stream_id": stream_id,
        "hls_url": hls_url,
        "full_url": f"/api/v1/video/hls/{stream_id}/index.m3u8",
        "source_type": "rtsp",
        "codec_name": codec_name,
        "use_copy_mode": use_copy_mode,
        "mode": "RTSP 实时流" if use_copy_mode else "RTSP 转码",
        "recommendation": "零转码模式 CPU 占用极低" if use_copy_mode else "使用转码模式"
    }


# ==================== 代理推流 ====================

@router.post("/proxy/push")
async def push_frame(
    camera_id: str,
    frame_data: bytes,
):
    """
    代理推流接收点
    
    开发板可以通过此接口推送 JPEG 帧。
    """
    success = rtsp_proxy_service.handle_jpeg_push(camera_id, frame_data)
    
    return {
        "status": "ok" if success else "error",
        "camera_id": camera_id
    }


# ==================== WebSocket 连接信息 ====================

@router.get("/streams/{stream_id}/ws-url")
async def get_websocket_url(
    stream_id: str,
):
    """获取 WebSocket 连接地址"""
    return {
        "stream_id": stream_id,
        "ws_url": f"ws://<server>:9999/{stream_id}",
        "port": 9999,
        "protocol": "websocket"
    }


# ==================== 统计信息 ====================

@router.get("/statistics")
async def get_statistics():
    """获取视频流统计信息"""
    return rtsp_proxy_service.get_stats()


# ==================== 批量操作 ====================

@router.post("/streams/batch-start")
async def batch_start_streams(
    stream_ids: List[str],
    db: AsyncSession = Depends(deps.get_db),
):
    """批量启动流"""
    results = []
    
    for stream_id in stream_ids:
        try:
            stream = await crud.device.get_stream(db, stream_id=stream_id)
            if stream:
                config = StreamConfig(
                    stream_id=stream_id,
                    rtsp_url=stream.rtsp_url,
                    fps=stream.fps
                )
                await _register_stream_nonblocking(config)
                if stream.rtsp_url:
                    rtsp_proxy_service.start_rtsp_pull(stream_id)
                results.append({"stream_id": stream_id, "success": True})
            else:
                results.append({"stream_id": stream_id, "success": False, "error": "配置不存在"})
        except Exception as e:
            results.append({"stream_id": stream_id, "success": False, "error": str(e)})
    
    success_count = sum(1 for r in results if r["success"])
    
    return {
        "total": len(stream_ids),
        "success": success_count,
        "failed": len(stream_ids) - success_count,
        "results": results
    }


@router.post("/streams/batch-stop")
async def batch_stop_streams(
    stream_ids: List[str],
):
    """批量停止流"""
    results = []
    
    for stream_id in stream_ids:
        try:
            rtsp_proxy_service.stop_rtsp_pull(stream_id)
            results.append({"stream_id": stream_id, "success": True})
        except Exception as e:
            results.append({"stream_id": stream_id, "success": False, "error": str(e)})
    
    success_count = sum(1 for r in results if r["success"])
    
    return {
        "total": len(stream_ids),
        "success": success_count,
        "failed": len(stream_ids) - success_count,
        "results": results
    }


# ==================== 流缓冲控制 ====================

@router.get("/streams/{stream_id}/buffer")
async def get_buffer_info(
    stream_id: str,
):
    """获取流缓冲区信息"""
    buffer = rtsp_proxy_service.get_buffer(stream_id)
    
    if not buffer:
        raise HTTPException(status_code=404, detail="缓冲区不存在")
    
    return {
        "stream_id": stream_id,
        "frame_count": buffer.frame_count,
        "bytes_count": buffer.bytes_count,
        "status": buffer.status,
        "last_update": buffer.last_update,
        "fps": buffer.fps,
        "buffer_size": len(buffer.frames)
    }


@router.delete("/streams/{stream_id}/buffer")
async def clear_buffer(
    stream_id: str,
):
    """清空流缓冲区"""
    buffer = rtsp_proxy_service.get_buffer(stream_id)
    
    if not buffer:
        raise HTTPException(status_code=404, detail="缓冲区不存在")
    
    buffer.clear()
    
    return {
        "status": "ok",
        "stream_id": stream_id,
        "message": "缓冲区已清空"
    }
