#!/bin/bash
# 循环推流脚本：扫描 /videos 目录下的所有视频文件，
# 每个视频作为一个 RTSP 流推到 mediamtx。
#
# RTSP URL 格式：rtsp://<mediamtx-host>:9000/live/<filename>-without-ext
#
# 环境变量：
#   MEDIAMTX_HOST   mediamtx 主机名或 IP（默认 backend-mediamtx-1）
#   MEDIAMTX_PORT   mediamtx RTSP 端口（默认 9000）
#   RTSP_PATH_PREFIX RTSP 路径前缀（默认 live）
#   TRANSPORT       RTSP 传输协议 tcp/udp（默认 tcp，需与 mediamtx 配置一致）
#   REENCODE        是否重编码 yes/no（默认 no，使用 -c copy）

set -u

MEDIAMTX_HOST="${MEDIAMTX_HOST:-backend-mediamtx-1}"
MEDIAMTX_PORT="${MEDIAMTX_PORT:-9000}"
# 通过判断变量是否被 set（含空字符串）来决定是否使用默认值
# 这样 docker-compose 里 RTSP_PATH_PREFIX: "" 会被保留，不会回退到 "live"
if [ "${RTSP_PATH_PREFIX+x}" != "x" ]; then
    RTSP_PATH_PREFIX="live"
fi
TRANSPORT="${TRANSPORT:-tcp}"
REENCODE="${REENCODE:-no}"

VIDEOS_DIR="/videos"

echo "[streamer] === Configuration ==="
echo "[streamer] MEDIAMTX_HOST     = ${MEDIAMTX_HOST}"
echo "[streamer] MEDIAMTX_PORT     = ${MEDIAMTX_PORT}"
echo "[streamer] RTSP_PATH_PREFIX  = ${RTSP_PATH_PREFIX}"
echo "[streamer] TRANSPORT         = ${TRANSPORT}"
echo "[streamer] REENCODE          = ${REENCODE}"
echo "[streamer] VIDEOS_DIR        = ${VIDEOS_DIR}"

# 等 mediamtx 可达
echo "[streamer] waiting for mediamtx at ${MEDIAMTX_HOST}:${MEDIAMTX_PORT} ..."
for i in $(seq 1 60); do
    if (echo > /dev/tcp/${MEDIAMTX_HOST}/${MEDIAMTX_PORT}) 2>/dev/null; then
        echo "[streamer] mediamtx is reachable"
        break
    fi
    sleep 1
done

# 收集视频文件
mapfile -t VIDEOS < <(find "${VIDEOS_DIR}" -maxdepth 1 -type f \
    \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.mkv" -o -iname "*.avi" -o -iname "*.ts" -o -iname "*.flv" \) \
    | sort)

if [ ${#VIDEOS[@]} -eq 0 ]; then
    echo "[streamer] WARNING: no video files found in ${VIDEOS_DIR}"
    echo "[streamer] supported extensions: mp4 mov mkv avi ts flv"
    echo "[streamer] sleeping forever to keep container alive for inspection"
    sleep infinity
fi

echo "[streamer] found ${#VIDEOS[@]} video(s):"
for v in "${VIDEOS[@]}"; do
    echo "  - $(basename "$v")"
done

# 推流函数
push_stream() {
    local file="$1"
    local name="$(basename "${file%.*}")"
    # 当 RTSP_PATH_PREFIX 为空时直接用 ${name}，避免出现 rtsp://host:port//name 双斜杠
    local path_segment="${name}"
    if [ -n "${RTSP_PATH_PREFIX}" ]; then
        path_segment="${RTSP_PATH_PREFIX}/${name}"
    fi
    local url="rtsp://${MEDIAMTX_HOST}:${MEDIAMTX_PORT}/${path_segment}"

    if [ "${REENCODE}" = "yes" ]; then
        # 重编码（CPU 换带宽/兼容性）
        ffmpeg -hide_banner -loglevel info -re -stream_loop -1 -i "$file" \
            -c:v libx264 -preset ultrafast -tune zerolatency \
            -g 30 -keyint_min 30 -sc_threshold 0 \
            -c:a aac -b:a 128k \
            -f rtsp -rtsp_transport "${TRANSPORT}" \
            "$url"
    else
        # 直接拷贝原始码流（零 CPU、零码率变化）
        ffmpeg -hide_banner -loglevel info -re -stream_loop -1 -i "$file" \
            -c copy \
            -f rtsp -rtsp_transport "${TRANSPORT}" \
            "$url"
    fi
}

# 并行启动所有推流（每个视频一个 ffmpeg 进程）
PIDS=()
for v in "${VIDEOS[@]}"; do
    push_stream "$v" &
    PIDS+=($!)
    echo "[streamer] started pushing $(basename "$v") (pid=$!)"
done

# 监听退出信号：任一推流进程退出则整体退出
trap 'echo "[streamer] shutting down..."; kill ${PIDS[@]} 2>/dev/null; exit' SIGTERM SIGINT

echo "[streamer] all streams started, waiting..."

# 等待任一进程退出
while [ ${#PIDS[@]} -gt 0 ]; do
    for i in "${!PIDS[@]}"; do
        pid="${PIDS[$i]}"
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "[streamer] ffmpeg pid=$pid exited"
            unset 'PIDS[i]'
        fi
    done
    # 重建数组以保持索引连续
    PIDS=("${PIDS[@]}")
    sleep 2
done

echo "[streamer] all streams exited, restart container to retry"
exit 1