# 开发板 RTSP 推流部署指南

## 系统架构

```
┌─────────────┐      H.264       ┌──────────────┐      FLV       ┌─────────────┐
│  开发板摄像头  │ ──(ffmpeg)──> │   云服务器    │ ──(ffmpeg)──> │   前端页面   │
│  (/dev/video)│   RTSP/TCP     │   mediamtx   │   WebSocket   │   flv.js    │
└─────────────┘                └──────────────┘               └─────────────┘
                                     │
                                     ▼
                              ┌──────────────┐
                              │  FLV封装器    │
                              │ rtsp_server  │
                              │   _flv.py    │
                              └──────────────┘
```

## 一键部署（复制到开发板执行）

### 1. 创建推流脚本

在**开发板**上执行：

```bash
cat > /root/push_h264.py << 'PYTHON_SCRIPT'
#!/usr/bin/env python3
"""
RTSP H.264 推流脚本 - Python 版本

使用方式:
    python3 push_h264.py
    python3 push_h264.py rtsp://115.159.100.40:8554/stream1 /dev/video2
    python3 push_h264.py rtsp://115.159.100.40:8554/stream1 /dev/video2 1280 720 25 800
"""

import subprocess
import sys
import argparse
import os


def get_default_device():
    """获取默认摄像头设备"""
    devices = []
    for i in range(10):
        dev = f'/dev/video{i}'
        if os.path.exists(dev):
            devices.append(dev)
    if devices:
        return devices[-1]
    return '/dev/video2'


def get_ffmpeg_path():
    """获取 ffmpeg 路径"""
    paths = ['/usr/bin/ffmpeg', '/usr/local/bin/ffmpeg', 'ffmpeg']
    for path in paths:
        try:
            subprocess.run([path, '-version'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return path
        except:
            continue
    return 'ffmpeg'


def main():
    parser = argparse.ArgumentParser(description='RTSP H.264 推流脚本')
    parser.add_argument('rtsp_url', nargs='?', default='rtsp://115.159.100.40:8554/stream1',
                        help='RTSP 推流地址 (默认: rtsp://115.159.100.40:8554/stream1)')
    parser.add_argument('device', nargs='?', default=None,
                        help=f'摄像头设备 (默认: 自动检测)')
    parser.add_argument('width', nargs='?', type=int, default=1280,
                        help='视频宽度 (默认: 1280)')
    parser.add_argument('height', nargs='?', type=int, default=720,
                        help='视频高度 (默认: 720)')
    parser.add_argument('fps', nargs='?', type=int, default=25,
                        help='帧率 (默认: 25)')
    parser.add_argument('bitrate', nargs='?', type=int, default=800,
                        help='码率 Kbps (默认: 800)')
    
    args = parser.parse_args()
    
    device = args.device or get_default_device()
    ffmpeg = get_ffmpeg_path()
    
    print('=' * 50)
    print('RTSP H.264 推流 (Python版)')
    print('=' * 50)
    print(f'推流地址: {args.rtsp_url}')
    print(f'摄像头设备: {device}')
    print(f'分辨率: {args.width}x{args.height}')
    print(f'帧率: {args.fps}')
    print(f'码率: {args.bitrate} Kbps')
    print(f'FFmpeg: {ffmpeg}')
    print('=' * 50)
    print('按 Ctrl+C 停止推流')
    print('=' * 50)
    
    cmd = [
        ffmpeg,
        '-hide_banner',
        '-loglevel', 'warning',
        '-f', 'v4l2',
        '-input_format', 'mjpeg',
        '-video_size', f'{args.width}x{args.height}',
        '-framerate', str(args.fps),
        '-i', device,
        '-c:v', 'libx264',
        '-preset', 'ultrafast',
        '-tune', 'zerolatency',
        '-profile:v', 'baseline',
        '-level', '3.1',
        '-pix_fmt', 'yuv420p',
        '-b:v', f'{args.bitrate}k',
        '-maxrate', f'{args.bitrate * 2}k',
        '-bufsize', f'{args.bitrate * 4}k',
        '-keyint_min', str(args.fps * 2),
        '-g', str(args.fps * 4),
        '-sc_threshold', '0',
        '-pkt_size', '1024',
        '-f', 'rtsp',
        '-rtsp_transport', 'tcp',
        args.rtsp_url
    ]
    
    print(f'\n[Info] 正在启动 FFmpeg...\n')
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            text=True
        )
        
        for line in process.stdout:
            line = line.strip()
            if line:
                print(f'[FFmpeg] {line}')
        
        process.wait()
        
    except KeyboardInterrupt:
        print('\n[Info] 正在停止推流...')
        process.terminate()
        try:
            process.wait(timeout=5)
        except:
            process.kill()
        print('[Info] 推流已停止')
        sys.exit(0)
    
    except FileNotFoundError:
        print('[Error] ffmpeg 未找到，请安装: apt install ffmpeg')
        sys.exit(1)
    
    except Exception as e:
        print(f'[Error] {e}')
        sys.exit(1)


if __name__ == '__main__':
    main()
PYTHON_SCRIPT
```

### 2. 给执行权限

```bash
chmod +x /root/push_h264.py
```

### 3. 启动推流

```bash
# 基本用法（使用默认参数）
python3 /root/push_h264.py

# 指定参数
python3 /root/push_h264.py rtsp://115.159.100.40:8554/stream1 /dev/video2 1280 720 25 800

# 多摄像头（后台运行）
python3 /root/push_h264.py rtsp://115.159.100.40:8554/stream1 /dev/video2 &
python3 /root/push_h264.py rtsp://115.159.100.40:8554/stream2 /dev/video3 &
```

### 4. 其他命令

```bash
# 查看摄像头列表
ls -la /dev/video*

# 测试摄像头
ffmpeg -f v4l2 -list_formats all -i /dev/video2

# 查看推流进程
ps aux | grep ffmpeg

# 停止推流
pkill -f ffmpeg
pkill -f push_h264
```

## 参数说明

| 参数 | 位置 | 默认值 | 说明 |
|------|------|--------|------|
| rtsp_url | 1 | rtsp://115.159.100.40:8554/stream1 | 云服务器地址 |
| device | 2 | 自动检测 | 摄像头设备 |
| width | 3 | 1280 | 视频宽度 |
| height | 4 | 720 | 视频高度 |
| fps | 5 | 25 | 帧率 |
| bitrate | 6 | 800 | 码率 (Kbps) |

## 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| ffmpeg not found | 未安装 | `apt install ffmpeg` |
| Unable to open device | 设备不存在 | `ls /dev/video*` 查看 |
| Connection refused | 服务器未启动 | 检查云服务器 |
| RTP packets too big | 包太大 | 脚本已自动设置 -pkt_size 1024 |

## 自动监控脚本（可选）

```bash
cat > /root/watch_stream.py << 'EOF'
#!/usr/bin/env python3
"""推流监控脚本 - 自动重启"""
import subprocess
import time
import sys
import os

RTSP_URL = 'rtsp://115.159.100.40:8554/stream1'
DEVICE = '/dev/video2'
LOG_FILE = '/root/stream.log'

def log(msg):
    timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
    line = f'[{timestamp}] {msg}'
    print(line)
    with open(LOG_FILE, 'a') as f:
        f.write(line + '\n')

def is_running():
    result = subprocess.run(['pgrep', '-f', 'push_h264.py'], capture_output=True)
    return result.returncode == 0

def start_stream():
    log('启动推流...')
    subprocess.Popen(
        ['python3', '/root/push_h264.py', RTSP_URL, DEVICE],
        stdout=open(LOG_FILE, 'a'),
        stderr=subprocess.STDOUT
    )

def main():
    log('推流监控启动')
    while True:
        if not is_running():
            log('检测到推流中断，正在重启...')
            start_stream()
            time.sleep(5)
        time.sleep(10)

if __name__ == '__main__':
    main()
EOF
chmod +x /root/watch_stream.py

# 启动监控（后台运行）
nohup python3 /root/watch_stream.py &
```
