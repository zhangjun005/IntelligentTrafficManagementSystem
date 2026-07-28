FROM jrottenberg/ffmpeg:6.1-ubuntu2204

# 安装 bash 用于运行启动脚本（基础镜像只有 sh）
RUN apt-get update && apt-get install -y --no-install-recommends \
        bash \
        coreutils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /streamer

# 复制启动脚本
COPY scripts/stream.sh /streamer/stream.sh
RUN chmod +x /streamer/stream.sh

# 视频源目录（只读挂载）
VOLUME ["/videos"]

# 健康检查：检查 ffmpeg 进程是否存在
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD pgrep -f "ffmpeg" > /dev/null || exit 1

ENTRYPOINT ["/streamer/stream.sh"]