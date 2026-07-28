"""
一次性脚本：解析 traffic_4k_mainline_20260716.log → replay.jsonl

每行 JSON 对应日志中一个 frame= 时刻（1081 个时间点）。
字段：
  frame_idx: int        # 该时间点对应的帧号（10, 20, 30, ..., 10810）
  active: int           # 当帧活跃车辆数（track 行数）
  vehicles: [           # 当帧每一辆车的状态
    {track_id, class, score, plate?, plate_color?, plate_conf?}
  ]
  new_plates: [        # crop_saved 里的“首次识别”（产生 plate upload 事件）
    {track_id, plate, class, color, confidence, frame_idx}
  ]
  fps: float           # 来自 frame= 行的 fps= 值
  """
import json
import re
import sys
from pathlib import Path

LOG = Path('/root/uploadVideo/traffic_4k_mainline_20260716.log')
OUT = Path('/root/backend/device-simulator/replay.jsonl')

FRAME_RE = re.compile(r'^stream=(\d+) frame=(\d+) fps=([\d.]+) capture_ms=([\d.]+) infer_ms=([\d.]+) traffic_ms=([\d.]+) plate_ms=([\d.]+) plate_calls=(\d+)')
TRACK_RE = re.compile(r'^stream=(\d+) track id=(\d+) class=(\S+) score=([\d.]+)(?: plate=(\S+) color=(\S+) plate_conf=([\d.]+))?$')
CROP_RE  = re.compile(r'^stream=(\d+) crop_saved track=(\d+) plate=(\S+) class=(\S+) color=(\S+) confidence=([\d.]+)')

# person 是行人不是车，应过滤掉
NON_VEHICLE = {'person'}

def main():
    if not LOG.exists():
        sys.exit(f'log not found: {LOG}')
    OUT.parent.mkdir(parents=True, exist_ok=True)

    n_frames = 0
    n_vehicles_total = 0
    n_crop_saved = 0

    with LOG.open() as f, OUT.open('w') as out:
        current_frame = None
        vehicles_buf = []
        fps_val = 12.0
        pending_crop = []   # 攒 crop_saved（会在下一个 frame 行 flush）
        last_emitted_frame = -1

        def flush_frame(prev_frame_idx, vehicles_in_frame, fps_in, crops_to_attach):
            nonlocal n_frames, n_vehicles_total
            if prev_frame_idx is None:
                return
            # 过滤掉 person
            vehicles_kept = [v for v in vehicles_in_frame if v['class'] not in NON_VEHICLE]
            record = {
                'frame_idx': prev_frame_idx,
                'active': len(vehicles_kept),
                'vehicles': vehicles_kept,
                'new_plates': crops_to_attach,
                'fps': fps_in,
            }
            out.write(json.dumps(record, ensure_ascii=False) + '\n')
            n_frames += 1
            n_vehicles_total += len(vehicles_kept)

        for line in f:
            line = line.rstrip('\n')

            # frame= 行：先 flush 上一帧，然后把新帧作为 current_frame
            m = FRAME_RE.match(line)
            if m:
                # flush 上一帧 + 累积的 crop_saved（这些 crop_saved 发生在上一帧之后，到这一帧之间）
                flush_frame(current_frame, vehicles_buf, fps_val, pending_crop)
                pending_crop = []
                current_frame = int(m.group(2))
                fps_val = float(m.group(3))
                vehicles_buf = []
                continue

            # crop_saved：暂存，等下一帧 flush 时一起挂到“上一帧”上
            m = CROP_RE.match(line)
            if m:
                crop_obj = {
                    'track_id': int(m.group(2)),
                    'plate': m.group(3),
                    'class': m.group(4),
                    'color': m.group(5),
                    'confidence': float(m.group(6)),
                }
                pending_crop.append(crop_obj)
                n_crop_saved += 1
                continue

            # track 行
            m = TRACK_RE.match(line)
            if m:
                v = {
                    'track_id': int(m.group(2)),
                    'class': m.group(3),
                    'score': float(m.group(4)),
                }
                if m.group(5):
                    v['plate'] = m.group(5)
                    v['plate_color'] = m.group(6)
                    v['plate_conf'] = float(m.group(7))
                vehicles_buf.append(v)
                continue

        # 文件末尾：flush 最后一帧 + 剩余 crop_saved
        flush_frame(current_frame, vehicles_buf, fps_val, pending_crop)

    print(f'Wrote {OUT}')
    print(f'  frames:     {n_frames}')
    print(f'  total vehicle-states: {n_vehicles_total}')
    print(f'  crop_saved: {n_crop_saved}')
    print(f'  jsonl size: {OUT.stat().st_size} bytes')

if __name__ == '__main__':
    main()
