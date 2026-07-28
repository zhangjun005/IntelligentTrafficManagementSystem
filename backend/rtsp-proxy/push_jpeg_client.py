#!/usr/bin/env python3
"""
JPEG 推流客户端 - 极简版

使用方式:
    python3 push_jpeg_client.py --server 115.159.100.40 --port 9527 --camera /dev/video2
"""

import socket
import time
import subprocess
import argparse
import os
import sys


def grab_frame(camera: str, width: int = 640, height: int = 480) -> bytes:
    """从摄像头采集一帧 JPEG"""
    try:
        cmd = [
            'ffmpeg',
            '-hide_banner',
            '-loglevel', 'error',
            '-f', 'v4l2',
            '-input_format', 'mjpeg',
            '-video_size', f'{width}x{height}',
            '-i', camera,
            '-frames:v', '1',
            '-f', 'mjpeg',
            '-'
        ]

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=2
        )

        if result.returncode == 0 and len(result.stdout) > 1000:
            return result.stdout
        return None

    except Exception:
        return None


def test_camera(camera: str) -> bool:
    """测试摄像头"""
    if not os.path.exists(camera):
        print(f'[Error] 摄像头不存在: {camera}')
        return False

    print(f'[Info] 测试摄像头 {camera}...')
    for i in range(3):
        frame = grab_frame(camera)
        if frame:
            print(f'[OK] 摄像头正常，帧大小: {len(frame)} bytes')
            return True
        print(f'[Info] 等待摄像头就绪... ({i+1}/3)')
        time.sleep(1)

    print('[Error] 摄像头采集失败')
    return False


def main():
    parser = argparse.ArgumentParser(description='JPEG 推流客户端')
    parser.add_argument('--server', default='115.159.100.40', help='服务器地址')
    parser.add_argument('--port', type=int, default=9527, help='端口')
    parser.add_argument('--camera', default='/dev/video2', help='摄像头设备')
    parser.add_argument('--fps', type=int, default=15, help='帧率')
    parser.add_argument('--width', type=int, default=640, help='宽度')
    parser.add_argument('--height', type=int, default=480, help='高度')

    args = parser.parse_args()

    print('=' * 50)
    print('JPEG 推流客户端')
    print('=' * 50)
    print(f'服务器: {args.server}:{args.port}/stream')
    print(f'摄像头: {args.camera}')
    print(f'分辨率: {args.width}x{args.height}')
    print(f'帧率: {args.fps} FPS')
    print('=' * 50)

    # 测试摄像头
    if not test_camera(args.camera):
        return

    frame_interval = 1.0 / args.fps

    print(f'[Info] 开始推流（长连接模式）...')

    sock = None
    
    try:
        while True:
            start_time = time.time()
            
            # 采集帧
            frame = grab_frame(args.camera, args.width, args.height)
            if not frame:
                time.sleep(0.05)
                continue

            # 保持长连接，自动重连
            try:
                if sock is None:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(30)
                    sock.connect((args.server, args.port))
                    print('[Info] 已连接服务器')
                
                # 发送 HTTP POST 请求（长连接）
                header = (
                    f'POST /stream HTTP/1.1\r\n'
                    f'Host: {args.server}:{args.port}\r\n'
                    f'Content-Type: image/jpeg\r\n'
                    f'X-Camera-ID: stream1\r\n'
                    f'Content-Length: {len(frame)}\r\n'
                    f'\r\n'
                )
                sock.sendall(header.encode() + frame)
                
                # 读取响应（快速读取，不阻塞太久）
                response = b''
                while b'\r\n\r\n' not in response:
                    d = sock.recv(1)
                    if not d:
                        raise Exception('服务器断开')
                    response += d
                
            except Exception as e:
                if sock:
                    try:
                        sock.close()
                    except:
                        pass
                sock = None
                print(f'[Info] 重新连接...')
                time.sleep(1)
                continue

            # 控制帧率
            elapsed = time.time() - start_time
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    except KeyboardInterrupt:
        print('\n[Info] 用户中断')
    finally:
        if sock:
            sock.close()
        print('[Info] 推流结束')


if __name__ == '__main__':
    main()
