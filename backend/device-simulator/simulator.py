import json
import logging
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s'
)
logger = logging.getLogger('device-simulator')

SERVER_URL = os.getenv('SERVER_URL', 'http://host.docker.internal:8000').rstrip('/')
API_BASE = os.getenv('API_BASE', '/api/v1')
DEVICE_ID = os.getenv('DEVICE_ID', 'SIM_DEVICE_001')
DEVICE_NAME = os.getenv('DEVICE_NAME', '代码浏览模拟设备')
DEVICE_TYPE = os.getenv('DEVICE_TYPE', 'hybrid')
FIRMWARE_VERSION = os.getenv('FIRMWARE_VERSION', 'sim-v1.0.0')
HEARTBEAT_INTERVAL = int(os.getenv('HEARTBEAT_INTERVAL', '30'))
COMMAND_POLL_INTERVAL = int(os.getenv('COMMAND_POLL_INTERVAL', '3'))
PROJECT_ROOT = Path(os.getenv('PROJECT_ROOT', '/workspace/project')).resolve()
AUTO_CREATE_SAMPLE_TREE = os.getenv('AUTO_CREATE_SAMPLE_TREE', 'true').lower() == 'true'

# 流量上报配置
ENABLE_FLOW_REPORTING = os.getenv('ENABLE_FLOW_REPORTING', 'false').lower() == 'true'
FLOW_REPORT_INTERVAL = int(os.getenv('FLOW_REPORT_INTERVAL', '30'))  # 秒
MANAGED_INTERSECTIONS = os.getenv('MANAGED_INTERSECTIONS', 'I1782041018767').split(',')  # 管理的路口列表

# 车牌上报配置
ENABLE_PLATE_REPORTING = os.getenv('ENABLE_PLATE_REPORTING', 'false').lower() == 'true'
PLATE_REPORT_INTERVAL = int(os.getenv('PLATE_REPORT_INTERVAL', '45'))  # 秒
PLATE_LIMIT = int(os.getenv('PLATE_LIMIT', '8'))  # 单次上报车牌数量上限

# 车牌图片配置（与后端 plate_images 表 + plate-upload image 字段联动）
PLATE_INCLUDE_IMAGES = os.getenv('PLATE_INCLUDE_IMAGES', 'true').lower() == 'true'  # 是否带图
PLATE_IMAGE_PROBABILITY = float(os.getenv('PLATE_IMAGE_PROBABILITY', '0.6'))  # 单条 plate 带图概率 0-1
PLATE_IMAGE_MIN_BYTES = int(os.getenv('PLATE_IMAGE_MIN_BYTES', '200'))  # 生成的最小 PNG 字节数

# ============== 回放模式（从 traffic_4k_mainline_20260716.log 解析出来的真实数据） ==============
# 启用后，flow/plate 上报的内容、节奏都完全由回放数据驱动（其它生成逻辑失效）。
# REPLAY_MODE = true | false
REPLAY_MODE = os.getenv('REPLAY_MODE', 'false').lower() == 'true'
# 回放文件路径（容器内绝对路径）。解析器见 parse_log.py
REPLAY_FILE = os.getenv('REPLAY_FILE', '/workspace/replay.jsonl')
# 回放循环：true 时跑完一份从头再来，false 时跑完即停
REPLAY_LOOP = os.getenv('REPLAY_LOOP', 'true').lower() == 'true'

session = requests.Session()
session.headers.update({
    'Content-Type': 'application/json',
    'User-Agent': f'DeviceSimulator/{FIRMWARE_VERSION}'
})


def api_request(method: str, path: str, **kwargs) -> Optional[Dict[str, Any]]:
    url = f"{SERVER_URL}{API_BASE}{path}"
    try:
        response = session.request(method, url, timeout=20, **kwargs)
        if path == '/flow/report' and method == 'POST':
            try:
                logger.info('Flow payload: %s', json.dumps(kwargs.get('json', {}), ensure_ascii=False)[:400])
            except Exception:
                pass
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()
    except requests.RequestException as exc:
        logger.error('Request failed %s %s: %s', method, url, exc)
        return None


def ensure_sample_tree() -> None:
    if not AUTO_CREATE_SAMPLE_TREE:
        return

    PROJECT_ROOT.mkdir(parents=True, exist_ok=True)
    files = {
        PROJECT_ROOT / 'README.md': '# Device Simulator Sample\n\nThis folder is used for command testing.\n',
        PROJECT_ROOT / 'src' / 'main.py': 'def main():\n    print("hello from simulator")\n\n\nif __name__ == "__main__":\n    main()\n',
        PROJECT_ROOT / 'src' / 'services' / 'device.py': 'class DeviceService:\n    def heartbeat(self):\n        return {"ok": True}\n',
        PROJECT_ROOT / 'config' / 'app.json': json.dumps({"env": "simulator", "feature": "code-browser"}, ensure_ascii=False, indent=2) + '\n'
    }

    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(content, encoding='utf-8')


def register_device() -> bool:
    payload = {
        'device_id': DEVICE_ID,
        'device_name': DEVICE_NAME,
        'device_type': DEVICE_TYPE,
        'firmware_version': FIRMWARE_VERSION,
        'hardware_info': {
            'simulator': True,
            'supports_reporting': False,
            'supports_code_browser': True,
        },
        'network': {
            'ip': '192.168.1.100',
            'mac': '02:00:00:00:00:01',
            'signal_strength': -45,
        },
        'rtsp_streams': []
    }
    result = api_request('POST', '/devices/register', json=payload)
    ok = bool(result and result.get('status') == 'ok')
    logger.info('Register device: %s', 'ok' if ok else 'failed')
    return ok


def send_heartbeat() -> bool:
    payload = {
        'device_id': DEVICE_ID,
        'uptime': int(time.time()),
        'cpu_temp': 42.5,
        'cpu_usage': 18.0,
        'memory_usage': 35.0,
        'disk_usage': 22.0,
        'power_status': 'normal',
        'signal_strength': None,
        'managed_intersections_status': []
    }
    result = api_request('POST', '/devices/heartbeat', json=payload)
    ok = bool(result and result.get('status') == 'ok')
    if ok:
        logger.info('Heartbeat sent')
    return ok


FIXED_PLATES = [
    '湘B3565J', '浙R3S65J', '浙BDM178', '浙B4296K', '浙BFX528',
    '粤BE1528', '豫ME29AK', '川HFY578', '粤MFV57M', '浙BDH1T8',
    '浙J0P32A', '川BW8T32', '苏NV566A', '粤SX8T37', '川NWS661',
    '苏NTN4L41', '湘B5606T', '浙B560D5T', '沪B56C6E', '使M5N66T',
    '川BSU241', '川J1L3AT', '粤AAW12T', '粤AK16A7', '沪A523QP',
    '浙BW8132', '豫BDMH18', '浙B27BL1', '浙B233X9', '甘B38BH2',
]

def _random_image_b64(plate_number: str = '', min_bytes: int = PLATE_IMAGE_MIN_BYTES) -> str:
    """生成合法可被浏览器渲染的 PNG 模拟车牌抓拍图 (160x80, 蓝底白字)。

    修复 (2026-07-16)：原先是 1x1 透明 PNG + plate_number 派生 padding 字节。
    padding 不是合法 PNG chunk，浏览器解码失败 → 显示 element-plus 默认 placeholder (绿底)；
    preview 大图打开也是空。

    现在用 zlib + 手构造 PNG chunks 生成 160x80 真车牌图（蓝底白字），
    不同 plate 通过不同的字模像素保证 base64 hash 不同，仍不会被后端 dedup 合并。

    无 Pillow 依赖（device-simulator 是轻量容器，装 Pillow 体积太大）。
    """
    import base64
    import struct
    import zlib

    FONT = {
        '0': '01110:10001:10011:10101:11001:10001:01110',
        '1': '00100:01100:00100:00100:00100:00100:01110',
        '2': '01110:10001:00001:00010:00100:01000:11111',
        '3': '11110:00001:00001:01110:00001:00001:11110',
        '4': '00010:00110:01010:10010:11111:00010:00010',
        '5': '11111:10000:11110:00001:00001:10001:01110',
        '6': '00110:01000:10000:11110:10001:10001:01110',
        '7': '11111:00001:00010:00100:01000:01000:01000',
        '8': '01110:10001:10001:01110:10001:10001:01110',
        '9': '01110:10001:10001:11111:00001:00010:01100',
        'A': '01110:10001:10001:11111:10001:10001:10001',
        'B': '11110:10001:10001:11110:10001:10001:11110',
        'C': '01110:10001:10000:10000:10000:10001:01110',
        'D': '11100:10010:10001:10001:10001:10010:11100',
        'E': '11111:10000:10000:11110:10000:10000:11111',
        'F': '11111:10000:10000:11110:10000:10000:10000',
        'G': '01110:10001:10000:10111:10001:10001:01110',
        'H': '10001:10001:10001:11111:10001:10001:10001',
        'J': '00111:00010:00010:00010:00010:10010:01100',
        'K': '10001:10010:10100:11000:10100:10010:10001',
        'L': '10000:10000:10000:10000:10000:10000:11111',
        'M': '10001:11011:10101:10101:10001:10001:10001',
        'N': '10001:11001:10101:10011:10001:10001:10001',
        'P': '11110:10001:10001:11110:10000:10000:10000',
        'Q': '01110:10001:10001:10001:10101:10010:01101',
        'R': '11110:10001:10001:11110:10100:10010:10001',
        'S': '01111:10000:10000:01110:00001:00001:11110',
        'T': '11111:00100:00100:00100:00100:00100:00100',
        'U': '10001:10001:10001:10001:10001:10001:01110',
        'V': '10001:10001:10001:10001:10001:01010:00100',
        'W': '10001:10001:10001:10101:10101:10101:01010',
        'X': '10001:10001:01010:00100:01010:10001:10001',
        'Y': '10001:10001:01010:00100:00100:00100:00100',
        'Z': '11111:00001:00010:00100:01000:10000:11111',
        ' ': '00000:00000:00000:00000:00000:00000:00000',
        '使': '00100:11111:00100:01110:10101:10101:01110',
        '领': '01100:10000:11111:01000:11111:00100:11111',
    }

    def png_chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)

    width, height = 160, 80
    bg = (40, 60, 180)        # 车牌蓝
    border = (200, 200, 200)  # 白边
    plate_bg = (240, 240, 240) # 白底
    fg = (20, 20, 80)         # 蓝字

    pixels = [[bg] * width for _ in range(height)]
    # 边框 (2 px)
    for x in range(width):
        for t in (0, 1, height - 2, height - 1):
            pixels[t][x] = border
    for y in range(height):
        for t in (0, 1, width - 2, width - 1):
            pixels[y][t] = border
    # 白底内框
    for y in range(8, height - 8):
        for x in range(8, width - 8):
            pixels[y][x] = plate_bg

    # 画字 (5x7)
    text = plate_number or ' '
    char_w = 5
    spacing = 1
    n = len(text)
    total_w = n * (char_w + spacing) - spacing
    # 字符宽度自适应
    if total_w > width - 24:
        char_w = 4
        spacing = 1
        # 重新算总宽 (用 4x7 时)
        # 但 4x7 字模没有, 退化: 缩放 5x7 字模 (每行间隔丢 1 列)
        total_w = n * (char_w + spacing) - spacing
        scale = '4x7'
    else:
        scale = '5x7'
    x0 = max(12, (width - total_w) // 2)
    y0 = (height - 7) // 2
    for ci, ch in enumerate(text):
        glyph_str = FONT.get(ch.upper(), FONT[' '])
        rows = glyph_str.split(':')
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == '1':
                    if scale == '5x7':
                        px = x0 + ci * (char_w + spacing) + rx
                    else:  # 4x7: 每 5 列映射 4 列
                        px = x0 + ci * (char_w + spacing) + int(rx * 4 / 5)
                    py = y0 + ry
                    if 0 <= px < width and 0 <= py < height:
                        pixels[py][px] = fg

    # raw bytes: 每行 filter byte (0) + width*3 RGB
    raw = b""
    for row in pixels:
        raw += b"\x00"
        for r, g, b in row:
            raw += bytes((r, g, b))
    compressed = zlib.compress(raw, 9)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    idat = png_chunk(b"IDAT", compressed)
    iend = png_chunk(b"IEND", b"")
    png_bytes = sig + ihdr + idat + iend

    # min_bytes 兼容: 不足时在 IEND 后追加 tEXt chunk（合法且浏览器不渲染）
    # 注意：浏览器只读到第一个 IEND 就停；tEXt chunk 在 IEND 之后浏览器忽略。
    # 但后端 dedup 用整个文件 hash，所以我们把 plate_text 写到 tEXt chunk → 仍然 dedupe-safe。
    if min_bytes and len(png_bytes) < min_bytes:
        text_data = f"plate={plate_number}".encode('utf-8') if plate_number else b'x'
        # 重复 tEXt chunk 直到达到 min_bytes
        extra = b""
        while len(png_bytes) + len(extra) < min_bytes:
            extra += png_chunk(b"tEXt", text_data)
        png_bytes = png_bytes + extra

    return base64.b64encode(png_bytes).decode()


def _random_plate(intersection_id: str, plate_prefix: str = '京') -> Dict[str, Any]:
    letters = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
    plate_number = random.choice(FIXED_PLATES)
    plate: Dict[str, Any] = {
        'plate_number': plate_number,
        'plate_color': random.choice(['蓝', '黄', '绿', '白']),
        'vehicle_type': random.choice(['car', 'truck', 'bus', 'motorcycle']),
        'vehicle_color': random.choice(['黑', '白', '银', '红', '蓝']),
        'vehicle_brand': random.choice(['丰田', '本田', '大众', '比亚迪', '特斯拉']),
        'speed': round(random.uniform(20, 80), 1),
        'confidence': round(random.uniform(0.78, 0.99), 2),
        'direction': random.choice(['北向南', '南向北', '东向西', '西向东']),
        'intersection_id': intersection_id,
        'lane_id': f"L{random.randint(1,4)}",
    }

    # === 新增：可选抓拍图 ===
    if PLATE_INCLUDE_IMAGES and random.random() < PLATE_IMAGE_PROBABILITY:
        plate['image'] = {
            'base64': _random_image_b64(plate_number=plate_number),
            'file_name': f"plate_{plate_number}_{random.randint(1000,9999)}.jpg",
            'camera_id': f"CAM_{random.randint(1,8):03d}",
        }

    return plate



def _build_detection(intersection_id: str) -> Dict[str, Any]:
    total_count = random.randint(5, 35)
    avg_speed = round(random.uniform(25, 65), 1)
    congestion_level = round(min(1.0, max(0.0, (total_count - 5) / 40 + random.uniform(-0.05, 0.05))), 2)
    vehicle_types = {
        'car': max(0, total_count - random.randint(0, 6)),
        'truck': random.randint(0, 4),
        'bus': random.randint(0, 2),
        'motorcycle': random.randint(0, 3),
    }
    vehicle_types = {k: max(0, v) for k, v in vehicle_types.items()}
    actual_total = sum(vehicle_types.values())
    if actual_total == 0:
        vehicle_types['car'] = total_count

    return {
        'intersection_id': intersection_id,
        'timestamp': datetime.now().isoformat(),
        'detection_data': {
            'total_count': total_count,
            'avg_speed': avg_speed,
            'congestion_level': congestion_level,
            'vehicle_types': vehicle_types,
            'data_source': 'device_simulator',
            'confidence': random.randint(85, 99),
        }
    }


# ============================================================
# Replay 模式（从 traffic_4k_mainline_20260716.log 解析出来的真实数据）
# ============================================================
# 加载一次到内存，按 "每 10 秒前进一步" 的节奏推进 cursor。
# 启动后立即发送"第一帧"的数据，之后每 10 秒前进一帧。
# 跑完 1081 帧后根据 REPLAY_LOOP 决定从头循环还是停。

REPLAY_DATA: List[Dict[str, Any]] = []
REPLAY_INDEX: int = -1  # -1 表示尚未发送过任何帧
REPLAY_ACCUMULATED_PLATES: List[Dict[str, Any]] = []  # 攒起来但还没上报的 plate


def _load_replay_data() -> bool:
    """Load replay.jsonl once at startup. Returns True if data is loaded."""
    global REPLAY_DATA
    p = Path(REPLAY_FILE)
    if not p.exists():
        logger.error('REPLAY_MODE=true 但找不到回放文件: %s', REPLAY_FILE)
        return False
    try:
        records = []
        with p.open('r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                records.append(json.loads(line))
        if not records:
            logger.error('回放文件为空: %s', REPLAY_FILE)
            return False
        REPLAY_DATA = records
        logger.info('Replay loaded: %d frames from %s', len(REPLAY_DATA), REPLAY_FILE)
        return True
    except Exception as exc:
        logger.exception('加载回放文件失败: %s', exc)
        return False


def _class_to_vehicle_type(cls: str) -> str:
    """Map replay class names to backend vehicle_types keys."""
    mapping = {
        'car': 'car',
        'truck': 'truck',
        'bus': 'bus',
        'motorcycle': 'motorcycle',
        'bicycle': 'motorcycle',
        'person': 'person',
        'van': 'truck',
    }
    return mapping.get(cls, 'car')


def _advance_replay_cursor() -> Optional[Dict[str, Any]]:
    """Step forward by one frame. Returns the new current frame, or None if exhausted (and not looping)."""
    global REPLAY_INDEX, REPLAY_ACCUMULATED_PLATES
    if not REPLAY_DATA:
        return None
    next_idx = REPLAY_INDEX + 1
    if next_idx >= len(REPLAY_DATA):
        if not REPLAY_LOOP:
            logger.info('回放结束（非循环模式），停止上报')
            return None
        next_idx = 0
        logger.info('回放到达末尾，从头循环')
    REPLAY_INDEX = next_idx
    cur = REPLAY_DATA[next_idx]
    # 把当前帧的 new_plates 攒起来，下一次 plate_upload 时上报
    REPLAY_ACCUMULATED_PLATES.extend(cur.get('new_plates', []) or [])
    return cur


def _send_flow_report_replay() -> bool:
    """Send flow report using the current replay frame's active vehicle count and class breakdown."""
    if not MANAGED_INTERSECTIONS:
        return False
    cur = _advance_replay_cursor()
    if cur is None:
        return False

    intersection_id = MANAGED_INTERSECTIONS[0].strip()
    vehicles = cur.get('vehicles', []) or []
    active = cur.get('active', len(vehicles))

    # 按 class 拆分到 vehicle_types
    vehicle_types: Dict[str, int] = {'car': 0, 'truck': 0, 'bus': 0, 'motorcycle': 0}
    for v in vehicles:
        vt = _class_to_vehicle_type(v.get('class', 'car'))
        vehicle_types[vt] = vehicle_types.get(vt, 0) + 1
    # total_count 与拆分之和保持一致
    total_count = active

    # 用 score 简单映射到 avg_speed（score 越高→速度越快；仅做看起来合理的取值）
    scores = [v.get('score', 0.5) for v in vehicles if v.get('score') is not None]
    if scores:
        avg_score = sum(scores) / len(scores)
        avg_speed = round(25 + avg_score * 35, 1)  # 25 ~ 60 km/h
    else:
        avg_speed = round(random.uniform(30, 50), 1)

    congestion_level = round(min(1.0, max(0.0, (total_count - 5) / 25)), 2) if total_count > 5 else 0.0

    detection = {
        'intersection_id': intersection_id,
        'timestamp': datetime.now().isoformat(),
        'detection_data': {
            'total_count': total_count,
            'avg_speed': avg_speed,
            'congestion_level': congestion_level,
            'vehicle_types': vehicle_types,
            'data_source': 'device_simulator_replay',
            'confidence': random.randint(85, 99),
            'frame_idx': cur.get('frame_idx'),
        },
    }

    payload = {
        'device_id': DEVICE_ID,
        'device_name': DEVICE_NAME,
        'managed_intersections': [{'id': intersection_id, 'name': intersection_id}],
        'detections': [detection],
    }
    result = api_request('POST', '/flow/report', json=payload)
    ok = bool(result and result.get('success') is True)
    logger.info(
        'Flow[replay] frame=%s active=%s total_count=%s vehicle_types=%s sent -> %s',
        cur.get('frame_idx'), active, total_count, vehicle_types, ok,
    )
    return ok


def _send_plate_upload_replay() -> bool:
    """Send plate upload using accumulated new_plates from replay cursor.

    新帧的 new_plates 在 _advance_replay_cursor 中已经累加到 REPLAY_ACCUMULATED_PLATES；
    本函数把它们按 PLATE_LIMIT 分批发完，发完后清空。
    如果当前没有攒的 plate，就不发（保留 10s 节流）。
    """
    if not MANAGED_INTERSECTIONS:
        return False
    intersection_id = MANAGED_INTERSECTIONS[0].strip()

    plates_batch = REPLAY_ACCUMULATED_PLATES[:PLATE_LIMIT]
    if not plates_batch:
        logger.debug('Plate[replay] no accumulated plates, skip')
        return True  # not a failure, just nothing to send
    del REPLAY_ACCUMULATED_PLATES[:PLATE_LIMIT]

    plates = []
    for p in plates_batch:
        plate_obj: Dict[str, Any] = {
            'plate_number': p.get('plate'),
            'plate_color': p.get('color') or '蓝',
            'vehicle_type': _class_to_vehicle_type(p.get('class', 'car')),
            'vehicle_color': random.choice(['黑', '白', '银', '红', '蓝']),
            'vehicle_brand': random.choice(['丰田', '本田', '大众', '比亚迪', '特斯拉']),
            'speed': round(random.uniform(25, 70), 1),
            'confidence': float(p.get('confidence', random.uniform(0.85, 0.99))),
            'direction': random.choice(['北向南', '南向北', '东向西', '西向东']),
            'intersection_id': intersection_id,
            'lane_id': f"L{random.randint(1,4)}",
        }
        if PLATE_INCLUDE_IMAGES and random.random() < PLATE_IMAGE_PROBABILITY:
            plate_obj['image'] = {
                'base64': _random_image_b64(plate_number=plate_obj['plate_number']),
                'file_name': f"plate_{plate_obj['plate_number']}_{random.randint(1000,9999)}.jpg",
                'camera_id': f"CAM_{random.randint(1,8):03d}",
            }
        plates.append(plate_obj)

    payload = {
        'device_id': DEVICE_ID,
        'device_name': DEVICE_NAME,
        'plates': plates,
    }
    result = api_request('POST', '/device-data/plate-upload', json=payload)
    ok = bool(result and result.get('status') == 'ok')
    logger.info(
        'Plate[replay] sent=%d saved=%s -> %s',
        len(plates), result.get('saved_count') if isinstance(result, dict) else '?', ok,
    )
    return ok





def send_flow_report() -> bool:
    if not ENABLE_FLOW_REPORTING or not MANAGED_INTERSECTIONS:
        return False

    if REPLAY_MODE:
        return _send_flow_report_replay()

    detections = []
    for intersection_id in MANAGED_INTERSECTIONS:
        detections.append(_build_detection(intersection_id.strip() or 'I1782041018767'))

    payload = {
        'device_id': DEVICE_ID,
        'device_name': DEVICE_NAME,
        'managed_intersections': [{'id': iid.strip(), 'name': iid.strip()} for iid in MANAGED_INTERSECTIONS],
        'detections': detections,
    }
    result = api_request('POST', '/flow/report', json=payload)
    ok = bool(result and result.get('success') is True)
    logger.info('Flow report sent -> %s', ok)
    return ok


def send_plate_upload() -> bool:
    if not ENABLE_PLATE_REPORTING:
        return False

    if REPLAY_MODE:
        return _send_plate_upload_replay()

    intersection_id = MANAGED_INTERSECTIONS[0] if MANAGED_INTERSECTIONS else 'I1782041018767'
    count = max(1, min(PLATE_LIMIT, int(random.gauss(5, 2))))
    count = max(1, min(12, count))
    plates = [_random_plate(intersection_id) for _ in range(count)]
    payload = {
        'device_id': DEVICE_ID,
        'device_name': DEVICE_NAME,
        'plates': plates,
    }
    result = api_request('POST', '/device-data/plate-upload', json=payload)
    ok = bool(result and result.get('status') == 'ok')
    logger.info('Plate upload sent -> %s, saved=%s', ok, result.get('saved_count') if isinstance(result, dict) else '?')
    return ok


def build_tree(
    root: Path,
    max_depth: int,
    include_hidden: bool,
    allowed_extensions: Optional[List[str]],
    current_depth: int = 0
) -> List[Dict[str, Any]]:
    if current_depth > max_depth or not root.exists() or not root.is_dir():
        return []

    entries: List[Dict[str, Any]] = []
    for child in sorted(root.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
        if not include_hidden and child.name.startswith('.'):
            continue
        relative_path = child.relative_to(PROJECT_ROOT).as_posix()
        if child.is_file() and allowed_extensions and child.suffix not in allowed_extensions:
            continue
        node: Dict[str, Any] = {
            'name': child.name,
            'path': relative_path,
            'type': 'directory' if child.is_dir() else 'file'
        }
        if child.is_dir():
            node['children'] = build_tree(
                child,
                max_depth,
                include_hidden,
                allowed_extensions,
                current_depth + 1,
            )
        entries.append(node)
    return entries


def handle_list_project_tree(params: Dict[str, Any]) -> Dict[str, Any]:
    root_key = params.get('root', 'repo')
    max_depth = int(params.get('max_depth', 3))
    include_hidden = bool(params.get('include_hidden', False))
    allowed_extensions = params.get('allowed_extensions') or None
    tree = build_tree(PROJECT_ROOT, max_depth, include_hidden, allowed_extensions)
    return {
        'root': root_key,
        'project_root': str(PROJECT_ROOT),
        'tree': tree
    }


def handle_read_project_file(params: Dict[str, Any]) -> Dict[str, Any]:
    relative_path = params.get('path') or params.get('file_path')
    if not relative_path:
        raise ValueError('missing path')

    target_path = (PROJECT_ROOT / relative_path).resolve()
    if PROJECT_ROOT not in target_path.parents and target_path != PROJECT_ROOT:
        raise ValueError('path out of project root')
    if not target_path.exists() or not target_path.is_file():
        raise FileNotFoundError(relative_path)

    start_line = max(1, int(params.get('start_line', 1)))
    limit_lines = max(1, min(200, int(params.get('limit_lines', 200))))
    encoding = params.get('encoding', 'utf-8')

    lines = target_path.read_text(encoding=encoding).splitlines()
    selected = lines[start_line - 1:start_line - 1 + limit_lines]
    return {
        'path': relative_path,
        'start_line': start_line,
        'end_line': start_line + len(selected) - 1 if selected else start_line,
        'content': '\n'.join(selected)
    }



def handle_detection_command(params: Dict[str, Any], action: str) -> Dict[str, Any]:
    """处理检测命令（启动/停止）

    Args:
        params: 命令参数
        action: 操作类型 'start_detection' 或 'stop_detection'
    """
    intersection_id = params.get('intersection_id')
    detection_type = params.get('detection_type', 'both')

    if action == 'start_detection':
        sensitivity = params.get('sensitivity', 5)
        result = {
            'status': 'success',
            'output': '检测流程已启动',
            'started_at': datetime.now().isoformat(),
            'intersections': [intersection_id] if intersection_id else ['I1782041018767'],
            'detection_type': detection_type,
            'sensitivity': sensitivity,
            'action': 'start_detection',
        }
    else:
        reason = params.get('reason', 'command')
        result = {
            'status': 'success',
            'output': '检测流程已关闭',
            'stopped_at': datetime.now().isoformat(),
            'intersections': [intersection_id] if intersection_id else ['I1782041018767'],
            'detection_type': detection_type,
            'reason': reason,
            'action': 'stop_detection',
        }

    result['intersection_id'] = intersection_id
    return result


def handle_adjust_signal(params: Dict[str, Any]) -> Dict[str, Any]:
    """处理信号调整命令（Agent 或其他来源下发）

    模拟信号机响应，字段与 spec /devices/commands/specs/adjust_signal 对齐。

    范围校验（与 spec v2 一致，越界直接 raise, 由 handle_command 转 failed ack）：
    - road_id        : 0-3
    - adjust_signal  : 0-7
    - priority       : 1-10
    - valid_seconds  : 10-3600
    """
    intersection_id = params.get('intersection_id')

    road_id = params.get('road_id', 0)
    if not isinstance(road_id, int) or road_id not in (0, 1, 2, 3):
        raise ValueError(f"road_id 必须是 0-3, 收到 {road_id!r}")

    adjust_signal = int(params.get('adjust_signal', 0))
    if adjust_signal not in range(8):
        raise ValueError(f"adjust_signal 必须是 0-7, 收到 {adjust_signal!r}")

    priority = int(params.get('priority', 5))
    if priority < 1 or priority > 10:
        raise ValueError(f"priority 必须是 1-10, 收到 {priority}")

    valid_seconds = int(params.get('valid_seconds', 300))
    if valid_seconds < 10 or valid_seconds > 3600:
        raise ValueError(f"valid_seconds 必须是 10-3600, 收到 {valid_seconds}")

    return {
        'status': 'success',
        'intersection_id': intersection_id,
        'road_id': road_id,
        'adjust_signal': adjust_signal,
        'previous_signal': 0,
        'applied_at': datetime.now().isoformat(),
        'valid_seconds': valid_seconds,
        'priority': priority,
        'source': params.get('source', 'unknown'),
        'reason': params.get('reason', ''),
        'signal_controller': {
            'model': 'sim-SignalController-v1',
            'firmware': 'sim-v1.0.0',
            'port': 'COM3',
        },
    }


def handle_clear_signal(params: Dict[str, Any]) -> Dict[str, Any]:
    """处理清除信号调整命令"""
    intersection_id = params.get('intersection_id')
    road_id = params.get('road_id')
    return {
        'status': 'success',
        'intersection_id': intersection_id,
        'road_id': road_id,
        'cleared_at': datetime.now().isoformat(),
        'message': f'路口 {intersection_id} 道路 {road_id} 信号调整已清除，恢复正常调度',
    }


# 运维操作处理器（模拟执行）
OPS_HANDLERS = {
    'restart': {
        'simulate': lambda: {
            'action': 'restart_process',
            'status': 'success',
            'output': '进程已重启，PID: 1234'
        },
        'confirm_safe': False,
    },
    'reboot': {
        'simulate': lambda: {
            'action': 'system_reboot',
            'status': 'success',
            'output': '设备将在 5 秒后重启'
        },
        'confirm_safe': False,
    },
    'view_log': {
        'simulate': lambda: {
            'status': 'success',
            'output': '[INFO] 系统运行正常\n[WARN] CPU 使用率 45%\n[INFO] 内存使用率 38%\n[INFO] 心跳 #9999 已发送\n[INFO] 命令队列已处理 12 条',
            'log_count': 5
        },
        'confirm_safe': True,
    },
    'check_process': {
        'simulate': lambda: {
            'status': 'success',
            'output': '进程状态: main(running), mqtt_client(running), signal_control(running), traffic_monitor(running)',
            'processes': [
                {'name': 'main', 'pid': 1234, 'status': 'running', 'cpu': 2.1, 'mem': 15},
                {'name': 'mqtt_client', 'pid': 1235, 'status': 'running', 'cpu': 0.5, 'mem': 8},
                {'name': 'signal_control', 'pid': 1236, 'status': 'running', 'cpu': 1.2, 'mem': 12},
                {'name': 'traffic_monitor', 'pid': 1237, 'status': 'running', 'cpu': 3.4, 'mem': 22},
            ]
        },
        'confirm_safe': True,
    },
    'sync_time': {
        'simulate': lambda: {
            'status': 'success',
            'output': '时间同步完成: 2026-06-11 09:17:30 CST (NTP: time.google.com)',
            'offset_ms': 12
        },
        'confirm_safe': True,
    },
    'clear_cache': {
        'simulate': lambda: {
            'status': 'success',
            'output': '缓存清理完成，释放空间: 12.3 MB',
            'cleared_files': 47
        },
        'confirm_safe': True,
    },
    'check_network': {
        'simulate': lambda: {
            'status': 'success',
            'output': '网络检测完成: ping 8.8.8.8 (3/3 OK, rtt: 45ms), DNS: 8.8.8.8 (OK)',
            'interfaces': [
                {'name': 'eth0', 'status': 'up', 'ip': '192.168.1.100', 'loss': '0%'},
                {'name': 'wlan0', 'status': 'down', 'ip': None, 'loss': None},
            ]
        },
        'confirm_safe': True,
    },
    'pull_code': {
        'simulate': lambda: {
            'status': 'success',
            'output': '代码拉取完成: branch=main, commit=a1b2c3d (2 files changed, +15 -3)',
            'branch': 'main',
            'commit': 'a1b2c3d',
            'changes': {'files': 2, 'added': 15, 'removed': 3}
        },
        'confirm_safe': True,
    },
    'start_detection': {
        'simulate': lambda: {
            'status': 'success',
            'output': '检测流程已启动',
            'started_at': datetime.now().isoformat(),
            'intersection_id': None,
            'detection_type': 'both'
        },
        'confirm_safe': True,
    },
    'stop_detection': {
        'simulate': lambda: {
            'status': 'success',
            'output': '检测流程已停止',
            'stopped_at': datetime.now().isoformat(),
            'intersection_id': None
        },
        'confirm_safe': True,
    },
}


def handle_ops_command(params: Dict[str, Any], command_name: str = None) -> Dict[str, Any]:
    task_id = params.get('task_id')
    # operation 在 params 中可选，优先从 params 获取，否则从 command_name 获取
    operation = params.get('operation') or params.get('command') or command_name
    handler = OPS_HANDLERS.get(operation)

    if not handler:
        # 尝试从 command_name 直接匹配（处理非 ops_ 前缀的命令如 restart, sync_time 等）
        if command_name and command_name in OPS_HANDLERS:
            operation = command_name
            handler = OPS_HANDLERS[operation]
        else:
            raise ValueError(f'unsupported operation: {operation}')

    # 执行模拟
    result = handler['simulate']()
    result['task_id'] = task_id
    result['operation'] = operation
    return result


def ack_command(
    command_id: str,
    status: str,
    result: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
) -> bool:
    payload: Dict[str, Any] = {'status': status}
    if result is not None:
        payload['result'] = result
    if error_message:
        payload['error_message'] = error_message

    response = api_request(
        'POST',
        f'/devices/self/commands/{command_id}/ack?device_id={DEVICE_ID}',
        json=payload,
    )
    ok = bool(response and response.get('status') == 'ok')
    logger.info('Ack command %s -> %s (%s)', command_id, status, 'ok' if ok else 'failed')
    return ok


def handle_command(command: Dict[str, Any]) -> None:
    command_id = command.get('id')
    command_name = command.get('command')
    params = command.get('params') or {}

    if not command_id or not command_name:
        return

    ack_command(command_id, 'acked', result={'message': 'command received by simulator'})

    try:
        if command_name == 'list_project_tree':
            result = handle_list_project_tree(params)
        elif command_name == 'read_project_file':
            result = handle_read_project_file(params)
        elif command_name == 'start_detection':
            result = handle_detection_command(params, 'start_detection')
        elif command_name == 'stop_detection':
            result = handle_detection_command(params, 'stop_detection')
        elif command_name == 'adjust_signal':
            result = handle_adjust_signal(params)
        elif command_name == 'clear_signal':
            result = handle_clear_signal(params)
        elif command_name in ('restart', 'sync_time', 'reboot', 'reset', 'upgrade', 'config_update', 'pull_code', 'check_process', 'view_log', 'check_network', 'clear_cache'):
            # Ops 类命令统一交给 handle_ops_command，传递 command_name 以便 fallback
            result = handle_ops_command(params, command_name)
        elif command_name.startswith('ops_'):
            result = handle_ops_command(params, command_name)
        else:
            result = {
                'message': f'unsupported command handled safely by simulator: {command_name}',
                'command': command_name,
                'params': params
            }
        ack_command(command_id, 'executed', result=result)
    except Exception as exc:
        logger.exception('Command execution failed: %s', command_name)
        ack_command(command_id, 'failed', error_message=str(exc))


def poll_commands() -> List[Dict[str, Any]]:
    response = api_request('GET', f'/devices/self/commands?device_id={DEVICE_ID}&limit=10')
    if not response:
        return []
    return response.get('commands', [])


def main() -> None:
    ensure_sample_tree()

    if REPLAY_MODE:
        if not _load_replay_data():
            logger.error('回放数据未加载，回放模式无法启动')
            sys.exit(1)

    while not register_device():
        logger.info('Retry register in 5s')
        time.sleep(5)

    last_heartbeat = 0.0
    last_flow_report = 0.0
    last_plate_upload = 0.0
    while True:
        now = time.time()
        if now - last_heartbeat >= HEARTBEAT_INTERVAL:
            send_heartbeat()
            last_heartbeat = now

        if ENABLE_FLOW_REPORTING and now - last_flow_report >= FLOW_REPORT_INTERVAL:
            send_flow_report()
            last_flow_report = now

        if ENABLE_PLATE_REPORTING and now - last_plate_upload >= PLATE_REPORT_INTERVAL:
            send_plate_upload()
            last_plate_upload = now

        commands = poll_commands()
        for command in commands:
            handle_command(command)

        time.sleep(COMMAND_POLL_INTERVAL)


if __name__ == '__main__':
    main()
