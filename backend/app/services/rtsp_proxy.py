"""
RTSP 代理服务

提供完整的视频流处理功能：
1. RTSP 流拉取和转码
2. JPEG 推流接收
3. HLS 流输出（供前端播放）
4. WebSocket 实时流
5. 环形缓冲区管理

使用方式：
    # 启动服务
    python -m app.services.rtsp_proxy
    
    # 或在 FastAPI 中集成
    from app.services.rtsp_proxy import rtsp_proxy_service
"""
import asyncio
import base64
import hashlib
import json
import logging
import os
import struct
import subprocess
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, List, Callable, Any, Tuple
from pathlib import Path

from app.core.config import settings
import signal
import sys
import contextlib

logger = logging.getLogger(__name__)


# DistributedLock 已迁移至 app.services.cache.distributed_lock (2026-07-20 阶段 3 子任务 C.2)
# 顶层绑定让本文件内的 "DistributedLock" 仍指向统一实现
from app.services.cache import DistributedLock as DistributedLock  # noqa: F401,F811






# 配置 - 2026-07-20 从 os.getenv 迁移至 settings
HTTP_PORT = settings.RTSP_HTTP_PORT
WS_PORT = settings.RTSP_WS_PORT
HLS_PORT = settings.RTSP_HLS_PORT
HLS_DIR = settings.RTSP_HLS_DIR
BUFFER_FRAMES = settings.RTSP_BUFFER_FRAMES
MAX_BUFFER_BYTES = settings.RTSP_MAX_BUFFER_BYTES
PROBE_TIMEOUT = settings.RTSP_PROBE_TIMEOUT


def probe_rtsp_codec(rtsp_url: str, timeout: int = None) -> Optional[Dict]:
    """
    探测 RTSP 流的编码信息

    Args:
        rtsp_url: RTSP 流地址
        timeout: 超时时间（秒），默认使用 PROBE_TIMEOUT

    Returns:
        编码信息字典，包含以下字段：
        - codec_name: 编码名称（h264, h265, hevc, mjpeg, mpeg4 等）
        - width: 宽度
        - height: 高度
        - fps: 帧率
        - pix_fmt: 像素格式
        - profile: 编码配置（h264/high, h264/main 等）
    """
    if timeout is None:
        timeout = PROBE_TIMEOUT

    cmd = [
        'ffprobe',
        '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=codec_name,width,height,r_frame_rate,pix_fmt,profile,bit_rate',
        '-show_entries', 'format=duration,bit_rate',
        '-of', 'json',
        '-rtsp_transport', 'tcp',
        '-timeout', str(timeout * 1000000),  # ffprobe 使用微秒
        rtsp_url
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 2
        )

        if result.returncode != 0:
            logger.warning(f"ffprobe 探测失败: {result.stderr[:200]}")
            return None

        info = json.loads(result.stdout) if result.stdout else {}

        # 提取视频流信息
        streams = info.get('streams', [])
        format_info = info.get('format', {})

        for stream in streams:
            if stream.get('codec_type') == 'video':
                # 解析帧率
                fps_str = stream.get('r_frame_rate', '0/1')
                try:
                    num, denom = fps_str.split('/')
                    fps = float(num) / float(denom) if denom != '0' else 0
                except:
                    fps = 0

                return {
                    'codec_name': stream.get('codec_name', 'unknown'),
                    'width': stream.get('width', 0),
                    'height': stream.get('height', 0),
                    'fps': round(fps, 2),
                    'pix_fmt': stream.get('pix_fmt', ''),
                    'profile': stream.get('profile', ''),
                    'bit_rate': stream.get('bit_rate', 0) or format_info.get('bit_rate', 0),
                    'duration': float(format_info.get('duration', 0)),
                }

        return None

    except subprocess.TimeoutExpired:
        logger.error(f"ffprobe 探测超时: {rtsp_url}")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"ffprobe JSON 解析失败: {e}")
        return None
    except Exception as e:
        logger.error(f"ffprobe 探测异常: {e}")
        return None


def is_raw_stream_supported(codec_name: str) -> bool:
    """
    判断是否支持直接复制流（不转码）

    Args:
        codec_name: 编码名称

    Returns:
        True 表示可以 -c copy，False 表示需要转码
    """
    supported_codecs = {'h264', 'hevc', 'h265', 'mpeg4', 'vp8', 'vp9'}
    return codec_name.lower() in supported_codecs


@dataclass
class StreamBuffer:
    """流缓冲区"""
    stream_id: str
    frames: deque = field(default_factory=lambda: deque(maxlen=BUFFER_FRAMES))
    frame_times: deque = field(default_factory=deque)  # 时间戳队列
    last_update: float = field(default_factory=time.time)
    frame_count: int = 0
    bytes_count: int = 0
    status: str = "inactive"  # inactive, connecting, active, error
    error_message: str = ""
    rtsp_url: str = ""
    fps: int = 30
    
    def add_frame(self, frame_data: bytes, timestamp: Optional[float] = None):
        """添加帧到缓冲区"""
        if timestamp is None:
            timestamp = time.time()
        
        self.frames.append(frame_data)
        self.frame_times.append(timestamp)
        self.last_update = timestamp
        self.frame_count += 1
        self.bytes_count += len(frame_data)
    
    def get_latest_frame(self) -> Optional[bytes]:
        """获取最新帧"""
        if self.frames:
            return self.frames[-1]
        return None
    
    def get_frames_since(self, timestamp: float) -> List[bytes]:
        """获取指定时间戳之后的帧"""
        result = []
        for i, ts in enumerate(self.frame_times):
            if ts >= timestamp:
                if i < len(self.frames):
                    result.append(self.frames[i])
        return result
    
    def clear(self):
        """清空缓冲区"""
        self.frames.clear()
        self.frame_times.clear()
        self.frame_count = 0
        self.bytes_count = 0


@dataclass
class StreamConfig:
    """流配置"""
    stream_id: str
    rtsp_url: str
    fps: int = 30
    resolution: str = ""
    buffer_seconds: int = 5
    output_dir: str = ""
    enabled: bool = True
    codec_name: str = ""  # 编码类型：h264, h265, mjpeg, hevc 等
    codec_info: Dict = field(default_factory=dict)  # 完整编码信息

    def __post_init__(self):
        if not self.output_dir:
            self.output_dir = os.path.join(HLS_DIR, self.stream_id)

    def set_codec_info(self, info: Dict):
        """设置编码信息"""
        self.codec_info = info
        self.codec_name = info.get('codec_name', '')

    def is_raw_stream_supported(self) -> bool:
        """是否支持直接复制流（不转码）"""
        return is_raw_stream_supported(self.codec_name)


class RTSPProxyService:
    """
    RTSP 代理服务
    
    支持多种视频流输入和输出方式。
    """
    
    def __init__(self):
        self.buffers: Dict[str, StreamBuffer] = {}
        self.stream_configs: Dict[str, StreamConfig] = {}
        self.rtsp_processes: Dict[str, subprocess.Popen] = {}
        self.hls_output_dirs: Dict[str, str] = {}
        # 跟踪 FFmpeg 进程的文件句柄，用于停止时正确关闭
        self._hls_process_files: Dict[str, Any] = {}
        
        # WebSocket 客户端
        self.ws_clients: Dict[str, set] = {}  # stream_id -> set of websocket connections
        
        # HTTP 客户端 (JPEG推流)
        self.jpeg_push_clients: Dict[str, Any] = {}  # camera_id -> socket
        
        # 回调函数
        self.on_frame_callbacks: Dict[str, Callable] = {}
        self.on_status_change_callbacks: Dict[str, Callable] = {}
        
        # 统计
        self.stats = {
            "total_frames_received": 0,
            "total_bytes_received": 0,
            "active_streams": 0,
            "ws_client_count": 0
        }
        
        # 确保 HLS 目录存在
        os.makedirs(HLS_DIR, exist_ok=True)
        
        # 分布式锁（支持多容器部署）— REDIS_URL 完整 URL 走环境变量
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
        self._lock = DistributedLock(redis_url=redis_url, lock_prefix="rtsp_proxy:lock:")
        
        # 本地事件锁（用于线程间通知，不需要分布式）
        self._local_event_lock = threading.Lock()
        
        # 测试视频流进程
        self.test_stream_processes: Dict[str, subprocess.Popen] = {}
        
        # HLS 访问时间跟踪
        self.hls_last_access: Dict[str, float] = {}

        # 空闲超时配置（秒），默认 5 分钟 - 2026-07-20 从 os.getenv 迁移
        self.idle_timeout = settings.HLS_IDLE_TIMEOUT

        # 检测 HLS 存储类型并发出警告
        self._check_storage_type()

        # 启动空闲清理线程
        self._cleanup_thread = threading.Thread(target=self._idle_cleanup_loop, daemon=True)
        self._cleanup_thread.start()

        logger.info(f"RTSP Proxy 服务初始化完成")
        logger.info(f"  HTTP 推流端口: {HTTP_PORT}")
        logger.info(f"  WebSocket 端口: {WS_PORT}")
        logger.info(f"  HLS 端口: {HLS_PORT}")
        logger.info(f"  HLS 目录: {HLS_DIR}")
        logger.info(f"  缓冲帧数: {BUFFER_FRAMES}")
    
    def _check_storage_type(self):
        """检测 HLS 存储类型，对 tmpfs 发出警告"""
        try:
            with open('/proc/mounts', 'r') as f:
                for line in f:
                    if '/tmp/hls_streams' in line:
                        if 'tmpfs' in line or 'overlay' in line:
                            logger.warning(
                                "⚠️  检测到 /tmp/hls_streams 使用非持久化存储 (tmpfs/overlay)！"
                                " 容器重启后 HLS 文件会丢失。"
                                " 建议使用 docker-compose.yml 中的 named volume 'hls_data'"
                            )
                        else:
                            logger.info(f"HLS 存储使用持久化挂载: {line.strip()}")
                        break
        except Exception as e:
            logger.debug(f"无法检测存储类型: {e}")
    
    # ==================== 流管理 ====================
    
    def register_stream(self, config: StreamConfig, auto_probe: bool = True) -> bool:
        """
        注册流配置

        Args:
            config: 流配置
            auto_probe: 是否自动探测编码类型
        """
        with self._lock:
            if config.stream_id in self.stream_configs:
                logger.warning(f"流 {config.stream_id} 已存在，将更新配置")

            # 自动探测编码类型（跳过 lavfi 测试源）
            is_lavfi = config.rtsp_url and config.rtsp_url.startswith('testsrc')
            if auto_probe and not config.codec_name and config.rtsp_url and not is_lavfi:
                logger.info(f"正在探测流 {config.stream_id} 的编码类型...")
                codec_info = probe_rtsp_codec(config.rtsp_url)
                if codec_info:
                    config.set_codec_info(codec_info)
                    logger.info(f"流 {config.stream_id} 编码类型: {config.codec_name}, "
                                f"分辨率: {codec_info.get('width')}x{codec_info.get('height')}, "
                                f"帧率: {codec_info.get('fps')}")
                else:
                    logger.warning(f"无法探测流 {config.stream_id} 的编码类型，���用默认设置")

            self.stream_configs[config.stream_id] = config

            # 确保输出目录存在
            os.makedirs(config.output_dir, exist_ok=True)

            # 创建缓冲区
            if config.stream_id not in self.buffers:
                self.buffers[config.stream_id] = StreamBuffer(
                    stream_id=config.stream_id,
                    rtsp_url=config.rtsp_url,
                    fps=config.fps
                )

            logger.info(f"流配置已注册: {config.stream_id} -> {config.rtsp_url}"
                        f"{' (编码: ' + config.codec_name + ')' if config.codec_name else ''}")
            return True
    
    def unregister_stream(self, stream_id: str) -> bool:
        """注销流"""
        with self._lock:
            if stream_id in self.stream_configs:
                del self.stream_configs[stream_id]
            
            if stream_id in self.buffers:
                self.buffers[stream_id].clear()
            
            # 停止 RTSP 进程
            if stream_id in self.rtsp_processes:
                try:
                    self.rtsp_processes[stream_id].terminate()
                    del self.rtsp_processes[stream_id]
                except:
                    pass
            
            logger.info(f"流已注销: {stream_id}")
            return True
    
    def get_buffer(self, stream_id: str) -> Optional[StreamBuffer]:
        """获取流缓冲区"""
        return self.buffers.get(stream_id)
    
    def get_all_stream_ids(self) -> List[str]:
        """获取所有流ID"""
        return list(self.stream_configs.keys())
    
    def get_stream_status(self, stream_id: str) -> Dict:
        """获取流状态"""
        buffer = self.buffers.get(stream_id)
        config = self.stream_configs.get(stream_id)

        if not buffer:
            return {"stream_id": stream_id, "status": "not_found"}

        return {
            "stream_id": stream_id,
            "status": buffer.status,
            "error_message": buffer.error_message,
            "frame_count": buffer.frame_count,
            "bytes_count": buffer.bytes_count,
            "fps": buffer.fps,
            "last_update": datetime.fromtimestamp(buffer.last_update).isoformat() if buffer.last_update else None,
            "rtsp_url": config.rtsp_url if config else "",
            "ws_client_count": len(self.ws_clients.get(stream_id, set())),
            "buffer_frames": len(buffer.frames),
            "codec_name": config.codec_name if config else "",
            "codec_info": config.codec_info if config else {},
            "use_copy_mode": config.is_raw_stream_supported() if config else False,
        }
    
    # ==================== JPEG 推流处理 ====================
    
    def handle_jpeg_push(self, camera_id: str, frame_data: bytes) -> bool:
        """处理 JPEG 推流"""
        if camera_id not in self.buffers:
            self.buffers[camera_id] = StreamBuffer(
                stream_id=camera_id,
                fps=25,
                status="active"
            )
        
        buffer = self.buffers[camera_id]
        buffer.add_frame(frame_data)
        buffer.status = "active"
        buffer.last_update = time.time()
        
        self.stats["total_frames_received"] += 1
        self.stats["total_bytes_received"] += len(frame_data)
        
        # 广播给 WebSocket 客户端
        self._broadcast_to_ws(camera_id, frame_data)
        
        return True
    
    # ==================== RTSP 流拉取 ====================
    
    def start_rtsp_pull(self, stream_id: str) -> bool:
        """启动 RTSP 流拉取"""
        config = self.stream_configs.get(stream_id)
        if not config:
            logger.error(f"流配置不存在: {stream_id}")
            return False
        
        if stream_id in self.rtsp_processes:
            logger.warning(f"RTSP 进程已存在: {stream_id}")
            return True
        
        try:
            # 使用 ffmpeg 拉取 RTSP 并输出 JPEG
            cmd = [
                'ffmpeg',
                '-rtsp_transport', 'tcp',
                '-i', config.rtsp_url,
                '-f', 'mjpeg',
                '-q:v', '5',  # 质量 2-31，越小越好
                '-r', str(config.fps),
                '-frames:v', '1',
                '-y',
                'pipe:1'
            ]
            
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True
            )
            
            self.rtsp_processes[stream_id] = process
            
            # 更新状态
            if stream_id in self.buffers:
                self.buffers[stream_id].status = "connecting"
            
            logger.info(f"RTSP 流拉取已启动: {stream_id}")
            return True
            
        except Exception as e:
            logger.error(f"启动 RTSP 流失败: {stream_id}, error: {e}")
            if stream_id in self.buffers:
                self.buffers[stream_id].status = "error"
                self.buffers[stream_id].error_message = str(e)
            return False
    
    def stop_rtsp_pull(self, stream_id: str) -> bool:
        """停止 RTSP 流拉取"""
        if stream_id in self.rtsp_processes:
            try:
                self.rtsp_processes[stream_id].terminate()
                self.rtsp_processes[stream_id].wait(timeout=5)
                del self.rtsp_processes[stream_id]
                
                if stream_id in self.buffers:
                    self.buffers[stream_id].status = "inactive"
                
                logger.info(f"RTSP 流已停止: {stream_id}")
                return True
            except Exception as e:
                logger.error(f"停止 RTSP 流失败: {stream_id}, error: {e}")
                return False
        return False
    
    # ==================== HLS 输出 ====================
    
    def start_hls_output(self, stream_id: str, force_transcode: bool = False) -> Optional[str]:
        """
        启动 HLS 输出，返回播放URL

        Args:
            stream_id: 流ID
            force_transcode: 是否强制转码（即使支持直接复制）

        Returns:
            HLS 播放URL
        """
        config = self.stream_configs.get(stream_id)
        if not config:
            logger.error(f"流配置不存在: {stream_id}")
            return None

        # 检查是否已有 HLS 进程在运行
        hls_process_key = f"hls_{stream_id}"
        if hls_process_key in self.rtsp_processes:
            existing_process = self.rtsp_processes[hls_process_key]
            if existing_process.poll() is None:
                # 进程还在运行，返回已有的 URL
                logger.info(f"HLS 输出已存在: {stream_id}")
                self.touch_hls_access(stream_id)
                return f"/hls/{stream_id}/index.m3u8"
            else:
                # 进程已退出，清理
                del self.rtsp_processes[hls_process_key]

        output_dir = os.path.join(HLS_DIR, stream_id)
        os.makedirs(output_dir, exist_ok=True)
        self.hls_output_dirs[stream_id] = output_dir

        playlist_file = os.path.join(output_dir, "index.m3u8")

        # 构建 ffmpeg 命令 - 鲁棒性设计
        # 检测输入类型
        rtsp_url = config.rtsp_url or ""
        is_lavfi = rtsp_url in ('testsrc', 'testsrc2') or 'testsrc' in rtsp_url
        
        if is_lavfi:
            # 使用 testsrc 测试信号源
            cmd = [
                'ffmpeg',
                '-re',
                '-f', 'lavfi',
                '-i', 'testsrc=duration=3600:size=1280x720:rate=25',
                '-c:v', 'libx264',
                '-pix_fmt', 'yuv420p',
                '-vf', 'scale=-2:720',
                '-preset', 'ultrafast',
                '-tune', 'zerolatency',
                '-b:v', '1500k',
                '-maxrate', '1800k',
                '-bufsize', '2400k',
                '-r', '25',
                '-g', '50',
                '-keyint_min', '25',
                '-sc_threshold', '0',
                '-f', 'hls',
                '-hls_time', '2',
                '-hls_list_size', '5',
                '-hls_flags', 'delete_segments',
                '-hls_segment_type', 'mpegts',
                '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
                playlist_file
            ]
            logger.info(f"流 {stream_id} 使用 testsrc 测试信号源")
        elif rtsp_url.startswith('rtsp'):
            # 使用 RTSP 流作为输入
            cmd = [
                'ffmpeg',
                '-rtsp_transport', 'tcp',
                '-fflags', '+genpts+discardcorrupt+nobuffer',
                '-flags', '+low_delay',
                '-max_delay', '5000000',
                '-reorder_queue_size', '0',
                '-i', rtsp_url,
                '-c:v', 'libx264',
                '-pix_fmt', 'yuv420p',
                '-vf', 'scale=-2:720',
                '-preset', 'ultrafast',
                '-tune', 'zerolatency',
                '-b:v', '1500k',
                '-maxrate', '1800k',
                '-bufsize', '2400k',
                '-r', '25',
                '-g', '50',
                '-keyint_min', '25',
                '-sc_threshold', '0',
                '-f', 'hls',
                '-hls_time', '2',
                '-hls_list_size', '5',
                '-hls_flags', 'delete_segments',
                '-hls_segment_type', 'mpegts',
                '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
                playlist_file
            ]
            logger.info(f"流 {stream_id} 使用 RTSP 源: {rtsp_url}")
        elif os.path.exists(rtsp_url):
            # 使用视频文件作为输入
            cmd = [
                'ffmpeg',
                '-re',
                '-stream_loop', '-1',
                '-i', rtsp_url,
                '-c:v', 'libx264',
                '-pix_fmt', 'yuv420p',
                '-vf', 'scale=-2:720',
                '-preset', 'ultrafast',
                '-tune', 'zerolatency',
                '-b:v', '1500k',
                '-maxrate', '1800k',
                '-bufsize', '2400k',
                '-r', '25',
                '-g', '50',
                '-keyint_min', '25',
                '-sc_threshold', '0',
                '-f', 'hls',
                '-hls_time', '2',
                '-hls_list_size', '5',
                '-hls_flags', 'delete_segments',
                '-hls_segment_type', 'mpegts',
                '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
                playlist_file
            ]
            logger.info(f"流 {stream_id} 使用视频文件: {rtsp_url}")
        else:
            # 使用 testsrc 作为默认
            cmd = [
                'ffmpeg',
                '-re',
                '-f', 'lavfi',
                '-i', 'testsrc=duration=3600:size=1280x720:rate=25',
                '-c:v', 'libx264',
                '-pix_fmt', 'yuv420p',
                '-vf', 'scale=-2:720',
                '-preset', 'ultrafast',
                '-tune', 'zerolatency',
                '-b:v', '1500k',
                '-maxrate', '1800k',
                '-bufsize', '2400k',
                '-r', '25',
                '-g', '50',
                '-keyint_min', '25',
                '-sc_threshold', '0',
                '-f', 'hls',
                '-hls_time', '2',
                '-hls_list_size', '5',
                '-hls_flags', 'delete_segments',
                '-hls_segment_type', 'mpegts',
                '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
                playlist_file
            ]
            logger.warning(f"流 {stream_id} 未知输入类型 '{rtsp_url}'，使用 testsrc 默认")
        
        logger.info(f"流 {stream_id} 使用转码模式（鲁棒性最强）")

        try:
            log_file = os.path.join(output_dir, 'ffmpeg.log')
            # 使用 start_new_session=True 让 FFmpeg 独立运行，不受主进程影响
            # 不使用 with 语句，避免文件过早关闭
            stdout_file = open(log_file, 'w')
            process = subprocess.Popen(
                cmd,
                stdout=stdout_file,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

            self.rtsp_processes[f"hls_{stream_id}"] = process
            self._hls_process_files[f"hls_{stream_id}"] = stdout_file
            self.touch_hls_access(stream_id)

            logger.info(f"HLS 输出已启动: {stream_id}, 模式: 转码, URL: /hls/{stream_id}/index.m3u8")
            return f"/hls/{stream_id}/index.m3u8"

        except Exception as e:
            logger.error(f"启动 HLS 输出失败: {stream_id}, error: {e}")
            return None

    def stop_hls_output(self, stream_id: str) -> bool:
        """
        停止 HLS 输出

        Args:
            stream_id: 流ID

        Returns:
            是否成功停止
        """
        with self._lock:
            process_key = f"hls_{stream_id}"
            if process_key in self.rtsp_processes:
                process = self.rtsp_processes[process_key]
                try:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)
                    logger.info(f"已停止 HLS 输出: {stream_id}")
                except Exception as e:
                    logger.error(f"停止 HLS 输出失败: {stream_id}, error: {e}")
                    return False
                finally:
                    # 关闭日志文件句柄
                    if process_key in self._hls_process_files:
                        try:
                            self._hls_process_files[process_key].close()
                        except:
                            pass
                        del self._hls_process_files[process_key]
                    del self.rtsp_processes[process_key]

            # 清理目录和状态
            self._cleanup_hls_stream_dir(stream_id)
            self.hls_last_access.pop(stream_id, None)
            self.hls_output_dirs.pop(stream_id, None)
            return True

    def _cleanup_hls_stream_dir(self, stream_id: str):
        """清理 HLS 流目录下的文件"""
        output_dir = os.path.join(HLS_DIR, stream_id)
        if os.path.exists(output_dir):
            try:
                for filename in os.listdir(output_dir):
                    filepath = os.path.join(output_dir, filename)
                    if os.path.isfile(filepath):
                        os.remove(filepath)
                # 尝试删除空目录
                try:
                    os.rmdir(output_dir)
                except OSError:
                    pass  # 目录非空或已不存在
            except Exception as e:
                logger.warning(f"清理 HLS 目录失败 {output_dir}: {e}")

    def _cleanup_all_hls_streams_for_id(self, stream_id: str):
        """清理与流ID相关的所有 HLS 进程和资源"""
        # 清理普通 HLS 进程
        process_key = f"hls_{stream_id}"
        if process_key in self.rtsp_processes:
            process = self.rtsp_processes[process_key]
            try:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
            except Exception:
                pass
            del self.rtsp_processes[process_key]
            logger.info(f"已停止 HLS 进程: {process_key}")

        # 清理静态视频 HLS 进程
        for quality in ["720p", "480p"]:
            process_key = f"static_hls_{stream_id}_{quality}"
            if process_key in self.rtsp_processes:
                process = self.rtsp_processes[process_key]
                try:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)
                except Exception:
                    pass
                del self.rtsp_processes[process_key]
                logger.info(f"已停止 HLS 进程: {process_key}")

        # 清理目录
        self._cleanup_hls_stream_dir(stream_id)

        # 清理相关质量目录
        for quality in ["720p", "480p"]:
            self._cleanup_hls_stream_dir(f"{stream_id}_{quality}")

        # 清理状态
        self.hls_last_access.pop(stream_id, None)
        self.hls_output_dirs.pop(stream_id, None)

    # ==================== WebSocket 广播 ====================
    
    def _broadcast_to_ws(self, stream_id: str, frame_data: bytes):
        """广播帧到 WebSocket 客户端"""
        if stream_id not in self.ws_clients or not self.ws_clients[stream_id]:
            return
        
        dead_clients = set()
        
        for client in self.ws_clients[stream_id]:
            try:
                self._send_ws_frame(client, frame_data)
            except:
                dead_clients.add(client)
        
        # 移除断开的客户端
        for client in dead_clients:
            self.ws_clients[stream_id].discard(client)
    
    def add_ws_client(self, stream_id: str, client) -> bool:
        """添加 WebSocket 客户端"""
        if stream_id not in self.ws_clients:
            self.ws_clients[stream_id] = set()
        
        self.ws_clients[stream_id].add(client)
        self.stats["ws_client_count"] = sum(len(clients) for clients in self.ws_clients.values())
        
        logger.info(f"WebSocket 客户端已添加: {stream_id}, 当前连接数: {len(self.ws_clients[stream_id])}")
        return True
    
    def remove_ws_client(self, stream_id: str, client) -> bool:
        """移除 WebSocket 客户端"""
        if stream_id in self.ws_clients:
            self.ws_clients[stream_id].discard(client)
            self.stats["ws_client_count"] = sum(len(clients) for clients in self.ws_clients.values())
            logger.info(f"WebSocket 客户端已移除: {stream_id}, 剩余连接数: {len(self.ws_clients[stream_id])}")
        return True
    
    def _send_ws_frame(self, client, frame_data: bytes):
        """发送 WebSocket 二进制帧"""
        # 简化实现，实际应该使用完整的 WebSocket 协议
        if hasattr(client, 'send') and callable(client.send):
            length = len(frame_data)
            if length < 126:
                frame = bytes([0x82, length]) + frame_data
            elif length < 65536:
                frame = bytes([0x82, 126]) + struct.pack('!H', length) + frame_data
            else:
                frame = bytes([0x82, 127]) + struct.pack('!Q', length) + frame_data
            client.send(frame)
    
    # ==================== 帧处理循环 ====================
    
    async def rtsp_frame_reader(self, stream_id: str):
        """RTSP 帧读取协程"""
        buffer = self.buffers.get(stream_id)
        if not buffer:
            return
        
        process = self.rtsp_processes.get(stream_id)
        if not process:
            return
        
        buffer.status = "active"
        
        try:
            while True:
                if process.poll() is not None:
                    # 进程已结束
                    stderr = process.stderr.read().decode() if process.stderr else ""
                    buffer.status = "error"
                    buffer.error_message = f"进程退出: {stderr[:200]}"
                    logger.error(f"RTSP 进程退出: {stream_id}, error: {stderr[:200]}")
                    break
                
                # 读取帧
                # JPEG 以 FFD8 开头，FF D9 结尾
                header = process.stdout.read(2)
                if not header or len(header) < 2:
                    await asyncio.sleep(0.01)
                    continue
                
                # 简单检查是否是 JPEG
                if header[0] == 0xFF and header[1] == 0xD8:
                    # 这是 JPEG 开头，读取到 FFD9
                    frame_data = bytearray(header)
                    while True:
                        byte = process.stdout.read(1)
                        if not byte:
                            break
                        frame_data.append(byte[0])
                        if len(frame_data) >= 2 and frame_data[-2] == 0xFF and frame_data[-1] == 0xD9:
                            break
                        
                        # 防止无限循环
                        if len(frame_data) > 500000:  # 500KB 限制
                            break
                    
                    if len(frame_data) > 1000:  # 有效帧
                        self.handle_jpeg_push(stream_id, bytes(frame_data))
                
        except Exception as e:
            buffer.status = "error"
            buffer.error_message = str(e)
            logger.error(f"RTSP 帧读取异常: {stream_id}, error: {e}")
    
    # ==================== 回调 ====================
    
    def set_frame_callback(self, stream_id: str, callback: Callable[[str, bytes], None]):
        """设置帧回调"""
        self.on_frame_callbacks[stream_id] = callback
    
    def set_status_callback(self, stream_id: str, callback: Callable[[str, str], None]):
        """设置状态变化回调"""
        self.on_status_change_callbacks[stream_id] = callback
    
    # ==================== 统计 ====================
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            **self.stats,
            "active_streams": sum(1 for b in self.buffers.values() if b.status == "active"),
            "streams": [
                self.get_stream_status(stream_id)
                for stream_id in self.stream_configs.keys()
            ]
        }
    
    def cleanup(self):
        """清理资源"""
        # 停止所有 RTSP 进程
        for process_key, process in list(self.rtsp_processes.items()):
            try:
                process.terminate()
                process.wait(timeout=5)
            except:
                pass

        # 停止所有测试流进程
        for stream_id, process in list(self.test_stream_processes.items()):
            try:
                process.terminate()
                process.wait(timeout=5)
            except:
                pass

        # 清理所有 HLS 目录
        for stream_id in list(self.hls_output_dirs.keys()):
            self._cleanup_hls_stream_dir(stream_id)
        for quality in ["720p", "480p"]:
            for stream_id in list(self.stream_configs.keys()):
                self._cleanup_hls_stream_dir(f"{stream_id}_{quality}")

        # 清理 HLS 目录下的所有残留文件
        if os.path.exists(HLS_DIR):
            for item in os.listdir(HLS_DIR):
                item_path = os.path.join(HLS_DIR, item)
                if os.path.isdir(item_path):
                    try:
                        for f in os.listdir(item_path):
                            os.remove(os.path.join(item_path, f))
                        os.rmdir(item_path)
                    except:
                        pass
                elif os.path.isfile(item_path):
                    try:
                        os.remove(item_path)
                    except:
                        pass

        self.rtsp_processes.clear()
        self.test_stream_processes.clear()
        self.buffers.clear()
        self.ws_clients.clear()
        self.hls_output_dirs.clear()
        self.hls_last_access.clear()

        # 关闭所有 HLS 进程的文件句柄
        for f in self._hls_process_files.values():
            try:
                f.close()
            except:
                pass
        self._hls_process_files.clear()

        logger.info("RTSP Proxy 服务已清理")
    
    def touch_hls_access(self, stream_id: str):
        """更新 HLS 流的访问时间"""
        with self._lock:
            self.hls_last_access[stream_id] = time.time()

    def _idle_cleanup_loop(self):
        """定期清理空闲的 HLS 进程"""
        while True:
            time.sleep(60)  # 每分钟检查一次
            self._cleanup_idle_hls()

    def _cleanup_idle_hls(self):
        """清理空闲的 HLS 进程"""
        current_time = time.time()
        streams_to_remove = []

        with self._lock:
            for stream_id in list(self.hls_last_access.keys()):
                last_access = self.hls_last_access.get(stream_id, 0)
                if current_time - last_access > self.idle_timeout:
                    # 清理普通 HLS 进程
                    process_key = f"hls_{stream_id}"
                    if process_key in self.rtsp_processes:
                        process = self.rtsp_processes[process_key]
                        if process.poll() is None:
                            logger.info(f"清理空闲的 HLS 进程: {stream_id} (空闲 {int(current_time - last_access)} 秒)")
                            try:
                                process.terminate()
                                process.wait(timeout=5)
                            except:
                                pass
                        # 关闭日志文件句柄
                        if process_key in self._hls_process_files:
                            try:
                                self._hls_process_files[process_key].close()
                            except:
                                pass
                            del self._hls_process_files[process_key]
                        del self.rtsp_processes[process_key]

                    # 清理静态视频 HLS 进程
                    for quality in ["720p", "480p"]:
                        process_key = f"static_hls_{stream_id}_{quality}"
                        if process_key in self.rtsp_processes:
                            process = self.rtsp_processes[process_key]
                            if process.poll() is None:
                                logger.info(f"清理空闲的 HLS 进程: {stream_id}_{quality} (空闲 {int(current_time - last_access)} 秒)")
                                try:
                                    process.terminate()
                                    process.wait(timeout=5)
                                except:
                                    pass
                            # 关闭日志文件句柄
                            if process_key in self._hls_process_files:
                                try:
                                    self._hls_process_files[process_key].close()
                                except:
                                    pass
                                del self._hls_process_files[process_key]
                            del self.rtsp_processes[process_key]

                    # 清理目录和状态
                    self._cleanup_hls_stream_dir(stream_id)
                    for quality in ["720p", "480p"]:
                        self._cleanup_hls_stream_dir(f"{stream_id}_{quality}")
                    self.hls_output_dirs.pop(stream_id, None)
                    streams_to_remove.append(stream_id)

            # 清理访问时间记录
            for stream_id in streams_to_remove:
                self.hls_last_access.pop(stream_id, None)

    # ==================== 测试视频流 ====================
    
    def start_test_stream(self, stream_id: str) -> bool:
        """
        启动测试视频流（生成动态彩色条纹画面）
        
        Args:
            stream_id: 流ID
            
        Returns:
            是否成功启动
        """
        with self._lock:
            # 检查是否已经在运行
            if stream_id in self.test_stream_processes:
                existing = self.test_stream_processes[stream_id]
                if existing.poll() is None:
                    logger.info(f"测试流已在运行: {stream_id}")
                    return True
                else:
                    # 进程已退出，清理
                    del self.test_stream_processes[stream_id]
            
            output_dir = os.path.join(HLS_DIR, stream_id)
            os.makedirs(output_dir, exist_ok=True)
            self.hls_output_dirs[stream_id] = output_dir
            playlist_file = os.path.join(output_dir, "index.m3u8")
            
            # 生成彩色条纹测试画面
            cmd = [
                'ffmpeg',
                '-re',  # 实时帧率
                '-f', 'lavfi',
                '-i', 'testsrc=duration=1000:size=1280x720:rate=25',  # 测试信号源
                '-f', 'lavfi',
                '-i', 'sine=frequency=1000:duration=1000',  # 测试音频
                '-c:v', 'libx264',
                '-preset', 'ultrafast',
                '-tune', 'zerolatency',
                '-c:a', 'aac',
                '-b:a', '64k',
                '-f', 'hls',
                '-hls_time', '2',
                '-hls_list_size', '10',
                '-hls_flags', 'delete_segments+omit_endlist',
                '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
                playlist_file
            ]
            
            try:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True
                )
                
                self.test_stream_processes[stream_id] = process
                
                # 更新缓冲区状态
                if stream_id not in self.buffers:
                    self.buffers[stream_id] = StreamBuffer(
                        stream_id=stream_id,
                        fps=25,
                        status="active"
                    )
                else:
                    self.buffers[stream_id].status = "active"
                
                logger.info(f"测试视频流已启动: {stream_id}")
                return True
                
            except Exception as e:
                logger.error(f"启动测试视频流失败: {stream_id}, error: {e}")
                return False
    
    def stop_test_stream(self, stream_id: str) -> bool:
        """停止测试视频流"""
        with self._lock:
            if stream_id in self.test_stream_processes:
                try:
                    self.test_stream_processes[stream_id].terminate()
                    self.test_stream_processes[stream_id].wait(timeout=5)
                    del self.test_stream_processes[stream_id]
                    
                    if stream_id in self.buffers:
                        self.buffers[stream_id].status = "inactive"
                    
                    logger.info(f"测试视频流已停止: {stream_id}")
                    return True
                except Exception as e:
                    logger.error(f"停止测试视频流失败: {stream_id}, error: {e}")
                    return False
            return False
    
    def get_or_create_test_stream(self, stream_id: str) -> str:
        """
        获取或创建测试视频流

        Args:
            stream_id: 流ID

        Returns:
            HLS 流URL
        """
        # 检查是否已经有可用的流
        if stream_id in self.test_stream_processes:
            existing = self.test_stream_processes[stream_id]
            if existing.poll() is None:
                return f"/hls/{stream_id}/index.m3u8"

        # 启动测试流
        if self.start_test_stream(stream_id):
            return f"/hls/{stream_id}/index.m3u8"

        return ""

    # ==================== 静态视频 HLS 输出 ====================

    def start_static_video_hls(
        self,
        stream_id: str,
        video_path: str,
        quality: str = "720p",
        loop: bool = True,
        encoder: str = "openh264"
    ) -> Optional[str]:
        """
        启动静态视频的 HLS 输出

        Args:
            stream_id: 流ID
            video_path: 视频文件路径
            quality: 质量模式 ("720p" | "480p")
            loop: 是否循环播放
            encoder: 编码器 ("openh264" | "libx264" | "copy")

        Returns:
            HLS 播放 URL
        """
        # 质量配置
        quality_configs = {
            "720p": {
                "resolution": "scale=-2:720",
                "bitrate": "1.5M",
                "maxrate": "2M",
                "bufsize": "3M",
                "fps": "15",
                "keyint": "30"
            },
            "480p": {
                "resolution": "scale=-2:480",
                "bitrate": "500k",
                "maxrate": "700k",
                "bufsize": "1M",
                "fps": "10",
                "keyint": "20"
            }
        }

        config = quality_configs.get(quality, quality_configs["720p"])
        # stream_id 已经是完整的，如 "static_sv_xxx"
        output_dir = os.path.join(HLS_DIR, f"{stream_id}_{quality}")
        os.makedirs(output_dir, exist_ok=True)

        playlist_file = os.path.join(output_dir, "index.m3u8")

        # 检查是否已有进程在运行
        process_key = f"static_hls_{stream_id}_{quality}"
        if process_key in self.rtsp_processes:
            existing = self.rtsp_processes[process_key]
            if existing.poll() is None:
                logger.info(f"静态视频 HLS 已存在: {stream_id}_{quality}")
                self.touch_hls_access(stream_id)
                return f"/hls/{stream_id}_{quality}/index.m3u8"
            else:
                del self.rtsp_processes[process_key]

        # 根据编码器选择命令
        # 使用 libx264 代替 libopenh264（更稳定）
        if encoder == "vp9":
            codec_cmd = ['-c:v', 'libvpx-vp9', '-crf', '30', '-b:v', config['bitrate']]
        elif encoder == "copy":
            # 直接复制（仅适用于 H.264 源视频）
            codec_cmd = ['-c:v', 'copy']
        else:
            # 使用 libx264（最稳定的 H.264 编码器）
            codec_cmd = ['-c:v', 'libx264', '-preset', 'ultrafast', '-tune', 'film',
                        '-b:v', config['bitrate'], '-maxrate', config['maxrate'], '-bufsize', config['bufsize']]

        # 构建 ffmpeg 命令
        # 使用 -re 参数让它按实时速率转码，避免 CPU 占用过高
        cmd = [
            'ffmpeg',
            '-re',                         # 实时模式，按视频原始速率转码
            '-y',                          # 覆盖输出文件
            '-stream_loop', '-1' if loop else '0',
            '-i', video_path,
        ]

        if encoder != "copy":
            cmd.extend([
                '-vf', config['resolution'],
                '-r', config['fps'],
                '-keyint_min', config['keyint'],
                '-g', config['keyint'],
                '-pix_fmt', 'yuv420p',
            ])

        cmd.extend(codec_cmd)
        cmd.extend([
            '-f', 'hls',
            '-hls_time', '4',
            '-hls_list_size', '6',
            '-hls_flags', 'delete_segments+omit_endlist',
            '-hls_segment_filename', os.path.join(output_dir, 'segment_%03d.ts'),
            playlist_file
        ])

        try:
            log_file = os.path.join(output_dir, 'ffmpeg.log')
            # 使用 start_new_session=True 让 FFmpeg 独立运行，不受主进程影响
            # 不使用 with 语句，避免文件过早关闭
            stdout_file = open(log_file, 'w')
            process = subprocess.Popen(
                cmd,
                stdout=stdout_file,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

            self.rtsp_processes[process_key] = process
            self._hls_process_files[process_key] = stdout_file
            self.touch_hls_access(stream_id)

            logger.info(f"静态视频 HLS 已启动: {stream_id}, 质量: {quality}, 编码: {encoder}")
            return f"/hls/{stream_id}_{quality}/index.m3u8"

        except Exception as e:
            logger.error(f"启动静态视频 HLS 失败: {stream_id}, error: {e}")
            return None

    def stop_static_video_hls(self, stream_id: str) -> bool:
        """
        停止静态视频的 HLS 输出

        Args:
            stream_id: 流ID（不包括质量后缀）

        Returns:
            是否成功停止
        """
        stopped = False

        # 停止所有质量的进程
        for quality in ["720p", "480p"]:
            process_key = f"static_hls_{stream_id}_{quality}"
            if process_key in self.rtsp_processes:
                try:
                    self.rtsp_processes[process_key].terminate()
                    self.rtsp_processes[process_key].wait(timeout=5)
                    del self.rtsp_processes[process_key]
                    stopped = True
                    logger.info(f"已停止静态视频 HLS: {stream_id}_{quality}")
                except Exception as e:
                    logger.error(f"停止静态视频 HLS 失败: {stream_id}_{quality}, error: {e}")

        return stopped

    def get_static_video_status(self, stream_id: str) -> dict:
        """获取静态视频 HLS 状态"""
        result = {"stream_id": stream_id, "qualities": {}}

        for quality in ["720p", "480p"]:
            process_key = f"static_hls_{stream_id}_{quality}"
            if process_key in self.rtsp_processes:
                process = self.rtsp_processes[process_key]
                result["qualities"][quality] = {
                    "running": process.poll() is None,
                    "pid": process.pid if process.poll() is None else None
                }

        return result


# ==================== 独立 HTTP 服务器 ====================

class SimpleHTTPServer:
    """简单的 HTTP 服务器，用于接收 JPEG 推流"""
    
    def __init__(self, port: int, rtsp_proxy: RTSPProxyService):
        self.port = port
        self.rtsp_proxy = rtsp_proxy
        self.running = False
        self.server_socket = None
        self.thread = None
    
    def start(self):
        """启动服务器"""
        if self.running:
            return
        
        import socket
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind(('0.0.0.0', self.port))
        self.server_socket.listen(50)
        self.server_socket.settimeout(1)
        
        self.running = True
        self.thread = threading.Thread(target=self._server_loop, daemon=True)
        self.thread.start()
        
        logger.info(f"HTTP 推流服务器已启动: 端口 {self.port}")
    
    def stop(self):
        """停止服务器"""
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
    
    def _server_loop(self):
        """服务器循环"""
        while self.running:
            try:
                client, addr = self.server_socket.accept()
                threading.Thread(target=self._handle_client, args=(client, addr), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"HTTP 服务器异常: {e}")
    
    def _handle_client(self, client, addr):
        """处理客户端连接"""
        try:
            client.settimeout(10)
            
            # 读取请求头
            data = b''
            while b'\r\n\r\n' not in data:
                d = client.recv(4096)
                if not d:
                    client.close()
                    return
                data += d
            
            # 解析请求
            lines = data.decode('utf-8', errors='ignore').split('\r\n')
            request_line = lines[0].split(' ')
            
            if len(request_line) < 2:
                client.close()
                return
            
            method, path = request_line[0], request_line[1]
            
            if method != 'POST' or path != '/stream':
                client.sendall(b'HTTP/1.1 404 Not Found\r\n\r\n')
                client.close()
                return
            
            # 解析 Headers
            headers = {}
            for line in lines[1:]:
                if ':' in line:
                    k, v = line.split(':', 1)
                    headers[k.strip()] = v.strip()
            
            # 获取 Content-Length
            content_length = int(headers.get('Content-Length', 0))
            camera_id = headers.get('X-Camera-ID', 'default')
            
            # 读取 body
            body = data[data.find(b'\r\n\r\n') + 4:]
            while len(body) < content_length:
                d = client.recv(min(8192, content_length - len(body)))
                if not d:
                    break
                body += d
            
            if len(body) > 1000:
                self.rtsp_proxy.handle_jpeg_push(camera_id, body)
                client.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            else:
                client.sendall(b'HTTP/1.1 400 Bad Request\r\n\r\n')
            
            client.close()
            
        except Exception as e:
            logger.error(f"处理 HTTP 客户端异常: {e}")
            try:
                client.close()
            except:
                pass


class SimpleWSServer:
    """简单的 WebSocket 服务器"""
    
    def __init__(self, port: int, rtsp_proxy: RTSPProxyService):
        self.port = port
        self.rtsp_proxy = rtsp_proxy
        self.running = False
        self.server_socket = None
        self.thread = None
    
    def start(self):
        """启动服务器"""
        if self.running:
            return
        
        import socket
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
        self.server_socket.bind(('0.0.0.0', self.port))
        self.server_socket.listen(50)
        self.server_socket.settimeout(1)
        
        self.running = True
        self.thread = threading.Thread(target=self._server_loop, daemon=True)
        self.thread.start()
        
        logger.info(f"WebSocket 服务器已启动: 端口 {self.port}")
    
    def stop(self):
        """停止服务器"""
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
    
    def _server_loop(self):
        """服务器循环"""
        while self.running:
            try:
                client, addr = self.server_socket.accept()
                threading.Thread(target=self._handle_client, args=(client, addr), daemon=True).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"WebSocket 服务器异常: {e}")
    
    def _handle_client(self, client, addr):
        """处理 WebSocket 连接"""
        try:
            client.settimeout(5)
            
            # WebSocket 握手
            request = b''
            while b'\r\n\r\n' not in request:
                d = client.recv(1)
                if not d:
                    client.close()
                    return
                request += d
            
            # 获取 WebSocket Key
            ws_key = None
            for line in request.decode('utf-8', errors='ignore').split('\r\n'):
                if 'sec-websocket-key' in line.lower():
                    ws_key = line.split(':')[1].strip()
                    break
            
            if not ws_key:
                client.close()
                return
            
            # 计算 Accept Key
            accept_key = base64.b64encode(
                hashlib.sha1((ws_key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
            ).decode()
            
            # 发送握手响应
            response = (
                'HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\n'
                'Connection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept_key}\r\n'
                '\r\n'
            )
            client.sendall(response.encode())
            
            # 解析路径获取 stream_id
            request_line = request.decode('utf-8', errors='ignore').split('\r\n')[0]
            parts = request_line.split(' ')
            path = parts[1] if len(parts) > 1 else '/stream1'
            stream_id = path.strip('/') or 'stream1'
            
            # 添加客户端
            self.rtsp_proxy.add_ws_client(stream_id, client)
            
            # 发送最新帧
            buffer = self.rtsp_proxy.get_buffer(stream_id)
            if buffer and buffer.frames:
                self.rtsp_proxy._send_ws_frame(client, buffer.get_latest_frame())
            
            # 保持连接
            while True:
                try:
                    header = client.recv(2)
                    if not header or len(header) < 2:
                        break
                    
                    opcode = header[0] & 0x0F
                    payload_len = header[1] & 0x7F
                    
                    if payload_len == 126:
                        ext = client.recv(2)
                        payload_len = struct.unpack('!H', ext)[0]
                    elif payload_len == 127:
                        ext = client.recv(8)
                        payload_len = struct.unpack('!Q', ext)[0]
                    
                    if payload_len > 0:
                        payload = b''
                        while len(payload) < payload_len:
                            d = client.recv(min(4096, payload_len - len(payload)))
                            if not d:
                                break
                            payload += d
                    
                    if opcode == 0x8:  # CLOSE
                        break
                    elif opcode == 0x9:  # PING
                        client.sendall(bytes([0x8A, 0x00]))
                        
                except socket.timeout:
                    continue
                except:
                    break
            
        except Exception as e:
            logger.error(f"处理 WebSocket 客户端异常: {e}")
        finally:
            if 'stream_id' in locals():
                self.rtsp_proxy.remove_ws_client(stream_id, client)
            try:
                client.close()
            except:
                pass


# ==================== 主程序入口 ====================

def main():
    """主程序入口"""
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("=" * 60)
    print("RTSP Proxy 视频流服务")
    print("=" * 60)
    print(f"HTTP 推流端口: {HTTP_PORT}")
    print(f"WebSocket 端口: {WS_PORT}")
    print(f"HLS 端口: {HLS_PORT}")
    print(f"HLS 目录: {HLS_DIR}")
    print("=" * 60)
    
    # 创建服务
    rtsp_proxy = RTSPProxyService()
    
    # 创建并启动服务器
    http_server = SimpleHTTPServer(HTTP_PORT, rtsp_proxy)
    ws_server = SimpleWSServer(WS_PORT, rtsp_proxy)
    
    http_server.start()
    ws_server.start()
    
    print()
    print("[OK] 服务已启动")
    print()
    print("推流地址: http://<your-ip>:{}/stream".format(HTTP_PORT))
    print("        Headers: X-Camera-ID: <stream_id>")
    print("WebSocket: ws://<your-ip>:{}/<stream_id>".format(WS_PORT))
    print()
    
    # 处理信号
    def signal_handler(sig, frame):
        print("\n正在停止服务...")
        http_server.stop()
        ws_server.stop()
        rtsp_proxy.cleanup()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # 保持运行
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        signal_handler(None, None)


if __name__ == '__main__':
    main()


# ==================== 全局单例 ====================

# 创建全局 RTSP 代理服务实例
rtsp_proxy_service = RTSPProxyService()
