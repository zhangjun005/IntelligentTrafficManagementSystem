#!/usr/bin/env python3
"""极简 JPEG 推流服务器 - 纯 Python，无依赖"""
import socket
import struct
import threading
import time
import hashlib
import base64
import sys
from collections import deque

# ==================== 配置 ====================
HTTP_PORT = 9527
WS_PORT = 9999

# ==================== 全局变量 ====================
clients = {}       # {camera_id: set of websocket_clients}
latest = {}        # {camera_id: latest_jpeg_data}
frame_buffers = {} # {camera_id: deque of recent frames (maxlen自动管理)}
buffer_bytes = {} # {camera_id: total bytes in buffer}
MAX_BUFFER_FRAMES = 500  # 最多保留帧数（deque自动淘汰）
MAX_BUFFER_BYTES = 10 * 1024 * 1024  # 10MB 软限制（用于监控）
PLAYBACK_DELAY_MS = 1000  # 播放延迟（毫秒），网络波动时保证流畅
buffer_lock = threading.Lock()  # 线程安全锁


# ==================== HTTP 服务器 ====================
def http_server():
    """接收 JPEG 推流"""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', HTTP_PORT))
    s.listen(50)
    print(f'[HTTP] 端口 {HTTP_PORT} (接收 JPEG)')

    while True:
        try:
            c, addr = s.accept()
            threading.Thread(target=handle_http, args=(c, addr), daemon=True).start()
        except:
            pass


def handle_http(c, addr):
    """处理 HTTP 请求"""
    try:
        c.settimeout(5)

        # 读取请求头
        data = b''
        while b'\r\n\r\n' not in data:
            d = c.recv(4096)
            if not d:
                c.close()
                return
            data += d

        # 解析请求
        lines = data.decode('utf-8', errors='ignore').split('\r\n')
        request_line = lines[0].split(' ')

        if len(request_line) < 2:
            c.close()
            return

        method, path = request_line[0], request_line[1]

        if method != 'POST' or path != '/stream':
            c.sendall(b'HTTP/1.1 404 Not Found\r\n\r\n')
            c.close()
            return

        # 解析 Headers
        headers = {}
        for line in lines[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                headers[k.strip()] = v.strip()

        # 获取 Content-Length
        content_length = int(headers.get('Content-Length', 0))

        # 提取已有 body
        body_start = data.find(b'\r\n\r\n') + 4
        body = data[body_start:]

        # 继续读取剩余 body
        while len(body) < content_length:
            d = c.recv(min(8192, content_length - len(body)))
            if not d:
                break
            body += d

        # 处理 JPEG
        if len(body) > 1000:
            camera_id = headers.get('X-Camera-ID', 'stream1')
            with buffer_lock:
                latest[camera_id] = body
            
            # 缓存到帧缓冲（使用 deque 自动管理）
            frame_len = len(body)
            with buffer_lock:
                if camera_id not in frame_buffers:
                    # 使用 deque 自动淘汰旧帧，O(1) 操作
                    frame_buffers[camera_id] = deque(maxlen=MAX_BUFFER_FRAMES)
                    buffer_bytes[camera_id] = 0
                
                # deque 自动淘汰最老的帧
                frame_buffers[camera_id].append(body)
                buffer_bytes[camera_id] += frame_len
            
            broadcast(camera_id, body)
            
            # 发送响应
            c.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            
            # 长连接：持续读取下一帧
            while True:
                try:
                    # 读取下一帧的 headers
                    c.settimeout(5)
                    data = b''
                    while b'\r\n\r\n' not in data:
                        d = c.recv(4096)
                        if not d:
                            break
                        data += d
                    
                    if not d:
                        break
                    
                    # 解析 headers
                    lines = data.decode('utf-8', errors='ignore').split('\r\n')
                    headers = {}
                    for line in lines:
                        if ':' in line:
                            k, v = line.split(':', 1)
                            headers[k.strip()] = v.strip()
                    
                    content_length = int(headers.get('Content-Length', 0))
                    
                    # 读取 body
                    body = b''
                    while len(body) < content_length:
                        d = c.recv(min(8192, content_length - len(body)))
                        if not d:
                            break
                        body += d
                    
                    if len(body) > 1000:
                        with buffer_lock:
                            latest[camera_id] = body
                        
                        # 缓存（deque 自动管理）
                        frame_len = len(body)
                        with buffer_lock:
                            frame_buffers[camera_id].append(body)
                            buffer_bytes[camera_id] += frame_len
                        
                        broadcast(camera_id, body)
                        c.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                    else:
                        break
                        
                except socket.timeout:
                    break
                except:
                    break
        else:
            c.sendall(b'HTTP/1.1 400 Bad Request\r\n\r\n')

    except Exception as e:
        print(f'[HTTP] 错误: {e}')
    finally:
        c.close()


# ==================== WebSocket 服务器 ====================
def ws_server():
    """WebSocket 播放服务"""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', WS_PORT))
    s.listen(50)
    print(f'[WebSocket] 端口 {WS_PORT} (播放)')

    while True:
        try:
            c, addr = s.accept()
            threading.Thread(target=handle_ws, args=(c, addr), daemon=True).start()
        except:
            pass


def handle_ws(c, addr):
    """处理 WebSocket 连接"""
    print(f'[WS] 新连接来自 {addr}')
    
    # 设置 socket 缓冲区
    c.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
    
    try:
        c.settimeout(5)

        # 读取握手请求
        req = b''
        while b'\r\n\r\n' not in req:
            d = c.recv(1)
            if not d:
                c.close()
                return
            req += d

        # 获取 WebSocket Key
        ws_key = None
        for line in req.decode('utf-8', errors='ignore').split('\r\n'):
            if 'sec-websocket-key' in line.lower():
                ws_key = line.split(':')[1].strip()
                break

        if not ws_key:
            c.close()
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
        c.sendall(response.encode())

        # 解析路径获取 camera_id
        request_line = req.decode('utf-8', errors='ignore').split('\r\n')[0]
        parts = request_line.split(' ')
        path = parts[1] if len(parts) > 1 else '/stream1'
        camera_id = path.strip('/') or 'stream1'

        # 注册客户端
        if camera_id not in clients:
            clients[camera_id] = set()
        clients[camera_id].add(c)

        print(f'[WS] 客户端加入 {camera_id}, 共 {len(clients[camera_id])} 个')

        # 发送最新帧
        if camera_id in latest:
            send_ws_frame(c, latest[camera_id])

        # 保持连接（心跳）
        while True:
            try:
                # 读取完整帧头
                header = c.recv(2)
                if not header or len(header) < 2:
                    break
                
                opcode = header[0] & 0x0F
                payload_len = header[1] & 0x7F
                
                # 处理 payload length
                if payload_len == 126:
                    ext = c.recv(2)
                    payload_len = struct.unpack('!H', ext)[0]
                elif payload_len == 127:
                    ext = c.recv(8)
                    payload_len = struct.unpack('!Q', ext)[0]
                
                # 读取 payload
                if payload_len > 0:
                    payload = b''
                    while len(payload) < payload_len:
                        d = c.recv(min(4096, payload_len - len(payload)))
                        if not d:
                            break
                        payload += d
                
                # 处理控制帧
                if opcode == 0x8:  # CLOSE
                    break
                elif opcode == 0x9:  # PING - 回复 PONG
                    c.sendall(bytes([0x8A, 0x00]))
                    
            except socket.timeout:
                break
            except Exception as e:
                print(f'[WS] 读取错误: {e}')
                break

    except Exception as e:
        print(f'[WS] 连接异常: {e}')
    finally:
        # 移除客户端
        for cam in clients:
            clients[cam].discard(c)
        c.close()


def send_ws_frame(c, data):
    """发送 WebSocket 二进制帧"""
    try:
        length = len(data)
        if length < 126:
            frame = bytes([0x82, length]) + data
        elif length < 65536:
            frame = bytes([0x82, 126]) + struct.pack('!H', length) + data
        else:
            frame = bytes([0x82, 127]) + struct.pack('!Q', length) + data
        c.sendall(frame)
    except Exception as e:
        print(f'[WS] 发送帧失败: {e}')


def broadcast(camera_id, data):
    """广播给所有客户端（异步，不阻塞接收）"""
    if camera_id not in clients or not clients[camera_id]:
        return

    # 异步广播，不阻塞HTTP请求
    def _do_broadcast():
        dead = set()
        for c in list(clients.get(camera_id, [])):
            try:
                send_ws_frame(c, data)
            except:
                dead.add(c)
        for c in dead:
            if camera_id in clients:
                clients[camera_id].discard(c)
    
    threading.Thread(target=_do_broadcast, daemon=True).start()


# ==================== 主程序 ====================
if __name__ == '__main__':
    print('=' * 50)
    print('极简 JPEG 流媒体服务器')
    print('=' * 50)
    print(f'HTTP 推流:   http://115.159.100.40:{HTTP_PORT}/stream')
    print(f'WebSocket:   ws://115.159.100.40:{WS_PORT}/stream1')
    print(f'测试页面:    jpeg_simple.html')
    print('=' * 50)
    print()

    # 启动服务器
    threading.Thread(target=http_server, daemon=True).start()
    threading.Thread(target=ws_server, daemon=True).start()

    print('[OK] 服务器已启动')
    print()

    # 保持运行
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print('\n[INFO] 正在停止...')
        sys.exit(0)
