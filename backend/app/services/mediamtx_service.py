"""
MediaMTX 播放地址与流标识封装。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.config import settings


class MediaMTXService:
    """统一封装 MediaMTX 的播放地址生成逻辑。"""

    @property
    def rtsp_base_url(self) -> str:
        return settings.MEDIAMTX_RTSP_BASE_URL.rstrip("/")

    @staticmethod
    def normalize_stream_name(stream_name: str) -> str:
        return stream_name.strip().replace(" ", "_")

    def build_stream_name(self, stream_name: str, source_type: str = "rtsp") -> str:
        normalized = self.normalize_stream_name(stream_name)
        if source_type == "test" and not normalized.startswith("test_"):
            return f"test_{normalized}"
        return normalized

    def build_protocols(self, stream_name: str, include_webrtc: bool = True, include_hls: bool = True) -> Dict[str, Dict[str, Any]]:
        protocols: Dict[str, Dict[str, Any]] = {}

        if include_webrtc:
            protocols["webrtc"] = {
                "enabled": True,
                "url": f"{settings.MEDIAMTX_WEBRTC_BASE_URL.rstrip('/')}/{stream_name}/whep",
            }

        if include_hls:
            protocols["hls"] = {
                "enabled": True,
                "url": f"{settings.MEDIAMTX_HLS_BASE_URL.rstrip('/')}/{stream_name}/index.m3u8",
            }

        return protocols

    def build_playback_descriptor(
        self,
        *,
        stream_id: str,
        source_type: str,
        stream_name: Optional[str] = None,
        codec_name: Optional[str] = None,
        mode: str = "live",
        status: str = "ready",
        recommendation: Optional[str] = None,
        include_webrtc: bool = True,
        include_hls: bool = True,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        resolved_stream_name = stream_name or self.build_stream_name(stream_id, source_type=source_type)
        protocols = self.build_protocols(
            resolved_stream_name,
            include_webrtc=include_webrtc,
            include_hls=include_hls,
        )

        fallback_order = []
        if settings.MEDIAMTX_WEBRTC_PREFERRED and protocols.get("webrtc", {}).get("enabled"):
            fallback_order.append("webrtc")
        if protocols.get("hls", {}).get("enabled"):
            fallback_order.append("hls")
        if not fallback_order and protocols.get("webrtc", {}).get("enabled"):
            fallback_order.append("webrtc")

        descriptor: Dict[str, Any] = {
            "stream_id": stream_id,
            "source_type": source_type,
            "stream_name": resolved_stream_name,
            "stream_suffix": resolved_stream_name,
            "playback_path": resolved_stream_name,
            "mode": mode,
            "preferred_protocol": fallback_order[0] if fallback_order else None,
            "fallback_order": fallback_order,
            "protocols": protocols,
            "codec": {
                "video": codec_name,
            },
            "status": status,
            "recommendation": recommendation or "优先 WebRTC，失败回退 HLS",
        }

        if extra:
            descriptor.update(extra)

        return descriptor


mediamtx_service = MediaMTXService()
