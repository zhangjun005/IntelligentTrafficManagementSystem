# 设备模拟客户端

该目录提供一个独立 Docker 模拟设备，用于测试设备注册、心跳、命令轮询与代码浏览命令回传。

## 特性
- 仅模拟 `devices/register`、`devices/heartbeat`、`devices/self/commands`、`ack`
- 支持 `list_project_tree` 和 `read_project_file`
- 不上报车流、车牌、检测等业务数据，避免污染数据库
- 挂载 `sample-project` 作为只读示例代码目录

## 使用
- 启动：`./start.sh`
- 停止：`./stop.sh`
- 日志：`docker logs -f traffic-device-simulator`

## 可选环境变量
- `SERVER_URL`：后端地址，默认 `http://host.docker.internal:8000`
- `DEVICE_ID`：模拟设备 ID，默认 `SIM_DEVICE_001`
- `HEARTBEAT_INTERVAL`：心跳秒数，默认 `30`
- `COMMAND_POLL_INTERVAL`：命令轮询秒数，默认 `3`
