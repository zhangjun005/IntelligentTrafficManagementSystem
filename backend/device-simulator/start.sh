#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$SCRIPT_DIR"

echo "启动模拟设备容器..."
docker compose up -d --build

echo ""
echo "模拟设备已启动"
echo "查看日志: docker logs -f traffic-device-simulator"
