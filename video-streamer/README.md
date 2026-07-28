# video-streamer

把本地视频文件循环推成 RTSP 流，注入到同机的 [MediaMTX](https://github.com/bluenviron/mediamtx)，
供前端以 RTSP / HLS / WebRTC 拉取播放。

## 网络拓扑

```
+-----------------------+       docker 内部网络       +-------------------------+
|  video-rtsp-streamer  |  ─── rtsp://backend- ───>  |  backend-mediamtx-1     |
|  (ffmpeg 循环推流)     |       mediamtx-1:9000      |  (mediamtx :9000 收流)  |
+-----------------------+      (走 veth，零 NAT)      +-------------------------+
                                                          |
                                                          │ rtsp/hls/webrtc
                                                          v
                                                       前端播放器
```

推流容器和 mediamtx 容器在同一个 docker 网络里，走的是 veth pair，
**完全在宿主机内核里转发，不经过宿主机的网卡，也没有 NAT**，
带宽和延迟上和本机 → 本机没有实质区别。

## 目录结构

```
video-streamer/
├── Dockerfile
├── docker-compose.yml
├── scripts/
│   └── stream.sh            # 启动脚本，扫描 /videos 并并行推流
├── videos/                  # 放视频文件的地方（mp4 / mov / mkv / avi / ts / flv）
│   └── README.md
└── README.md
```

## 使用步骤

### 1. 把视频放进 `videos/` 目录

把要循环推的视频文件复制到 `videos/` 下，支持的后缀：

```
mp4 mov mkv avi ts flv
```

文件名（不含扩展名）会作为 RTSP 路径的 stream name。

例：

```
videos/
├── intersection-01.mp4     -> rtsp://<host>:9000/live/intersection-01
├── intersection-02.mp4     -> rtsp://<host>:9000/live/intersection-02
└── highway-cam.mp4         -> rtsp://<host>:9000/live/highway-cam
```

### 2. 启动

```bash
cd /root/video-streamer
docker compose up -d --build
```

### 3. 验证推流是否成功

```bash
# 查看推流日志
docker compose logs -f

# 在 mediamtx 容器内查看已注册的 path
docker exec backend-mediamtx-1 curl -s http://localhost:9997/v3/paths/list | jq
```

应该能看到形如：

```json
{
  "items": [
    { "name": "live/intersection-01", "ready": true, "tracks": [...] },
    { "name": "live/intersection-02", "ready": true, "tracks": [...] }
  ]
}
```

### 4. 前端拉流

mediamtx 已经把 :9000 映射到宿主机，所以从宿主机的浏览器或后端服务都可以拉：

```
rtsp://<宿主机IP>:9000/live/intersection-01
```

也可以走 mediamtx 提供的 WebRTC / HLS（端口已在后端 compose 中暴露）：

```
webrtc:  http://<宿主机IP>:8889/live/intersection-01
hls:     http://<宿主机IP>:8890/live/intersection-01/index.m3u8
```

## 关键配置

`docker-compose.yml` 里的环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MEDIAMTX_HOST` | `backend-mediamtx-1` | mediamtx 容器名（同 docker 网络 DNS 名） |
| `MEDIAMTX_PORT` | `9000` | mediamtx RTSP 端口（与 mediamtx.yml 一致） |
| `RTSP_PATH_PREFIX` | `live` | RTSP 路径前缀 |
| `TRANSPORT` | `tcp` | 传输协议（mediamtx.yml 里是 tcp-only，必须保持一致） |
| `REENCODE` | `no` | `no` = `-c copy` 零 CPU，`yes` = 重编码（兼容性更好但耗 CPU） |

## 常见问题

### 推流失败，连接超时

99% 是网络没 join 上。先检查：

```bash
docker network ls | grep backend_default
docker network inspect backend_default | grep video-rtsp-streamer
```

如果 `video-rtsp-streamer` 不在 `backend_default` 的 Containers 列表里，说明 external 网络没接好。
**最常见原因**：后端 compose 项目名不是 `backend`（比如用了 `-p xxx`），那网络名就是 `xxx_default`，
需要相应修改 `docker-compose.yml` 里的 `name: backend_default` 和 `MEDIAMTX_HOST`。

### 视频格式不被 mediamtx 接收

mediamtx 会自动检测 H.264 / H.265 / AAC / Opus 等常见编码。如果原始视频是 VP9、AV1 等非主流编码，
需要把 `REENCODE=yes` 打开，让 ffmpeg 强制转成 H.264。

### 容器重启后流断开

mediamtx 配置的 `sourceOnDemand: no` 表示只要有人推就保持连接。容器重启后 ffmpeg 会自动重连，
但短暂的几秒钟断流是不可避免的。

### 想换不同的 mediamtx 实例（比如远程）

修改 `MEDIAMTX_HOST` 为远程地址，例如 `rtsp.example.com`，并把 `networks` 改成 `default`：

```yaml
networks:
  - default
```

然后去掉 external 网络那部分。

## 停掉

```bash
docker compose down
```
