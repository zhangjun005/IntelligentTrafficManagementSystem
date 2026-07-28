FROM python:3.11-slim-bookworm

WORKDIR /app

# 复制预下载的 wheels 文件
COPY wheels/ ./wheels/

# 复制 requirements.txt
COPY requirements.txt .

# 完全替换 sources.list 使用腾讯云镜像
RUN rm -f /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources && \
    echo 'deb https://mirrors.tencent.com/debian/ bookworm main non-free non-free-firmware contrib' > /etc/apt/sources.list && \
    echo 'deb https://mirrors.tencent.com/debian-security/ bookworm-security main' >> /etc/apt/sources.list && \
    echo 'deb https://mirrors.tencent.com/debian/ bookworm-updates main non-free non-free-firmware contrib' >> /etc/apt/sources.list && \
    echo 'deb https://mirrors.tencent.com/debian/ bookworm-backports main non-free non-free-firmware contrib' >> /etc/apt/sources.list && \
    apt-get update && apt-get install -y \
    gcc g++ ffmpeg libavcodec-dev libavformat-dev libavutil-dev libswscale-dev pkg-config curl \
    && rm -rf /var/lib/apt/lists/*

# 从本地 wheels 安装 Python 依赖
RUN pip install --no-cache-dir --no-index --find-links=./wheels -r requirements.txt

# 复制应用代码
COPY app/ ./app/

EXPOSE 8000

ENV TZ=Asia/Shanghai

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
