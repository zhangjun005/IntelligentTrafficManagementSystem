/**
 * 现场演示页面
 * 展示交通流感知与信号控制闭环
 */
<template>
  <div class="live-demo-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <div class="bar-left">
        <h2>交通管控闭环实时演示系统</h2>
        <div class="intersection-selector">
          <el-select
            v-model="selectedIntersection"
            placeholder="选择路口"
            size="default"
            @change="onIntersectionChange"
            class="selector intersection-select"
          >
            <el-option
              v-for="item in intersections"
              :key="item.id"
              :label="getIntersectionDisplayName(item)"
              :value="item.id"
            />
          </el-select>
          <el-select
            v-model="selectedCamera"
            placeholder="选择BM1684摄像头"
            size="default"
            @change="prepareSelectedCamera"
            class="selector camera-selector"
            :disabled="!selectedIntersection"
          >
            <el-option
              v-for="cam in cameras"
              :key="cam.id"
              :label="getCameraDisplayName(cam)"
              :value="cam.id"
            >
              <span>{{ getCameraDisplayName(cam) }}</span>
              <span class="camera-option-status" :class="cam.status">{{ getCameraStatusLabel(cam.status) }}</span>
            </el-option>
          </el-select>
        </div>
      </div>
      <div class="bar-right">
        <div class="system-status" :class="isSystemOnline ? 'online' : 'offline'">
          <span class="status-dot"></span>
          <span>{{ isSystemOnline ? '系统运行中' : '系统离线' }}</span>
        </div>
        <div class="time-display">{{ currentTime }}</div>
        <el-button type="primary" @click="refreshData" :loading="loading">
          <span class="refresh-icon-wrapper">
            <el-icon class="refresh-icon"><Refresh /></el-icon>
          </span>
          刷新
        </el-button>
      </div>
    </div>

    <div class="demo-session-panel" :class="demoSession.active ? 'running' : 'standby'">
      <div class="demo-session-head">
        <div>
          <div class="demo-session-title">
            <el-icon><Connection /></el-icon>
            <span>{{ demoSession.active ? '本轮真实闭环演示' : '现场演示待命' }}</span>
            <el-tag v-if="demoSession.active" size="small" type="success" effect="dark">
              {{ demoSession.id }}
            </el-tag>
          </div>
          <div class="demo-session-subtitle">
            {{ demoSession.active
              ? `已运行${formatDuration(demoElapsedSeconds)}，页面只展示本轮产生的新证据`
              : '开始后将隔离历史记录，并按真实数据推进闭环步骤' }}
          </div>
        </div>
        <el-button
          type="success"
          :loading="videoLoading"
          :disabled="!selectedCamera || !isSelectedCameraOnline"
          @click="beginDemoSession"
        >
          <el-icon><VideoPlay /></el-icon>
          {{ demoSession.active ? '重新开始本轮演示' : '开始现场演示' }}
        </el-button>
      </div>

      <div v-if="demoBlockingIssues.length" class="demo-warning">
        <el-icon><Warning /></el-icon>
        <span>当前阻塞：{{ demoBlockingIssues.join('，') }}</span>
      </div>

      <div class="demo-timeline">
        <template v-for="(step, index) in demoSteps" :key="step.key">
          <div class="demo-step" :class="step.state">
            <div class="demo-step-index">
              <el-icon v-if="step.state === 'done'"><Check /></el-icon>
              <span v-else>{{ index + 1 }}</span>
            </div>
            <div class="demo-step-copy">
              <div class="demo-step-name">{{ step.name }}</div>
              <div class="demo-step-detail">{{ step.detail }}</div>
            </div>
          </div>
          <div v-if="index < demoSteps.length - 1" class="demo-step-arrow">→</div>
        </template>
      </div>
    </div>

    <!-- 主内容区：大画面加闭环侧栏 -->
    <div class="main-grid">
      <!-- 左侧：视频监控 -->
      <div class="grid-left">
        <div class="panel video-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><VideoPlay /></el-icon>
              <span>BM1684实时检测画面</span>
            </div>
            <div class="panel-tags">
              <el-tag size="small" type="info">{{ selectedIntersectionName || '未选择' }}</el-tag>
              <el-tag size="small" :type="isSelectedCameraOnline ? 'success' : 'info'">
                {{ selectedCameraName || '未选择摄像头' }}
              </el-tag>
            </div>
          </div>
          <div class="video-wrapper">
            <div class="video-placeholder" v-if="!currentStreamUrl && !videoLoading">
              <el-icon :size="60" color="#409EFF"><VideoPlay /></el-icon>
              <p>{{ videoPlaceholderText }}</p>
              <el-button
                class="video-start-button"
                type="success"
                size="large"
                :disabled="!selectedCamera || !isSelectedCameraOnline"
                @click="beginDemoSession"
              >
                <el-icon><VideoPlay /></el-icon>
                开始现场演示
              </el-button>
            </div>
            <LiveStreamPlayer
              v-else
              ref="playerRef"
              :playback="currentPlayback"
              @status-change="handlePlaybackStatusChange"
              @error="handlePlaybackError"
            />
            <!-- 事故告警叠加 -->
            <div v-if="incidentAlert" class="incident-overlay">
              <div class="incident-alert">
                <el-icon :size="20"><Warning /></el-icon>
                <span>事故: {{ incidentAlert.type }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 车流量趋势图 -->
        <div class="panel chart-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><Connection /></el-icon>
              <span>车流量预测趋势</span>
            </div>
            <div class="flow-stats">
              <div class="flow-stat">
                <span class="stat-label">当前车辆</span>
                <span class="stat-value">{{ currentFlowValue }} <small>辆</small></span>
              </div>
              <div class="flow-stat prediction">
                <span class="stat-label">预测流量</span>
                <span class="stat-value">{{ predictedFlowValue }} <small>辆</small></span>
              </div>
            </div>
          </div>
          <div class="chart-wrapper">
            <ForecastTrendChart
              :historical-data="historicalData"
              :predictions="predictionsData"
              :forecast-periods="24"
              class="trend-chart"
            />
          </div>
        </div>

        <!-- 下方三栏：自动闭环 / 信号命令 / 车牌识别（与车流图等宽） -->
        <div class="bottom-row">
          <!-- 自动调控闭环 -->
          <div class="panel auto-loop-panel">
            <div class="panel-header">
              <div class="panel-title">
                <el-icon><Cpu /></el-icon>
                <span>自动调控闭环</span>
              </div>
              <el-tag size="small" type="success" effect="dark">无需人工操作</el-tag>
            </div>
            <div class="closed-loop-list">
              <div class="closed-loop-step" :class="systemStatus[0].status === 'online' ? 'active' : 'waiting'">
                <div class="closed-loop-icon"><el-icon><VideoPlay /></el-icon></div>
                <div class="closed-loop-body">
                  <div class="closed-loop-title">摄像头实时感知</div>
                  <div class="closed-loop-value">
                    {{ trafficData.vehicleCount }}辆 · {{ getCongestionText(trafficData.congestionIndex) }}
                  </div>
                </div>
                <el-tag size="small" :type="systemStatus[0].status === 'online' ? 'success' : 'info'">
                  {{ systemStatus[0].status === 'online' ? '运行中' : '等待设备' }}
                </el-tag>
              </div>
              <div class="closed-loop-arrow">↓</div>
              <div class="closed-loop-step" :class="latestSignalCommand ? 'active' : 'waiting'">
                <div class="closed-loop-icon"><el-icon><Cpu /></el-icon></div>
                <div class="closed-loop-body">
                  <div class="closed-loop-title">BM1684边缘决策</div>
                  <div class="closed-loop-value" v-if="latestSignalCommand">
                    {{ getSignalActionLabel(latestSignalCommand.adjust_signal) }} ·
                    {{ latestSignalCommand.congestion_reason || getSignalSourceLabel(latestSignalCommand.source) }}
                  </div>
                  <div class="closed-loop-value" v-else>等待实时车流触发</div>
                </div>
                <el-tag size="small" :type="latestSignalCommand ? 'primary' : 'info'">
                  {{ latestSignalCommand ? getSignalSourceLabel(latestSignalCommand.source) : '自动待命' }}
                </el-tag>
              </div>
              <div class="closed-loop-arrow">↓</div>
              <div class="closed-loop-step" :class="systemStatus[2].status === 'online' ? 'active' : 'waiting'">
                <div class="closed-loop-icon"><el-icon><Guide /></el-icon></div>
                <div class="closed-loop-body">
                  <div class="closed-loop-title">STM32实体执行</div>
                  <div class="closed-loop-value">{{ systemStatus[2].value }}</div>
                </div>
                <el-tag
                  size="small"
                  :type="latestSignalCommand ? getSignalCommandStatusType(latestSignalCommand.status) : 'info'"
                >
                  {{ latestSignalCommand ? getSignalCommandStatusLabel(latestSignalCommand.status) : '等待命令' }}
                </el-tag>
              </div>
            </div>
            <div class="backup-control-bar">
              <span class="backup-label">备用操作</span>
              <span v-if="currentAdvice" class="backup-advice">{{ currentAdvice.title }}</span>
              <el-button size="small" type="info" plain :loading="adviceLoading" @click="triggerCloudAdvice">
                生成云端建议
              </el-button>
              <el-button v-if="currentAdvice" size="small" type="primary" plain @click="applyAdvice">
                下发建议
              </el-button>
              <el-button v-if="currentAdvice" size="small" text @click="dismissAdvice">忽略</el-button>
            </div>
          </div>

          <!-- 信号控制记录 -->
          <div class="panel signal-panel">
            <div class="panel-header">
              <div class="panel-title">
                <el-icon><Box /></el-icon>
                <span>最近信号调节命令</span>
              </div>
            </div>
            <div class="signal-content">
              <div v-if="visibleSignalCommands.length" class="signal-command-list">
                <div v-for="command in visibleSignalCommands.slice(0, 3)" :key="command.id" class="signal-command-item">
                  <div class="signal-command-main">
                    <span class="signal-command-action">{{ getSignalActionLabel(command.adjust_signal) }}</span>
                    <el-tag size="small" :type="getSignalCommandStatusType(command.status)">
                      {{ getSignalCommandStatusLabel(command.status) }}
                    </el-tag>
                  </div>
                  <div class="signal-command-meta">
                    <span>{{ getSignalDirectionLabel(command.road_id) }}</span>
                    <span>{{ getSignalSourceLabel(command.source) }}</span>
                    <span>{{ formatTime(command.created_at) }}</span>
                  </div>
                  <div v-if="command.congestion_reason" class="signal-command-reason">
                    {{ command.congestion_reason }}
                  </div>
                </div>
              </div>
              <el-empty v-else description="暂无信号调节命令" :image-size="48" />
              <div class="signal-actions">
                <el-button type="info" plain size="small" @click="manualControl" :disabled="!selectedIntersection">
                  <el-icon><Edit /></el-icon>
                  备用手动控制
                </el-button>
              </div>
            </div>
          </div>

          <!-- 车牌识别 -->
          <div class="panel plate-panel">
            <div class="panel-header">
              <div class="panel-title">
                <el-icon><Document /></el-icon>
                <span>最近车牌识别</span>
              </div>
              <el-tag size="small" type="info">{{ visiblePlates.length }} 条</el-tag>
            </div>
            <div class="plate-list" v-if="visiblePlates.length > 0">
              <div v-for="(plate, idx) in visiblePlates.slice(0, 6)" :key="idx" class="plate-item">
                <!-- 左侧：车牌文字 + 元数据 -->
                <div class="plate-body">
                  <div class="plate-main">
                    <span class="plate-number">{{ plate.plate_number || '--' }}</span>
                    <el-tag size="small" type="success">{{ plate.plate_color || '' }}</el-tag>
                  </div>
                  <div class="plate-meta">
                    <span>{{ plate.vehicle_type || '' }}</span>
                    <span v-if="plate.speed !== null && plate.speed !== undefined">{{ plate.speed }} km/h</span>
                    <span v-if="plate.direction">{{ plate.direction }}</span>
                  </div>
                  <div class="plate-time">{{ formatPlateTime(plate.capture_time) }}</div>
                </div>
                <div class="plate-thumbs">
                <div class="plate-thumb-wrap">
                  <el-image
                    v-if="plate.vehicle_image_url || plate.image_url"
                    :src="resolvePlateImageUrl(plate.vehicle_image_url || plate.image_url)"
                    :preview-src-list="[resolvePlateImageUrl(plate.vehicle_image_url || plate.image_url)]"
                    :preview-teleported="true"
                    fit="cover"
                    class="plate-thumb"
                    loading="lazy"
                    hide-on-click-modal
                  >
                    <template #error>
                      <div class="plate-thumb-error">
                        <el-icon><Picture /></el-icon>
                      </div>
                    </template>
                  </el-image>
                  <div v-else class="plate-thumb-empty" :title="'该车牌未上传抓拍图'">
                    <el-icon :size="16" color="#C0C4CC"><Picture /></el-icon>
                  </div>
                </div>
                <div class="plate-thumb-wrap" v-if="plate.plate_image_url">
                  <el-image
                    :src="resolvePlateImageUrl(plate.plate_image_url)"
                    :preview-src-list="[resolvePlateImageUrl(plate.plate_image_url)]"
                    :preview-teleported="true"
                    fit="cover"
                    class="plate-thumb"
                    loading="lazy"
                    hide-on-click-modal
                  />
                </div>
                </div>
              </div>
            </div>
            <div class="plate-empty" v-else>
              <el-icon :size="24" color="#909399"><Timer /></el-icon>
              <span>暂无最近车牌</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 中间：实时数据 -->
      <div class="grid-center">
        <!-- 实时感知数据 -->
        <div class="panel data-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><DataAnalysis /></el-icon>
              <span>实时感知数据</span>
            </div>
          </div>
          <div class="data-grid">
            <div class="data-card primary">
              <div class="data-icon">
                <el-icon><Van /></el-icon>
              </div>
              <div class="data-content">
                <div class="data-value">{{ trafficData.vehicleCount }}</div>
                <div class="data-label">当前车辆数</div>
              </div>
              <div class="data-trend" :class="trafficData.vehicleTrend >= 0 ? 'up' : 'down'">
                <el-icon><component :is="trafficData.vehicleTrend >= 0 ? 'Top' : 'Bottom'" /></el-icon>
                {{ trafficData.vehicleTrend >= 0 ? '+' : '' }}{{ trafficData.vehicleTrend }}
              </div>
            </div>

            <div class="data-card">
              <div class="data-icon">
                <el-icon><Odometer /></el-icon>
              </div>
              <div class="data-content">
                <div class="data-value">{{ trafficData.avgSpeed }}</div>
                <div class="data-label">平均车速 (km/h)</div>
              </div>
              <div class="data-trend" :class="trafficData.speedTrend > 0 ? 'up' : 'down'">
                <el-icon><component :is="trafficData.speedTrend > 0 ? 'Top' : 'Bottom'" /></el-icon>
                {{ trafficData.speedTrend > 0 ? '+' : '' }}{{ trafficData.speedTrend }}
              </div>
            </div>

            <div class="data-card">
              <div class="data-icon" :class="getCongestionClass(trafficData.congestionIndex)">
                <el-icon><Warning /></el-icon>
              </div>
              <div class="data-content">
                <div class="data-value">{{ Number(trafficData.congestionIndex).toFixed(2) }}</div>
                <div class="data-label">拥堵指数</div>
              </div>
              <div class="data-status" :class="getCongestionClass(trafficData.congestionIndex)">
                {{ getCongestionText(trafficData.congestionIndex) }}
              </div>
            </div>
          </div>
          <div v-if="roadMetricRows.length" class="road-metrics">
            <div v-for="road in roadMetricRows" :key="road.roadId" class="road-metric-row">
              <span class="road-metric-name">道路{{ road.streamId + 1 }}</span>
              <span>{{ road.totalCount }}辆</span>
              <span>{{ road.avgSpeed }}km/h</span>
              <span>{{ road.direction }}</span>
              <span>{{ road.lanes }}</span>
            </div>
          </div>
        </div>

        <!-- 系统状态 -->
        <div class="panel status-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><Monitor /></el-icon>
              <span>系统状态</span>
            </div>
            <div class="panel-header-actions">
              <el-button
                type="warning"
                size="small"
                :icon="Tools"
                :disabled="!opsTargetDeviceId"
                @click="opsDialogOpen = true"
              >
                运维
              </el-button>
              <el-button
                type="primary"
                size="small"
                :icon="Switch"
                :disabled="!selectedIntersection"
                @click="openSignalDialog"
              >
                下发信号灯命令
              </el-button>
            </div>
          </div>
          <div class="status-list">
            <div v-for="sys in systemStatus" :key="sys.id" class="status-item" :class="'status-' + sys.status">
              <div class="status-icon">
                <el-icon :size="20"><component :is="sys.icon" /></el-icon>
              </div>
              <div class="status-info">
                <div class="status-name">{{ sys.name }}</div>
                <div class="status-value">{{ sys.value }}</div>
              </div>
              <div class="status-indicator">
                <span class="indicator-dot" :class="sys.status"></span>
              </div>
            </div>
          </div>
        </div>

        <!-- 缓存窗口 -->
        <div class="panel buffer-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><Timer /></el-icon>
              <span>5分钟数据窗口</span>
            </div>
            <el-tag size="small" :type="bufferStats.hasBuffer ? 'success' : 'warning'">
              {{ bufferStats.hasBuffer ? '采集中' : '本地窗口' }}
            </el-tag>
          </div>
          <div class="buffer-content">
            <div class="buffer-ring">
              <svg viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="40" fill="none" stroke="#e4e7ed" stroke-width="6"/>
                <circle 
                  cx="50" cy="50" r="40" fill="none" 
                  stroke="#409EFF" stroke-width="6"
                  stroke-linecap="round"
                  :stroke-dasharray="251"
                  :stroke-dashoffset="251 * (1 - bufferStats.progress / 100)"
                  transform="rotate(-90 50 50)"
                />
              </svg>
              <div class="ring-center">
                <div class="ring-value">{{ bufferStats.remainingSeconds }}</div>
                <div class="ring-label">秒</div>
              </div>
            </div>
            <div class="buffer-info">
              <div class="info-row">
                <span class="info-label">窗口时段</span>
                <span class="info-value">{{ bufferStats.windowStart }} - {{ bufferStats.windowEnd }}</span>
              </div>
              <div class="info-row">
                <span class="info-label">进度</span>
                <el-progress :percentage="bufferStats.progress" :stroke-width="6" :show-text="false" class="buffer-progress"/>
                <span class="info-value">{{ bufferStats.progress.toFixed(0) }}%</span>
              </div>
              <div class="info-row highlight">
                <span class="info-label">数据条数</span>
                <span class="info-value">{{ bufferStats.dataCount }}</span>
              </div>
              <div class="info-row highlight">
                <span class="info-label">累计车辆</span>
                <span class="info-value">{{ bufferStats.totalVehicles }}</span>
              </div>
              <div class="info-row">
                <el-button size="small" type="primary" link @click="loadQueueEntries" :loading="loading">
                  查看上传条目
                </el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 事故检测（真实事件和现场图片） -->
        <div class="panel incident-panel-expanded">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><Warning /></el-icon>
              <span>事故检测</span>
            </div>
            <div class="panel-actions">
              <el-tag size="small" :type="incidents.length > 0 ? 'danger' : 'success'">
                {{ visibleIncidents.length }} 个
              </el-tag>
              <el-button
                size="small"
                type="info"
                plain
                :loading="demoLoading"
                @click="triggerDemoIncidentDetection"
              >
                备用检测
              </el-button>
            </div>
          </div>

          <div class="incident-expanded-body" v-if="visibleIncidents.length > 0">
            <div v-for="inc in visibleIncidents" :key="inc.id" class="incident-card">
              <div class="incident-card-header">
                <div class="incident-card-title">
                  <el-tag size="small" :type="getIncidentSeverityType(inc.severity)" effect="dark">
                    {{ getIncidentTypeLabel(inc.incident_type || inc.type) }}
                  </el-tag>
                  <span class="incident-time">{{ formatIncidentTime(inc.start_time) }}</span>
                </div>
                <div class="incident-card-status">
                  <el-tag size="small" :type="inc.status === 'resolved' ? 'success' : 'danger'">
                    {{ getIncidentStatusLabel(inc.status) }}
                  </el-tag>
                </div>
              </div>

              <div class="incident-card-content">
                <div class="incident-thumb" v-if="incidentImages[inc.id] && incidentImages[inc.id].length > 0">
                  <el-image
                    :src="incidentImages[inc.id][0].file_url"
                    :preview-src-list="incidentImages[inc.id].map(i => i.file_url)"
                    fit="cover"
                    :hide-on-click-modal="true"
                    :preview-teleported="true"
                    class="incident-image"
                  >
                    <template #error>
                      <div class="image-error">
                        <el-icon><Picture /></el-icon>
                        <span>图片加载失败</span>
                      </div>
                    </template>
                  </el-image>
                  <div class="incident-image-count" v-if="incidentImages[inc.id].length > 1">
                    共 {{ incidentImages[inc.id].length }} 张
                  </div>
                </div>
                <div class="incident-thumb-placeholder" v-else>
                  <el-icon :size="32" color="#c0c4cc"><Picture /></el-icon>
                  <span>暂无抓拍图片</span>
                </div>

                <div class="incident-meta">
                  <div class="meta-row">
                    <span class="meta-label">路口</span>
                    <span class="meta-value">{{ inc.intersection_id }}</span>
                  </div>
                  <div class="meta-row" v-if="inc.road_id">
                    <span class="meta-label">道路</span>
                    <span class="meta-value">{{ inc.road_id }}</span>
                  </div>
                  <div class="meta-row" v-if="inc.severity">
                    <span class="meta-label">严重程度</span>
                    <span class="meta-value">{{ getIncidentSeverityLabel(inc.severity) }}</span>
                  </div>
                  <div class="meta-row" v-if="inc.description">
                    <span class="meta-label">描述</span>
                    <span class="meta-value">{{ inc.description }}</span>
                  </div>
                  <div class="meta-row" v-if="inc.source">
                    <span class="meta-label">来源</span>
                    <span class="meta-value">{{ inc.source }}</span>
                  </div>
                </div>
              </div>

              <div class="incident-card-actions">
                <el-button size="small" type="primary" plain :loading="inc._resolving"
                           :disabled="inc.status === 'resolved'" @click="resolveIncident(inc)">
                  标记已处理
                </el-button>
              </div>
            </div>
          </div>

          <div class="incident-empty-large" v-else>
            <el-icon :size="40" color="#67C23A"><CircleCheck /></el-icon>
            <p>暂无活跃事故</p>
            <span>摄像头检测到事故后将在此自动显示现场证据</span>
          </div>
        </div>
      </div>

      <!-- 右侧：控制和AI -->
      <div class="grid-right">
        <!-- AI分析 -->
        <div class="panel ai-panel">
          <div class="panel-header">
            <div class="panel-title">
              <el-icon><MagicStick /></el-icon>
              <span>AI 实时分析</span>
            </div>
            <el-tag size="small" :type="aiAnalysis.status === 'analyzing' ? 'warning' : 'success'">
              {{ aiAnalysis.status === 'analyzing' ? '分析中' : '就绪' }}
            </el-tag>
          </div>
          <div class="ai-content">
            <div class="ai-metrics">
              <div class="ai-metric">
                <span class="metric-label">车流量</span>
                <span class="metric-value">{{ aiAnalysis.vehicleCount || trafficData.vehicleCount }}</span>
              </div>
              <div class="ai-metric">
                <span class="metric-label">拥堵等级</span>
                <span class="metric-value" :class="getCongestionClass(aiAnalysis.congestionLevel || trafficData.congestionIndex)">
                  {{ aiAnalysis.congestionText || getCongestionText(trafficData.congestionIndex) }}
                </span>
              </div>
              <div class="ai-metric">
                <span class="metric-label">异常检测</span>
                <span class="metric-value">{{ aiAnalysis.anomaly || '无' }}</span>
              </div>
            </div>
            <div class="ai-insights" v-if="aiAnalysis.insights && aiAnalysis.insights.length">
              <div class="insights-title">
                <el-icon><ReadingLamp /></el-icon>
                AI洞察
              </div>
              <div class="insights-list">
                <div v-for="(insight, idx) in aiAnalysis.insights.slice(0, 2)" :key="idx" class="insight-item">
                  {{ insight }}
                </div>
              </div>
            </div>
            <div class="ai-empty" v-else-if="!aiLoading">
              <span>点击按钮获取AI分析</span>
            </div>
            <div class="ai-loading" v-if="aiLoading">
              <el-skeleton :rows="2" animated />
            </div>
            <div class="ai-actions">
              <el-button type="primary" size="small" @click="runAIAnalysis" :loading="aiLoading">
                <el-icon><Refresh /></el-icon>
                {{ aiLoading ? '分析中' : 'AI分析' }}
              </el-button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部：事件日志 -->
    <div class="panel log-panel">
      <div class="panel-header">
        <div class="panel-title">
          <el-icon><Timer /></el-icon>
          <span>实时事件日志</span>
        </div>
        <el-tag size="small" type="info">{{ eventLogs.length }} 条</el-tag>
      </div>
      <div class="log-list" ref="eventLogRef">
        <div v-for="(log, index) in eventLogs" :key="index" class="log-item" :class="'log-' + log.type">
          <span class="log-time">{{ log.time }}</span>
          <span class="log-icon">
            <el-icon><component :is="getLogIcon(log.type)" /></el-icon>
          </span>
          <span class="log-content">{{ log.message }}</span>
        </div>
        <div v-if="eventLogs.length === 0" class="log-empty">
          暂无事件记录
        </div>
      </div>
    </div>

    <!-- 备用手动控制对话框 -->
    <el-dialog v-model="controlDialogVisible" title="备用信号灯控制" width="420px">
      <el-form :model="controlForm" label-width="80px">
        <el-form-item label="信号方向">
          <el-select v-model.number="controlForm.direction">
            <el-option v-for="(label, idx) in SIGNAL_DIRECTION_LABELS"
              :key="idx" :label="`${label} (${idx})`" :value="idx" />
          </el-select>
        </el-form-item>
        <el-form-item label="信号动作">
          <el-select v-model.number="controlForm.action" placeholder="选择动作">
            <el-option v-for="(label, value) in ADJUST_SIGNAL_OPTIONS"
              :key="value" :label="`${value} · ${label}`" :value="Number(value)" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="controlForm.priority" :min="1" :max="10" />
        </el-form-item>
        <el-form-item label="持续时间">
          <el-input-number v-model="controlForm.duration" :min="10" :max="3600" :step="10" />
          <span style="margin-left: 10px;">秒</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="controlDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitControl">确认下发</el-button>
      </template>
    </el-dialog>

    <!-- 上传条目对话框 -->
    <el-dialog v-model="showQueueEntries" title="5分钟窗口上传条目" width="520px">
      <div class="queue-drawer">
        <div class="queue-meta">
          <span>设备：{{ bufferStats.device_id || '--' }}</span>
          <span>共 {{ queueEntries.length }} 条</span>
        </div>
        <div class="queue-list" v-if="queueEntries.length > 0">
          <div v-for="entry in queueEntries" :key="entry.sequence" class="queue-item">
            <div class="queue-item-header">
              <span class="queue-item-title">#{{ entry.sequence }} {{ entry.intersection_id }}</span>
              <span class="queue-item-time">{{ formatTime(entry.timestamp) }}</span>
            </div>
            <div class="queue-item-body">
              <div v-if="entry.data?.detection_data">
                车辆数：{{ entry.data.detection_data.total_count ?? 0 }}，
                车速：{{ entry.data.detection_data.avg_speed ?? '-' }} km/h，
                拥堵：{{ ((entry.data.detection_data.congestion_level ?? 0) * 100).toFixed(0) }}%
              </div>
              <div v-else>无检测数据</div>
            </div>
          </div>
        </div>
        <div class="queue-empty" v-else>
          <span>暂无上传条目</span>
        </div>
      </div>
    </el-dialog>

    <!-- 运维弹窗 -->
    <DeviceOpsDialog
      v-model="opsDialogOpen"
      :device-id="opsTargetDeviceId"
      :device-name="opsTargetDeviceName"
    />

    <!-- 下发信号灯命令 -->
    <el-dialog
      v-model="signalDialogOpen"
      title="下发信号灯命令"
      width="520px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form :model="signalForm" label-width="100px">
        <el-form-item label="路口">
          <el-select v-model="signalForm.intersection_id" placeholder="选择路口" style="width: 100%;">
            <el-option
              v-for="item in intersections"
              :key="item.id"
              :label="getIntersectionDisplayName(item)"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="信号方向">
          <el-select v-model.number="signalForm.road_id" style="width: 100%;">
            <el-option
              v-for="(label, index) in SIGNAL_DIRECTION_NAMES"
              :key="index"
              :label="`${label} (${index})`"
              :value="index"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="信号动作">
          <el-select v-model.number="signalForm.adjust_signal" style="width: 100%;">
            <el-option
              v-for="(label, index) in ADJUST_SIGNAL_NAMES"
              :key="index"
              :label="`${label} (${index})`"
              :value="index"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="有效期(秒)">
          <el-input-number v-model="signalForm.valid_seconds" :min="30" :max="3600" style="width: 100%;" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="signalForm.priority" :min="1" :max="10" style="width: 100%;" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="signalForm.congestion_reason" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="signalDialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="signalSending" @click="handleSendSignal">下发</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, shallowRef, markRaw, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  VideoPlay, CircleCheck, Warning, Connection, Monitor,
  DataAnalysis, Cpu, Timer, Refresh, Check, Top, Bottom,
  Loading, Box, MagicStick, Van, Camera, Guide, Platform, Edit, CloseBold,
  ReadingLamp, Odometer, Document, List, Picture,
  Tools, Switch
} from '@element-plus/icons-vue'
import { agentQuery } from '@/api/agent'
import LiveStreamPlayer from '@/components/video/LiveStreamPlayer.vue'
import ForecastTrendChart from '@/components/Charts/ForecastTrendChart.vue'
import DeviceOpsDialog from '@/components/DeviceOpsDialog.vue'
import { getIntersections, getTrafficFlows, getFlowBufferStatus, getIntersectionBufferStatus, getTrafficForecast, getTrafficTimeline, getDeviceQueue, getRecentPlates } from '@/api/traffic'
import {
  getActiveIncidents,
  getSignalDecisions,
  getSignalCommands,
  getDeviceStatus,
  sendSignalCommand,
  getIncidentImages,
  SIGNAL_DIRECTION_LABELS as SIGNAL_DIRECTION_NAMES,
  ADJUST_SIGNAL_LABELS as ADJUST_SIGNAL_NAMES
} from '@/api/signal'
import { getIntersectionCameras, createDemoIncidentDetectionCommand, getDeviceList } from '@/api/device'
import api from '@/utils/api'
import { useRoute, useRouter } from 'vue-router'

// 路由（用于把路口/摄像头选中状态同步到 URL，刷新后保留）
const route = useRoute()
const router = useRouter()
const BM1684_INTERSECTION_ID = import.meta.env.VITE_BM1684_INTERSECTION_ID || 'I1776491680801'
const BM1684_CAMERA_ID = import.meta.env.VITE_BM1684_CAMERA_ID || 'BM1684_CAM0'
// 演示页允许选择的路口白名单（BM1684 演示路口 + 路口2）
const DEMO_INTERSECTION_IDS = [
  BM1684_INTERSECTION_ID,
  'I1772456921628'
]

const readSelectionFromQuery = () => {
  const q = route.query || {}
  return {
    intersection: typeof q.intersection === 'string' ? q.intersection : '',
    camera: typeof q.camera === 'string' ? q.camera : ''
  }
}

const writeSelectionToQuery = (nextIntersection, nextCamera) => {
  const query = { ...route.query }
  if (nextIntersection) query.intersection = nextIntersection
  else delete query.intersection
  if (nextCamera) query.camera = nextCamera
  else delete query.camera
  router.replace({ query }).catch(() => {})
}

// 路口数据
const intersections = ref([])
const selectedIntersection = ref('')
const cameras = ref([])
const selectedCamera = ref('')
const loading = ref(false)
const adviceLoading = ref(false)

// ============ 运维命令组件 ============
const opsDialogOpen = ref(false)
const signalDialogOpen = ref(false)
const signalSending = ref(false)
const opsDevices = ref([])
const signalForm = ref({
  intersection_id: '',
  road_id: 0,
  adjust_signal: 0,
  congestion_reason: '',
  priority: 5,
  valid_seconds: 300
})
// 路口绑定的第一个设备（路口→设备反查，不按 role 过滤）
const opsTargetDevice = computed(() => {
  if (!selectedIntersection.value) return null
  return opsDevices.value.find(d =>
    d.managed_intersections?.some(i => i.intersection_id === selectedIntersection.value)
  ) || null
})
const opsTargetDeviceId = computed(() => opsTargetDevice.value?.id || '')
const opsTargetDeviceName = computed(() => opsTargetDevice.value?.device_name || opsTargetDevice.value?.id || '')

const loadOpsDevices = async () => {
  try {
    const res = await api.get('/devices/list')
    opsDevices.value = res.devices || res || []
  } catch (e) {
    opsDevices.value = []
  }
}

const openSignalDialog = () => {
  signalForm.value = {
    intersection_id: selectedIntersection.value || '',
    road_id: 0,
    adjust_signal: 0,
    congestion_reason: '',
    priority: 5,
    valid_seconds: 300
  }
  signalDialogOpen.value = true
}

const handleSendSignal = async () => {
  if (!signalForm.value.intersection_id) {
    ElMessage.warning('请选择路口')
    return
  }
  signalSending.value = true
  try {
    const result = await sendSignalCommand({
      intersection_id: signalForm.value.intersection_id,
      road_id: signalForm.value.road_id,
      adjust_signal: signalForm.value.adjust_signal,
      congestion_reason: signalForm.value.congestion_reason || undefined,
      source: 'manual',
      priority: signalForm.value.priority,
      valid_seconds: signalForm.value.valid_seconds
    })
    if (result?.success === false || result?.sent_to_device === false) {
      ElMessage.error(result?.message || '信号发送失败：未找到活跃设备')
    } else {
      ElMessage.success('信号发送成功')
      const commandId = result?.command_id ? result.command_id.slice(0, 8) : 'unknown'
      addEventLog('control', `手动命令已入队: ${getSignalActionLabel(signalForm.value.adjust_signal)} · ${commandId}`)
      signalDialogOpen.value = false
      await loadIntersectionData()
    }
  } catch (e) {
    ElMessage.error('信号发送失败：' + (e?.message || '网络错误'))
  } finally {
    signalSending.value = false
  }
}

// 路口切换时重新拉设备列表
watch(() => selectedIntersection.value, () => {
  loadOpsDevices()
})

// AI分析状态
const aiLoading = ref(false)
const aiAnalysis = ref({
  status: 'idle',
  vehicleCount: 0,
  congestionLevel: 0,
  congestionText: '正常',
  anomaly: '无',
  insights: []
})

// 视频相关
const canvasRef = ref(null)
const currentStreamUrl = ref('')
const currentPlayback = ref(null)
const playerRef = ref(null)
const videoPlaceholderText = ref('请先选择路口和摄像头')
const videoLoading = ref(false)
const isTestStream = ref(false)

// 当前时间
const currentTime = ref('')
let timeInterval = null

// 系统状态 - 初始值，会从后端更新
const systemStatus = ref([
  { id: 1, name: '边缘设备', value: '加载中', status: 'offline', icon: markRaw(Camera) },
  { id: 2, name: '云端平台', value: '加载中', status: 'offline', icon: markRaw(Platform) },
  { id: 3, name: 'STM32控制', value: '加载中', status: 'offline', icon: markRaw(Guide) }
])

const isSystemOnline = computed(() => {
  return systemStatus.value.every(s => s.status === 'online' || s.status === 'active')
})

const getIntersectionDisplayName = (intersection) =>
  intersection?.id === BM1684_INTERSECTION_ID ? 'BM1684演示路口' : (intersection?.name || '')

const isBm1684Camera = (camera) => {
  const id = String(camera?.id || '').toUpperCase()
  const name = String(camera?.name || '').toUpperCase()
  return id.startsWith('BM1684_') || name.includes('BM1684')
}

const getCameraDisplayName = (camera) => {
  if (!camera) return ''
  if (camera.id === BM1684_CAMERA_ID) return 'BM1684主摄像头 · AI实时检测'
  if (String(camera.id || '').toUpperCase().includes('CAM1')) return 'BM1684副摄像头 · AI实时检测'
  return `BM1684摄像头 · ${camera.name || camera.id}`
}

const getCameraStatusLabel = (status) => ({
  online: '在线',
  offline: '离线',
  error: '故障'
}[status] || '未知')

const selectedIntersectionName = computed(() => {
  const found = intersections.value.find(i => i.id === selectedIntersection.value)
  return getIntersectionDisplayName(found)
})

const selectedCameraName = computed(() => {
  const found = cameras.value.find(c => c.id === selectedCamera.value)
  return getCameraDisplayName(found)
})

const isSelectedCameraOnline = computed(() => {
  const found = cameras.value.find(c => c.id === selectedCamera.value)
  return found?.status === 'online'
})

// 事故告警
const incidentAlert = ref(null)

// 感知数据 - 初始化为0，不使用假数据
const trafficData = reactive({
  vehicleCount: 0,
  vehicleTrend: 0,
  avgSpeed: 0,
  speedTrend: 0,
  congestionIndex: 0,
  perRoad: {}
})

const roadMetricRows = computed(() => Object.entries(trafficData.perRoad || {}).map(([roadId, data]) => {
  const directions = Object.entries(data.direction_counts || {}).sort((a, b) => b[1] - a[1])
  const lanes = Object.entries(data.lane_counts || {}).map(([lane, count]) => `${lane}:${count}`).join(' ')
  return {
    roadId,
    streamId: Number(data.stream_id || 0),
    totalCount: Number(data.total_count || 0),
    avgSpeed: Number(data.avg_speed || 0).toFixed(1),
    direction: directions[0]?.[0] || '方向待确认',
    lanes: lanes || '车道待确认'
  }
}))

// 车流量预测
const historicalData = ref([])
const predictionsData = ref([])
const currentFlowValue = ref(0)
const predictedFlowValue = ref(0)

// 云端建议相关的反应式状态
const currentAdvice = ref(null)        // 当前展示中的建议
const pendingAdvice = ref(null)        // 等待中的建议（拥堵升级时会被覆盖）
const adviceHistory = ref([])          // 最近已处理过的建议，避免重复展示同一条
const lastAdviceFlowSignature = ref('') // 上一条建议的"主要拥堵车流指纹"
const lastQueuedReason = ref('')        // 上一次排队时打的日志，避免重复刷屏

const ADVICE_OVERRIDE_FLOW_GAP = 5       // 拥堵车流绝对增量 >= 5 时覆盖旧建议
const ADVICE_OVERRIDE_LEVEL_GAP = 0.15    // 拥堵指数相对增幅 >= 0.15 时覆盖旧建议

// 判断新建议是否应该替换当前正在展示的旧建议（拥堵升级时）
const shouldOverrideAdvice = (newDecision) => {
  if (!currentAdvice.value) return false
  if (currentAdvice.value._dismissed) return false
  // 同一份决策信息不要反复覆盖
  const newSig = `${newDecision.adjust_signal ?? '-'}_${newDecision.road_id ?? '-'}_${Math.round((newDecision.confidence ?? 0.85) * 100)}`
  if (newSig === lastAdviceFlowSignature.value) return false

  const congestion = Number(trafficData.congestionIndex || 0)
  const prevCongestion = Number(currentAdvice.value.congestionAtCreate ?? 0)
  const congestionUp = (congestion - prevCongestion) >= ADVICE_OVERRIDE_LEVEL_GAP
  const vehicleUp = (trafficData.vehicleCount - (currentAdvice.value.vehicleCountAtCreate || 0)) >= ADVICE_OVERRIDE_FLOW_GAP
  return congestionUp || vehicleUp
}

// 将新的 decision 转成 currentAdvice 可展示对象
const buildAdviceFromDecision = (decision) => {
  const signalText = decision.adjust_signal === 1 ? '延长绿灯' : '缩短绿灯'
  return {
    time: currentTime.value,
    confidence: decision.confidence || 0.85,
    title: `建议${signalText}`,
    description: decision.reason || `基于当前车流密度 ${Number(trafficData.congestionIndex || 0).toFixed(2)}`,
    decision,
    congestionAtCreate: trafficData.congestionIndex || 0,
    vehicleCountAtCreate: trafficData.vehicleCount || 0
  }
}

// 主动触发一次建议生成（按钮调用）
const triggerCloudAdvice = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }
  adviceLoading.value = true
  try {
    const res = await getSignalDecisions(selectedIntersection.value)
    const decisions = res?.data?.decisions || res?.decisions || res?.data || res
    if (!decisions || decisions.length === 0) {
      ElMessage.info('云端暂无信号建议')
      return
    }
    const decision = decisions[0]
    if (decision.adjust_signal === undefined) {
      ElMessage.info('云端建议数据不完整')
      return
    }
    applyNewAdvice(decision, { force: true })
    addEventLog('advice', `手动触发建议: ${decision.reason || '优化配时'}`)
  } catch (err) {
    console.error('触发建议失败:', err)
    ElMessage.error('云端建议获取失败')
  } finally {
    adviceLoading.value = false
  }
}

// 统一应用一个新 decision 到当前建议面板（替换 / 排队 / 合并）
const applyNewAdvice = (decision, { force = false } = {}) => {
  if (!decision) return
  if (force) {
    // 来自用户主动触发 / 拥堵升级 - 直接替换
    const sig = `${decision.adjust_signal ?? '-'}_${decision.road_id ?? '-'}_${Math.round((decision.confidence ?? 0.85) * 100)}`
    lastAdviceFlowSignature.value = sig
    currentAdvice.value = buildAdviceFromDecision(decision)
    pendingAdvice.value = null
    return
  }
  // 自动轮询到来
  if (!currentAdvice.value) {
    currentAdvice.value = buildAdviceFromDecision(decision)
    return
  }
  if (shouldOverrideAdvice(decision)) {
    currentAdvice.value = buildAdviceFromDecision(decision)
    pendingAdvice.value = null
    addEventLog('advice', '拥堵升级，覆盖旧建议')
    return
  }
  // 暂时不重要，先排队，等用户处理完当前的再看
  pendingAdvice.value = buildAdviceFromDecision(decision)
}

const adoptPendingAdvice = () => {
  if (!pendingAdvice.value) return
  currentAdvice.value = pendingAdvice.value
  pendingAdvice.value = null
  lastQueuedReason.value = ''
}

const clearPendingAdvice = () => {
  pendingAdvice.value = null
  lastQueuedReason.value = ''
}

// 当拥堵指数在轮询外突变（前端业务场景），马上让建议跟上
const overrideCount = ref(0)              // 拥堵升级覆盖次数，给 UI 一个角标
const lastCongestionStamp = ref(0)
const lastCongestionIndex = ref(0)

watch(() => trafficData.congestionIndex, (newVal, oldVal) => {
  if (newVal === oldVal) return
  const jumped = Math.abs(newVal - oldVal) >= 0.2   // 单次跳变 >= 0.2 视为紧急事件
  lastCongestionStamp.value = Date.now()
  lastCongestionIndex.value = newVal
  if (jumped) {
    // 不阻塞等下一个自动刷新周期，立刻取一次决策
    fetchFreshAdviceNow('拥堵指数突变')
  }
})

watch(() => trafficData.vehicleCount, (newVal, oldVal) => {
  if (newVal - (oldVal || 0) >= 10) {
    fetchFreshAdviceNow('车流短时上涨')
  }
})

// 主动拉取一次最新建议，不依赖 setTimeout 刷新
const fetchFreshAdviceNow = async (reason) => {
  if (!selectedIntersection.value) return
  try {
    const res = await getSignalDecisions(selectedIntersection.value)
    const list = res?.data?.decisions || res?.decisions || res?.data || res
    if (Array.isArray(list) && list.length > 0) {
      const decision = list[0]
      if (decision?.adjust_signal !== undefined) {
        // 拥堵升级流程：记一次覆盖，再走统一入口
        if (shouldOverrideAdvice(decision)) overrideCount.value += 1
        applyNewAdvice(decision, { force: false })
        addEventLog('advice', `${reason} → 实时更新建议`)
        adviceLoading.value = false
      }
    }
  } catch (e) {
    // 静默失败，等下个自动刷新周期
  }
}

// 页面只展示设备上报的实际命令状态。
const demoSession = reactive({
  active: false,
  id: '',
  startedAt: 0
})
const demoClock = ref(Date.now())
const playbackState = ref('idle')
const latestFlowEventAt = ref(0)
const lastSuccessfulRefreshAt = ref(0)
const lastRefreshError = ref('')

const entityTimestamp = (entity, fields) => {
  for (const field of fields) {
    const value = entity?.[field]
    if (!value) continue
    const parsed = new Date(value).getTime()
    if (Number.isFinite(parsed)) return parsed
  }
  return 0
}

const isInDemoSession = (entity, fields) => {
  if (!demoSession.active) return true
  const timestamp = entityTimestamp(entity, fields)
  return timestamp >= demoSession.startedAt - 1000
}

const resolveSignalCommandId = (command) => {
  const direct = String(command?.command_id || '').trim()
  if (direct) return direct
  const commandType = String(command?.command_type || '')
  const match = commandType.match(/^edge_([a-f0-9]{16})_/i)
  return match?.[1] || String(command?.id || '')
}

const signalCommands = ref([])
const visibleSignalCommands = computed(() => signalCommands.value.filter(command =>
  isInDemoSession(command, ['executed_at', 'sent_at', 'created_at'])
))
const latestSignalCommand = computed(() => visibleSignalCommands.value[0] || null)

// 事件日志
const eventLogs = ref([])
const eventLogRef = ref(null)
const lastFlowLogSignature = ref('')
const lastIncidentLogSignature = ref('')
const lastPlateLogSignature = ref('')
const lastSignalLogSignature = ref('')

// 事故列表
const incidents = ref([])
const incidentImages = reactive({})
const demoLoading = ref(false)

const INCIDENT_TYPE_LABELS = {
  accident: '交通事故',
  breakdown: '车辆故障',
  hazard: '道路障碍',
  weather: '天气事件',
  emergency: '紧急事件',
  congestion: '交通拥堵',
  unknown: '异常事件'
}
const INCIDENT_STATUS_LABELS = {
  active: '活跃',
  acknowledged: '已确认',
  resolving: '处理中',
  resolved: '已解决',
  false_alarm: '误报'
}
const INCIDENT_SEVERITY_LABELS = {
  critical: '紧急',
  high: '高',
  medium: '中',
  low: '低'
}
const INCIDENT_SEVERITY_TYPES = {
  critical: 'danger',
  high: 'danger',
  medium: 'warning',
  low: 'info'
}

const getIncidentTypeLabel = (type) => INCIDENT_TYPE_LABELS[type] || type || '异常事件'
const getIncidentStatusLabel = (s) => INCIDENT_STATUS_LABELS[s] || s || '活跃'
const getIncidentSeverityLabel = (s) => INCIDENT_SEVERITY_LABELS[s] || s || '-'
const getIncidentSeverityType = (s) => INCIDENT_SEVERITY_TYPES[s] || 'warning'

const formatIncidentTime = (t) => {
  if (!t) return ''
  try {
    const d = new Date(t)
    return d.toLocaleString('zh-CN', { hour12: false })
  } catch {
    return String(t)
  }
}

const loadIncidentImages = async (incidentList) => {
  const targets = (incidentList || [])
    .slice(0, 5)
    .filter(inc => !Object.prototype.hasOwnProperty.call(incidentImages, inc.id))
  if (targets.length === 0) return
  await Promise.allSettled(
    targets.map(async (inc) => {
      try {
        const imgs = await getIncidentImages(inc.id)
        incidentImages[inc.id] = Array.isArray(imgs) ? imgs : []
      } catch (e) {
        incidentImages[inc.id] = []
      }
    })
  )
}

const resolveIncident = async (inc) => {
  inc._resolving = true
  try {
    await api.patch(`/incidents/${inc.id}/resolve`, { notes: '已在演示页面处理' })
    ElMessage.success('已标记为已处理')
    inc.status = 'resolved'
    addEventLog('execute', `事故 ${inc.id.slice(0, 8)} 已标记为已处理`)
  } catch (e) {
    ElMessage.error('处理失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    inc._resolving = false
  }
}

const triggerDemoIncidentDetection = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }
  demoLoading.value = true
  try {
    const deviceRes = await getDeviceList({ intersection_id: selectedIntersection.value, limit: 5 })
    const devices = deviceRes?.devices || deviceRes?.items || deviceRes || []
    const onlineDevice = devices.find(d => d.status === 'online') || devices[0]
    if (!onlineDevice) throw new Error('该路口下没有可用设备')
    await createDemoIncidentDetectionCommand(onlineDevice.id, {
      intersection_id: selectedIntersection.value,
      incident_type: 'accident',
      severity: 'high',
      capture_image: true,
      priority: 7,
      expired_seconds: 300
    })
    ElMessage.success('备用检测命令已下发')
    addEventLog('control', `备用事故检测命令已下发 → 设备 ${onlineDevice.id}`)
  } catch (e) {
    const msg = e.response?.data?.detail || e.message || '下发失败'
    ElMessage.error('备用检测命令下发失败: ' + msg)
  } finally {
    demoLoading.value = false
  }
}

// 缓存窗口状态
const bufferStats = ref({
  active: false,
  hasBuffer: false,
  progress: 0,
  remainingSeconds: 0,
  windowStart: '--:--',
  windowEnd: '--:--',
  dataCount: 0,
  totalVehicles: 0,
  sources: []
})

// 队列原始条目
const queueEntries = ref([])
const showQueueEntries = ref(false)

// 最近车牌
const plates = ref([])
const platesLoading = ref(false)

const visibleIncidents = computed(() => incidents.value.filter(incident =>
  isInDemoSession(incident, ['start_time', 'capture_time', 'created_at'])
))
const visiblePlates = computed(() => plates.value)
const sessionPlates = computed(() => plates.value.filter(plate =>
  isInDemoSession(plate, ['capture_time', 'created_at', 'timestamp'])
))

const demoElapsedSeconds = computed(() => demoSession.active
  ? Math.max(0, Math.floor((demoClock.value - demoSession.startedAt) / 1000))
  : 0)

const formatDuration = (seconds) => {
  const value = Math.max(0, Number(seconds) || 0)
  const minutes = Math.floor(value / 60)
  const rest = value % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
}

const demoBlockingIssues = computed(() => {
  const issues = []
  if (!selectedIntersection.value) issues.push('演示路口未选择')
  if (!selectedCamera.value) issues.push('摄像头未选择')
  else if (!isSelectedCameraOnline.value) issues.push('当前摄像头离线')
  systemStatus.value.forEach(item => {
    if (item.status !== 'online' && item.status !== 'active') {
      issues.push(`${item.name}${item.value ? `：${item.value}` : '离线'}`)
    }
  })
  if (lastRefreshError.value) issues.push(lastRefreshError.value)
  if (demoSession.active && lastSuccessfulRefreshAt.value
      && demoClock.value - lastSuccessfulRefreshAt.value > 15000) {
    issues.push('实时数据超过15秒未更新')
  }
  return [...new Set(issues)]
})

const demoSteps = computed(() => {
  const command = latestSignalCommand.value
  const commandStatus = String(command?.status || '')
  const perceptionDone = demoSession.active && (
    latestFlowEventAt.value >= demoSession.startedAt - 1000
    || playbackState.value === 'playing'
  )
  const decisionDone = demoSession.active && Boolean(
    command && (command.source === 'auto_edge' || command.control_mode === 'auto_edge')
  )
  const sentDone = decisionDone && ['pending', 'sent', 'waiting_serial', 'failed', 'acked', 'executed'].includes(commandStatus)
  const ackDone = decisionDone && ['acked', 'executed'].includes(commandStatus)
  const archiveDone = demoSession.active && Boolean(
    sessionPlates.value.length || visibleIncidents.value.length || command
  )
  const commandId = resolveSignalCommandId(command)
  const definitions = [
    {
      key: 'perception', name: '摄像头感知', done: perceptionDone,
      detail: perceptionDone ? `${trafficData.vehicleCount}辆 · ${getCongestionText(trafficData.congestionIndex)}` : '等待本轮实时数据'
    },
    {
      key: 'decision', name: 'BM1684决策', done: decisionDone,
      detail: decisionDone ? (command.congestion_reason || '已生成自动决策') : '等待拥堵连续确认'
    },
    {
      key: 'dispatch', name: '命令下发', done: sentDone,
      detail: sentDone ? `${getSignalActionLabel(command.adjust_signal)} · ${commandId.slice(0, 8)}` : '等待板端自动命令'
    },
    {
      key: 'ack', name: 'STM32 ACK', done: ackDone,
      detail: ackDone ? '实体执行已确认' : (commandStatus === 'waiting_serial' ? '等待STM32连接' : '等待执行回执')
    },
    {
      key: 'archive', name: '云端留档', done: archiveDone,
      detail: archiveDone
        ? `车牌${sessionPlates.value.length}条 · 事故${visibleIncidents.value.length}条 · 信号${visibleSignalCommands.value.length}条`
        : '等待本轮证据'
    }
  ]
  let previousDone = demoSession.active
  return definitions.map(item => {
    const state = item.done ? 'done' : (previousDone ? 'active' : 'waiting')
    previousDone = previousDone && item.done
    return { ...item, state }
  })
})

let lastWindowStart = ''

// 备用手动控制。正式演示使用板端自动闭环。
const controlDialogVisible = ref(false)
const controlForm = reactive({
  direction: 0,
  action: 0,
  priority: 8,
  duration: 60
})
const SIGNAL_DIRECTION_LABELS = ['东 (east)', '西 (west)', '南 (south)', '北 (north)']
const ADJUST_SIGNAL_OPTIONS = {
  0: '保持当前',
  1: '延长绿灯',
  2: '强制红灯',
  3: '强制绿灯',
  4: '强制黄灯',
  5: '黄闪',
  6: '全红清场',
  7: '关闭维护',
}

// 计算5分钟窗口
const calculateBufferWindow = () => {
  const now = new Date()
  const currentMinutes = now.getMinutes()
  const windowIndex = Math.floor(currentMinutes / 5)
  const windowStart = new Date(now)
  windowStart.setMinutes(windowIndex * 5, 0, 0)
  const windowEnd = new Date(windowStart)
  windowEnd.setMinutes(windowEnd.getMinutes() + 5)
  const elapsedMs = now.getTime() - windowStart.getTime()
  const progress = Math.min((elapsedMs / (5 * 60 * 1000)) * 100, 100)
  const remainingSeconds = Math.max(0, Math.floor((windowEnd.getTime() - now.getTime()) / 1000))
  return {
    active: true,
    progress,
    remainingSeconds,
    windowStart: windowStart.toTimeString().slice(0, 5),
    windowEnd: windowEnd.toTimeString().slice(0, 5)
  }
}

// 数据刷新使用串行定时任务，避免页面长时间开启后请求重叠。
let dataRefreshTimer = null
let dataRefreshStopped = true
let dataRefreshInFlight = false
let pendingDataRefresh = false

// 更新时间
const updateTime = () => {
  const now = new Date()
  demoClock.value = now.getTime()
  currentTime.value = now.toLocaleTimeString('zh-CN', { hour12: false })
}

// 清除播放状态
const clearPlayback = () => {
  // 切摄像头 / 切路口 / 卸载前，先同步销毁 WebRTC session，
  // 避免旧的 RTCPeerConnection / track 在 video 元素上残留导致第二次无法播放
  playerRef.value?.reset?.()
  currentStreamUrl.value = ''
  currentPlayback.value = null
  playbackState.value = 'idle'
}

// 把后端返回的 image_url (例如 http://localhost//api/v1/.../xxx.jpg)
// 规范化为当前 origin 的相对路径，避免浏览器拿绝对 URL 直接打 browser-localhost 而绕开 vite proxy。
// 命中规则：
//   1. URL 中抽取 /api/... 段
//   2. 段后拼到 window.location.origin
// 后端同时也会返回带 // 的 hostname 串（双斜杠），都已兼容。
const resolvePlateImageUrl = (rawUrl) => {
  if (!rawUrl) return ''
  const s = String(rawUrl).trim()
  // 优先取 /api/ 之后的全部（含开头的 /）
  const m = s.match(/^(?:https?:)?\/\/[^/]*(.+)$/)
  let path = m ? m[1] : s
  if (!path) return ''
  // 兼容 http://localhost//api/...
  if (path.startsWith('//')) path = path.slice(1)
  if (!path.startsWith('/')) path = '/' + path
  // 兜底：完全空（不应到这）
  if (path === '/') return ''
  return `${window.location.origin}${path}`
}

const resolveCameraStreamId = (camera) => {
  if (!camera) return ''
  const candidates = [camera.streamId, camera.stream_id, camera.video_source_stream_id, camera.custom_stream_id, camera.rtsp_stream_id]
  const resolved = candidates.find(value => typeof value === 'string' && value.trim())
  if (resolved?.trim()) return resolved.trim()
  if (camera.rtsp_url) {
    try {
      const url = new URL(camera.rtsp_url)
      const pathSegments = url.pathname.split('/').filter(Boolean)
      if (pathSegments.length > 0) return pathSegments[pathSegments.length - 1]
    } catch (_) {}
  }
  return `cam_${camera.id}`
}

const selectedCameraStreamIndex = () => {
  const camera = cameras.value.find(item => item.id === selectedCamera.value)
  const identity = `${camera?.id || ''} ${resolveCameraStreamId(camera)}`.toLowerCase()
  return identity.includes('cam1') || /(?:_|\/)1(?:_|$)/.test(identity) ? 1 : 0
}

const cameraMetrics = (perRoad) => {
  const streamIndex = selectedCameraStreamIndex()
  return Object.values(perRoad || {}).find(item => Number(item?.stream_id) === streamIndex)
}

const applyCameraScopedTraffic = (perRoad, fallback = {}) => {
  trafficData.perRoad = perRoad || {}
  const metrics = cameraMetrics(trafficData.perRoad)
  trafficData.vehicleCount = Number(metrics?.total_count ?? metrics?.count ?? fallback.count ?? 0)
  trafficData.avgSpeed = Number(metrics?.avg_speed ?? fallback.avgSpeed ?? 0)
  trafficData.congestionIndex = Number(
    metrics?.congestion_score ?? metrics?.congestion_level ?? fallback.congestion ?? 0
  )
}

watch(selectedCamera, () => {
  if (Object.keys(trafficData.perRoad || {}).length) {
    applyCameraScopedTraffic(trafficData.perRoad, {
      count: trafficData.vehicleCount,
      avgSpeed: trafficData.avgSpeed,
      congestion: trafficData.congestionIndex
    })
  }
})

const handlePlaybackStatusChange = ({ status, error, protocol }) => {
  if (status === 'connecting-webrtc' || status === 'fallback-hls') {
    playbackState.value = 'connecting'
    videoLoading.value = true
    return
  }
  if (status === 'playing-webrtc' || status === 'playing-hls') {
    playbackState.value = 'playing'
    videoLoading.value = false
    videoPlaceholderText.value = ''
    addEventLog('detection', `实时画面已连接 · ${protocol === 'hls' ? 'HLS' : 'WebRTC'}`)
    return
  }
  if (status === 'error') {
    playbackState.value = 'error'
    videoLoading.value = false
    currentStreamUrl.value = ''
    currentPlayback.value = null
    videoPlaceholderText.value = error || '视频流加载失败'
  }
}

const handlePlaybackError = (error) => {
  console.error('直播播放失败:', error)
  addEventLog('warning', `视频流加载失败: ${error?.message || '未知错误'}`)
}

const initHlsForCamera = async (camera) => {
  if (!camera.rtsp_url) return
  const streamId = resolveCameraStreamId(camera)
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(), 10000)
  try {
    videoLoading.value = true
    clearPlayback()
    videoPlaceholderText.value = '正在加载视频流...'
    const res = await fetch(`/api/v1/video/streams/${streamId}/playback?source_type=rtsp`, {
      signal: controller.signal
    })
    if (!res.ok) {
      videoPlaceholderText.value = '视频流加载失败'
      videoLoading.value = false
      return
    }
    const data = await res.json()
    const hasPlayableProtocol = data?.protocols?.webrtc?.enabled || data?.protocols?.hls?.enabled
    if (!hasPlayableProtocol) {
      videoPlaceholderText.value = '暂无可用视频流'
      videoLoading.value = false
      return
    }
    isTestStream.value = data.mode && data.mode.includes('测试')
    currentStreamUrl.value = data?.protocols?.webrtc?.url || data?.protocols?.hls?.url || ''
    currentPlayback.value = data
  } catch (error) {
    console.error('初始化视频流失败:', error)
    videoPlaceholderText.value = error?.name === 'AbortError' ? '视频流连接超时，请刷新重试' : '视频流加载异常'
    videoLoading.value = false
  } finally {
    window.clearTimeout(timeoutId)
  }
}

const getSignalDirectionLabel = (roadId) => {
  const label = SIGNAL_DIRECTION_NAMES[Number(roadId)]
  return label ? `${label}向` : '方向未标记'
}

const getSignalActionLabel = (action) =>
  ADJUST_SIGNAL_NAMES[Number(action)] || `动作${action}`

const getSignalSourceLabel = (source) => ({
  auto_edge: '板端自动',
  manual_override: '手动覆盖',
  manual: '云端手动',
  cloud_command: '云端命令'
}[source] || source || '来源未知')

const getSignalCommandStatusLabel = (status) => ({
  pending: '待执行',
  queued: '已入队',
  sent: '已发送',
  acked: '已接收',
  executed: '已完成',
  failed: '失败',
  expired: '已过期',
  cancelled: '已取消',
  waiting_serial: '等待STM32'
}[status] || status || '未知')

const getSignalCommandStatusType = (status) => ({
  executed: 'success',
  acked: 'success',
  queued: 'warning',
  sent: 'warning',
  pending: 'info',
  failed: 'danger',
  expired: 'info',
  cancelled: 'info',
  waiting_serial: 'warning'
}[status] || 'info')

const getCongestionClass = (index) => {
  const val = parseFloat(index)
  if (val < 0.4) return 'normal'
  if (val < 0.7) return 'warning'
  return 'danger'
}

const getCongestionIcon = (index) => {
  const val = parseFloat(index)
  if (val < 0.4) return 'Top'
  if (val < 0.7) return 'Bottom'
  return 'Bottom'
}

const getCongestionText = (index) => {
  const val = parseFloat(index)
  if (val < 0.4) return '畅通'
  if (val < 0.7) return '缓行'
  return '拥堵'
}

const getLogIcon = (type) => {
  const icons = {
    detection: Van, advice: MagicStick, control: Guide,
    execute: Check, warning: Warning, info: Monitor, error: CloseBold
  }
  return icons[type] || Monitor
}

const addEventLog = (type, message) => {
  eventLogs.value.unshift({ time: currentTime.value, type, message })
  if (eventLogs.value.length > 100) eventLogs.value.pop()
}

// 加载路口
const loadIntersections = async () => {
  try {
    const response = await getIntersections({ limit: 100 })
    const allIntersections = response?.items || response?.intersections || []
    // 按白名单过滤路口：仅保留 BM1684 演示路口和路口2
    intersections.value = DEMO_INTERSECTION_IDS
      .map(id => allIntersections.find(item => item.id === id))
      .filter(Boolean)

    if (intersections.value.length === 0) {
      selectedIntersection.value = ''
      cameras.value = []
      clearPlayback()
      videoPlaceholderText.value = '暂无路口数据'
      addEventLog('error', '未找到路口数据')
      return
    }

    const intersectionQuery = readSelectionFromQuery().intersection
    const persistedIntersection = intersections.value.find(item => item.id === intersectionQuery)
    const bm1684Intersection = intersections.value.find(item => item.id === BM1684_INTERSECTION_ID)
    selectedIntersection.value = persistedIntersection?.id
      || bm1684Intersection?.id
      || intersections.value[0].id
    await onIntersectionChange()
  } catch (error) {
    console.error('加载路口列表失败:', error)
    addEventLog('error', '加载路口列表失败')
  }
}

const onIntersectionChange = async () => {
  if (!selectedIntersection.value) return
  stopDataRefresh()
  const intersection = intersections.value.find(i => i.id === selectedIntersection.value)
  if (!intersection) return
  addEventLog('info', `切换至路口: ${intersection.name}`)

  // 用户主动切换路口时，把路口 id 同步到 URL；
  // 若切换前后路口没变（首次 mount 时 loadIntersections 触发的回放），跳过写入避免覆盖 URL 上的摄像头参数
  const persisted = readSelectionFromQuery()
  if (persisted.intersection !== selectedIntersection.value) {
    writeSelectionToQuery(selectedIntersection.value, '')
  }

  selectedCamera.value = ''
  cameras.value = []
  clearPlayback()
  videoPlaceholderText.value = '请先选择摄像头'

  try {
    const camResponse = await getIntersectionCameras(selectedIntersection.value)
    if (camResponse?.cameras) {
      // 不在前端过滤摄像头，直接展示该路口的全量摄像头
      cameras.value = camResponse.cameras
      if (cameras.value.length > 0) {
        videoPlaceholderText.value = '摄像头视频流已就绪'
        addEventLog('info', `已发现 ${cameras.value.length} 个摄像头`)

        const cameraQuery = readSelectionFromQuery().camera
        const persistedCamera = cameras.value.find(c => c.id === cameraQuery)
        const preferredCamera = persistedCamera
          || cameras.value.find(c => c.id === BM1684_CAMERA_ID)
          || cameras.value.find(c => c.status === 'online')
          || cameras.value[0]
        selectedCamera.value = preferredCamera.id
        prepareSelectedCamera()
        if (preferredCamera.status !== 'online') {
          videoPlaceholderText.value = 'BM1684摄像头当前离线'
        }
      } else {
        videoPlaceholderText.value = '该路口暂无摄像头'
      }
    }
  } catch (error) {
    console.error('加载摄像头列表失败:', error)
  }

  await loadIntersectionData()
  startDataRefresh()
}

const prepareSelectedCamera = () => {
  clearPlayback()
  if (!selectedCamera.value) {
    writeSelectionToQuery(selectedIntersection.value, '')
    videoPlaceholderText.value = '请选择BM1684摄像头'
    return
  }
  const camera = cameras.value.find(c => c.id === selectedCamera.value)
  if (!camera) return
  writeSelectionToQuery(selectedIntersection.value, selectedCamera.value)
  videoPlaceholderText.value = camera.status === 'online'
    ? 'BM1684检测流已就绪'
    : 'BM1684摄像头当前离线'
}

const startRealtimeDetection = async () => {
  if (!selectedCamera.value) {
    ElMessage.warning('BM1684摄像头未配置')
    return
  }
  if (!isSelectedCameraOnline.value) {
    ElMessage.warning('BM1684摄像头当前离线')
    return
  }
  addEventLog('info', '启动BM1684实时检测画面')
  await onCameraChange()
}

const beginDemoSession = async () => {
  if (!selectedCamera.value || !isSelectedCameraOnline.value) {
    ElMessage.warning('请先确认BM1684摄像头在线')
    return
  }
  const now = new Date()
  demoSession.active = true
  demoSession.startedAt = now.getTime()
  demoSession.id = `DEMO-${String(now.getHours()).padStart(2, '0')}${String(now.getMinutes()).padStart(2, '0')}${String(now.getSeconds()).padStart(2, '0')}`
  eventLogs.value = []
  lastFlowLogSignature.value = ''
  lastIncidentLogSignature.value = ''
  lastPlateLogSignature.value = ''
  lastSignalLogSignature.value = ''
  lastRefreshError.value = ''
  try {
    window.sessionStorage.setItem('trafficDemoSession', JSON.stringify(demoSession))
  } catch (_) {}
  addEventLog('info', `开始本轮真实闭环演示 · ${demoSession.id}`)
  await startRealtimeDetection()
  await loadIntersectionData()
}

const onCameraChange = async () => {
  if (!selectedCamera.value) {
    // 清空摄像头时也同步 URL
    if (readSelectionFromQuery().camera) {
      writeSelectionToQuery(selectedIntersection.value, '')
    }
    return
  }
  const camera = cameras.value.find(c => c.id === selectedCamera.value)
  if (!camera) return
  addEventLog('info', `选择摄像头: ${camera.name}`)

  // 同步摄像头到 URL，浏览器刷新后能恢复
  writeSelectionToQuery(selectedIntersection.value, selectedCamera.value)

  if (camera.status !== 'online') {
    clearPlayback()
    videoPlaceholderText.value = '摄像头当前离线'
    addEventLog('warning', `摄像头 ${camera.name} 当前离线`)
    return
  }

  if (camera.rtsp_url) {
    await initHlsForCamera(camera)
  } else {
    clearPlayback()
    videoPlaceholderText.value = '该摄像头暂无RTSP流地址'
    addEventLog('warning', `摄像头 ${camera.name} 暂无RTSP流地址`)
  }
}

// 加载路口数据
const loadIntersectionData = async () => {
  if (!selectedIntersection.value) return
  if (dataRefreshInFlight) {
    pendingDataRefresh = true
    return
  }
  const intersectionId = selectedIntersection.value
  dataRefreshInFlight = true
  loading.value = true
  try {
    const results = await Promise.allSettled([
      getTrafficFlows({ intersection_id: intersectionId, limit: 2, use_cache: false }),
      getActiveIncidents(intersectionId),
      getDeviceStatus(intersectionId),
      getSignalDecisions(intersectionId),
      getIntersectionBufferStatus(intersectionId),
      getTrafficTimeline(intersectionId, { pastHours: 2, futureHours: 2, maxPoints: 60, fillGaps: true, useCache: true }),
      bufferStats.value.device_id ? getDeviceQueue(bufferStats.value.device_id) : Promise.resolve(null),
      getRecentPlates({ intersection_id: intersectionId, minutes: 60, limit: 20 }),
      getSignalCommands(intersectionId, 0, 5)
    ])

    if (intersectionId !== selectedIntersection.value) return

    const trafficRes = results[0]
    const incidentsRes = results[1]
    const deviceRes = results[2]
    const decisionsRes = results[3]
    const bufferRes = results[4]
    const forecastRes = results[5]
    const queueRes = results[6]
    const platesRes = results[7]
    const signalCommandsRes = results[8]

    // 处理车流数据 - 真实数据，无模拟
    if (trafficRes?.status === 'fulfilled' && trafficRes.value) {
      const data = Array.isArray(trafficRes.value) ? trafficRes.value : []
      if (data.length > 0) {
        const latest = data[0]
        latestFlowEventAt.value = entityTimestamp(latest, ['timestamp', 'created_at'])
        applyCameraScopedTraffic(latest.detection_data?.per_road, {
          count: latest.detection_data?.total_count ?? latest.total_count ?? 0,
          avgSpeed: latest.detection_data?.avg_speed ?? latest.avg_speed ?? 0,
          congestion: latest.detection_data?.congestion_score
            ?? latest.congestion_score
            ?? latest.detection_data?.congestion_level
            ?? latest.congestion_level
            ?? 0
        })

        if (data.length >= 2) {
          const prev = data[1]
          const currFlow = cameraMetrics(latest.detection_data?.per_road)?.total_count
            ?? latest.detection_data?.total_count ?? latest.total_count ?? 0
          const prevFlow = cameraMetrics(prev.detection_data?.per_road)?.total_count
            ?? prev.detection_data?.total_count ?? prev.total_count ?? 0
          trafficData.vehicleTrend = currFlow - prevFlow
          const currSpeed = latest.detection_data?.avg_speed ?? latest.avg_speed ?? 0
          const prevSpeed = prev.detection_data?.avg_speed ?? prev.avg_speed ?? 0
          trafficData.speedTrend = Math.round(currSpeed - prevSpeed)
        }
        const flowSignature = `${latest.timestamp || latest.created_at || ''}:${trafficData.vehicleCount}:${trafficData.congestionIndex}`
        if ((!demoSession.active || latestFlowEventAt.value >= demoSession.startedAt - 1000)
            && flowSignature !== lastFlowLogSignature.value) {
          lastFlowLogSignature.value = flowSignature
          addEventLog('detection', `车流更新: ${trafficData.vehicleCount}辆，速度${trafficData.avgSpeed}km/h`)
        }
      }
    }

    // 处理事故
    if (incidentsRes?.status === 'fulfilled' && incidentsRes.value) {
      const data = Array.isArray(incidentsRes.value) ? incidentsRes.value : (incidentsRes.value.items || [])
      incidents.value = data
      const newestIncident = visibleIncidents.value[0]
      if (newestIncident) {
        incidentAlert.value = { type: getIncidentTypeLabel(newestIncident.incident_type) }
        const incidentSignature = `${newestIncident.id || ''}:${newestIncident.status || ''}`
        if (incidentSignature !== lastIncidentLogSignature.value) {
          lastIncidentLogSignature.value = incidentSignature
          addEventLog('warning', `事故检测: ${getIncidentTypeLabel(newestIncident.incident_type)}`)
        }
        await loadIncidentImages(visibleIncidents.value)
      } else {
        incidentAlert.value = null
      }
    }

    // 处理设备状态 - 使用后端真实数据
    if (deviceRes?.status === 'fulfilled' && deviceRes.value) {
      const status = deviceRes.value
      // 更新边缘设备状态
      if (status.edge_device !== undefined) {
        systemStatus.value[0].status = status.edge_device.online ? 'online' : 'offline'
        systemStatus.value[0].value = status.edge_device.online ? '在线' : '离线'
      }
      // 更新云端平台状态
      systemStatus.value[1].status = status.cloud_platform !== false ? 'online' : 'offline'
      systemStatus.value[1].value = status.cloud_platform !== false ? '正常' : '异常'
      const stm32 = status.stm32 || {}
      systemStatus.value[2].status = stm32.online ? 'online' : 'offline'
      systemStatus.value[2].value = stm32.confirmed
        ? 'ACK已确认'
        : (stm32.online ? '在线未确认' : '未连接')
    }

    // 处理信号决策
    if (decisionsRes?.status === 'fulfilled' && decisionsRes.value) {
      const decisions = decisionsRes.value.decisions || decisionsRes.value
      if (Array.isArray(decisions) && decisions.length > 0) {
        const decision = decisions[0]
        if (decision.adjust_signal !== undefined) {
          const signalText = decision.adjust_signal === 1 ? '延长绿灯' : '缩短绿灯'
          const hadAdvice = !!currentAdvice.value
          applyNewAdvice(decision, { force: false })
          if (!hadAdvice) {
            addEventLog('advice', `${signalText}: ${decision.reason || '优化配时'}`)
            lastQueuedReason.value = ''
          } else if (pendingAdvice.value) {
            const reasonKey = `${decision.adjust_signal}_${decision.road_id}_${decision.reason || ''}`
            if (lastQueuedReason.value !== reasonKey) {
              addEventLog('info', `新建议已排队: ${decision.reason || signalText}`)
              lastQueuedReason.value = reasonKey
            }
          }
          adviceLoading.value = false
        }
      }
    }

    // 处理缓存窗口 - 基于 HTTP 缓存系统
    const windowInfo = calculateBufferWindow()

    // 优先使用后端返回的 has_buffer 标记
    // has_buffer === true: CacheManager 中有该路口的实时缓存数据
    // has_buffer === false: 没有缓存，使用本地窗口 + 数据库数据
    let hasCacheBuffer = false
    if (bufferRes?.status === 'fulfilled' && bufferRes.value) {
      hasCacheBuffer = bufferRes.value.has_buffer !== false
    }

    if (hasCacheBuffer) {
      // 使用后端 CacheManager 返回的缓存数据
      const bufData = bufferRes.value
      bufferStats.value = {
        active: bufData.active !== false,
        hasBuffer: true,
        progress: bufData.progress ?? windowInfo.progress,
        remainingSeconds: bufData.remaining_seconds ?? windowInfo.remainingSeconds,
        windowStart: bufData.window_start || windowInfo.windowStart,
        windowEnd: bufData.window_end || windowInfo.windowEnd,
        dataCount: bufData.queue_size ?? 0,
        totalVehicles: bufData.total_count ?? 0,
        sources: bufData.data_sources || [],
        device_id: bufData.device_id || bufferStats.value.device_id
      }
      if (bufData.latest_timestamp) {
        applyCameraScopedTraffic(bufData.latest_per_road, {
          count: bufData.latest_total_count || 0,
          avgSpeed: bufData.latest_avg_speed || 0,
          congestion: bufData.latest_congestion_level || 0
        })
        currentFlowValue.value = Math.round(trafficData.vehicleCount)
      }
    } else {
      // 使用本地窗口 + 数据库数据
      // 基于最近的车流数据计算当前窗口的累计数据
      let windowDataCount = 0
      let windowVehicleCount = 0
      if (trafficRes?.status === 'fulfilled' && trafficRes.value) {
        const recentData = trafficRes.value
        recentData.forEach(item => {
          const itemTime = new Date(item.timestamp)
          const itemWindowStart = new Date(itemTime)
          itemWindowStart.setMinutes(Math.floor(itemWindowStart.getMinutes() / 5) * 5, 0, 0)
          const currentWindowStart = new Date(windowInfo.windowStart)
          currentWindowStart.setHours(new Date().getHours())
          if (itemWindowStart.getTime() === currentWindowStart.getTime()) {
            const detectionData = item.detection_data || {}
            windowDataCount++
            windowVehicleCount += detectionData.total_count || 0
          }
        })
      }

      bufferStats.value = {
        active: true,
        hasBuffer: false,
        progress: windowInfo.progress,
        remainingSeconds: windowInfo.remainingSeconds,
        windowStart: windowInfo.windowStart,
        windowEnd: windowInfo.windowEnd,
        dataCount: windowDataCount,
        totalVehicles: windowVehicleCount,
        sources: [],
        device_id: bufferStats.value.device_id
      }
    }

    if (queueRes?.status === 'fulfilled') {
      const queueData = queueRes.value || {}
      const entries = Array.isArray(queueData.entries) ? queueData.entries : []
      queueEntries.value = entries.slice(0, 50)
    } else if (showQueueEntries.value) {
      queueEntries.value = []
    }

    if (platesRes?.status === 'fulfilled') {
      plates.value = Array.isArray(platesRes.value?.plates) ? platesRes.value.plates : []
      const newestPlate = visiblePlates.value[0]
      if (newestPlate) {
        const plateSignature = `${newestPlate.id || ''}:${newestPlate.capture_time || newestPlate.created_at || ''}:${newestPlate.plate_number || ''}`
        if (plateSignature !== lastPlateLogSignature.value) {
          lastPlateLogSignature.value = plateSignature
          addEventLog('detection', `车牌证据已留档: ${newestPlate.plate_number || '待确认'}`)
        }
      }
    }

    if (signalCommandsRes?.status === 'fulfilled') {
      signalCommands.value = Array.isArray(signalCommandsRes.value) ? signalCommandsRes.value : []
      const newestCommand = latestSignalCommand.value
      if (newestCommand) {
        const signalSignature = `${newestCommand.id || newestCommand.command_id || ''}:${newestCommand.status || ''}`
        if (signalSignature !== lastSignalLogSignature.value) {
          lastSignalLogSignature.value = signalSignature
          addEventLog('control', `自动调灯: ${getSignalActionLabel(newestCommand.adjust_signal)} · ${getSignalCommandStatusLabel(newestCommand.status)}`)
        }
      }
    }

    // 处理预测数据（统一时间轴：历史 + 预测一次拿回）
    if (forecastRes?.status === 'fulfilled' && forecastRes.value) {
      const timeline = forecastRes.value

      // history：标准化的 { timestamp, actual_flow, avg_speed, congestion_level, is_filled }
      // 同时附加 detection_data 兼容层，让 ForecastTrendChart 内旧逻辑不破
      historicalData.value = (timeline.history || []).map(h => ({
        timestamp: h.timestamp,
        detection_data: {
          total_count: h.actual_flow,
          avg_speed: h.avg_speed,
          congestion_level: h.congestion_level,
        },
        total_count: h.actual_flow,
        avg_speed: h.avg_speed,
        congestion_level: h.congestion_level,
        is_filled: h.is_filled,
      }))
      predictionsData.value = timeline.predictions || []

      if (bufferRes?.status === 'fulfilled' && bufferRes.value?.latest_timestamp) {
        currentFlowValue.value = Math.round(bufferRes.value.latest_total_count || 0)
      } else if (historicalData.value.length > 0) {
        const latest = historicalData.value[historicalData.value.length - 1]
        const flowCount = latest.detection_data?.total_count ?? latest.total_count ?? 0
        currentFlowValue.value = Math.round(flowCount)
      }
      if (predictionsData.value.length > 0) {
        const sorted = predictionsData.value
          .map(p => p.predicted_flow || 0)
          .sort((a, b) => a - b)
        const mid = Math.floor(sorted.length / 2)
        const median = sorted.length % 2
          ? sorted[mid]
          : (sorted[mid - 1] + sorted[mid]) / 2
        predictedFlowValue.value = Math.round(median)
      }
    }

    const criticalResults = [
      ['车流', trafficRes],
      ['事故', incidentsRes],
      ['设备状态', deviceRes],
      ['车牌', platesRes],
      ['信号命令', signalCommandsRes]
    ]
    const failedSections = criticalResults
      .filter(([, result]) => result?.status !== 'fulfilled')
      .map(([name]) => name)
    if (criticalResults.some(([, result]) => result?.status === 'fulfilled')) {
      lastSuccessfulRefreshAt.value = Date.now()
    }
    lastRefreshError.value = failedSections.length
      ? `${failedSections.join('、')}刷新失败`
      : ''
  } catch (error) {
    console.error('加载路口数据失败:', error)
    lastRefreshError.value = '实时数据刷新失败'
    addEventLog('error', '数据加载失败')
  } finally {
    loading.value = false
    dataRefreshInFlight = false
    if (pendingDataRefresh) {
      pendingDataRefresh = false
      queueMicrotask(() => loadIntersectionData())
    }
  }
}

const loadQueueEntries = async () => {
  showQueueEntries.value = true
  if (bufferStats.value.device_id) {
    try {
      const res = await getDeviceQueue(bufferStats.value.device_id)
      const entries = Array.isArray(res?.entries) ? res.entries : []
      queueEntries.value = entries.slice(0, 50)
      addEventLog('info', `加载上传条目: ${queueEntries.value.length} 条`)
    } catch (error) {
      console.error('加载队列条目失败:', error)
      addEventLog('error', '加载上传条目失败')
    }
  }
}

// 数据刷新
const startDataRefresh = () => {
  stopDataRefresh()
  dataRefreshStopped = false
  scheduleDataRefresh()
}

const stopDataRefresh = () => {
  dataRefreshStopped = true
  if (dataRefreshTimer) {
    clearTimeout(dataRefreshTimer)
    dataRefreshTimer = null
  }
}

const scheduleDataRefresh = (delay = 3000) => {
  if (dataRefreshStopped) return
  dataRefreshTimer = setTimeout(async () => {
    dataRefreshTimer = null
    if (!document.hidden) await loadIntersectionData()
    scheduleDataRefresh(document.hidden ? 15000 : 3000)
  }, delay)
}

const handleVisibilityChange = () => {
  if (document.hidden) {
    stopDataRefresh()
    return
  }
  loadIntersectionData()
  startDataRefresh()
}

const refreshData = async () => {
  addEventLog('info', '手动刷新数据...')
  await loadIntersectionData()
  ElMessage.success('数据已刷新')
}

// 时间解析
const parseTimestampUTC = (timestamp) => {
  if (!timestamp) return null
  try {
    const date = new Date(timestamp)
    return isNaN(date.getTime()) ? null : date
  } catch (e) {
    return null
  }
}

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false
  })
}

const formatPlateTime = (timestamp) => {
  if (!timestamp) return '-'
  const date = new Date(timestamp)
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false
  })
}

// 备用云端建议和手动控制。自动闭环不依赖这些入口。
const applyAdvice = async () => {
  if (!currentAdvice.value || !selectedIntersection.value) return
  try {
    const result = await sendSignalCommand({
      intersection_id: selectedIntersection.value,
      road_id: currentAdvice.value.decision?.road_id ?? 0,
      adjust_signal: currentAdvice.value.decision?.adjust_signal ?? 1,
      source: 'auto_prediction',
      priority: 5
    })
    addEventLog('control', `备用建议已入队: ${result.command_id}`)
    currentAdvice.value = null
    if (pendingAdvice.value) adoptPendingAdvice()
    ElMessage.success('备用建议已入队')
  } catch (error) {
    ElMessage.error('建议下发失败')
  }
}

const dismissAdvice = () => {
  if (!currentAdvice.value) return
  currentAdvice.value = null
  if (pendingAdvice.value) adoptPendingAdvice()
}

const manualControl = () => {
  controlDialogVisible.value = true
}

const submitControl = async () => {
  if (!selectedIntersection.value) return
  try {
    const result = await sendSignalCommand({
      intersection_id: selectedIntersection.value,
      road_id: controlForm.direction,
      adjust_signal: controlForm.action,
      source: 'manual',
      valid_seconds: controlForm.duration,
      priority: controlForm.priority
    })
    addEventLog('control', `备用手动命令已入队: ${result.command_id}`)
    controlDialogVisible.value = false
    ElMessage.success('备用手动命令已入队')
    await loadIntersectionData()
  } catch (error) {
    ElMessage.error('手动命令下发失败')
  }
}

// AI分析
const runAIAnalysis = async () => {
  if (!selectedIntersection.value) {
    ElMessage.warning('请先选择路口')
    return
  }
  aiLoading.value = true
  aiAnalysis.value.status = 'analyzing'
  try {
    const query = `针对路口 ${selectedIntersectionName.value} 的实时监控数据进行分析：
- 当前车辆数：${trafficData.vehicleCount}
- 平均车速：${trafficData.avgSpeed} km/h
- 拥堵指数：${trafficData.congestionIndex}
- 当前车辆：${currentFlowValue.value} 辆
- 预测车流：${predictedFlowValue.value} 辆
请给出简短的交通状况分析和优化建议。`
    
    const response = await agentQuery(query, null, false, 5)
    const answer = response.answer || ''
    
    const insights = []
    const patterns = [/建议[\s:：]*(.+?)(?:。|$)/g, /检测到?(.+?)异常/g]
    for (const pattern of patterns) {
      let match
      while ((match = pattern.exec(answer)) !== null && insights.length < 2) {
        const text = match[1].trim()
        if (text && text.length > 5) insights.push(text)
      }
    }
    
    let congestionLevel = 0
    let congestionText = '正常'
    if (answer.includes('严重拥堵') || answer.includes('非常拥堵')) {
      congestionLevel = 0.9
      congestionText = '严重'
    } else if (answer.includes('拥堵') || answer.includes('拥挤')) {
      congestionLevel = 0.6
      congestionText = '拥堵'
    } else if (answer.includes('畅通') || answer.includes('顺畅')) {
      congestionLevel = 0.2
      congestionText = '畅通'
    }
    
    let anomaly = '无'
    if (answer.includes('异常') || answer.includes('事故')) {
      anomaly = answer.match(/(?:检测到?|发现)(.+?)(?:异常|事故)/)?.[1] || '检测到异常'
    }
    
    aiAnalysis.value = {
      status: 'completed',
      vehicleCount: trafficData.vehicleCount,
      congestionLevel,
      congestionText,
      anomaly,
      insights: insights.length > 0 ? insights : ['当前交通状况正常']
    }
    addEventLog('info', 'AI分析完成')
  } catch (error) {
    console.error('AI分析失败:', error)
    ElMessage.error('AI分析失败')
    aiAnalysis.value.status = 'idle'
  } finally {
    aiLoading.value = false
  }
}

// 初始化
onMounted(async () => {
  updateTime()
  timeInterval = setInterval(updateTime, 1000)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  try {
    const saved = JSON.parse(window.sessionStorage.getItem('trafficDemoSession') || 'null')
    if (saved?.active && Date.now() - Number(saved.startedAt || 0) < 30 * 60 * 1000) {
      demoSession.active = true
      demoSession.id = String(saved.id || '')
      demoSession.startedAt = Number(saved.startedAt)
    }
  } catch (_) {}
  await loadIntersections()
  addEventLog('info', '演示系统初始化完成')
})

onUnmounted(() => {
  if (timeInterval) clearInterval(timeInterval)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  stopDataRefresh()
  clearPlayback()
})
</script>

<style scoped>
.live-demo-container {
  padding: 16px;
  background: linear-gradient(135deg, #f5f7fa 0%, #e4e7ed 100%);
  min-height: calc(100vh - 130px);
}

/* 顶部控制栏 */
.control-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 16px 20px;
  background: linear-gradient(135deg, #409EFF 0%, #66B1FF 100%);
  border-radius: 12px;
  margin-bottom: 16px;
  box-shadow: 0 4px 16px rgba(64, 158, 255, 0.3);
}

.bar-left {
  display: flex;
  align-items: center;
  flex: 1 1 700px;
  flex-wrap: wrap;
  gap: 20px;
}

.control-bar h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: #fff;
  white-space: nowrap;
}

.intersection-selector {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.selector {
  width: 160px;
}

.intersection-select {
  width: 190px;
}

.camera-selector {
  width: 250px;
}

.camera-option-status {
  float: right;
  color: #909399;
  font-size: 12px;
}

.camera-option-status.online {
  color: #67c23a;
}

.bar-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.system-status {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  background: rgba(255, 255, 255, 0.2);
  border-radius: 20px;
  color: #fff;
  font-size: 13px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #67C23A;
  animation: pulse 2s infinite;
}

.system-status.offline .status-dot {
  background: #f56c6c;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.time-display {
  font-size: 18px;
  font-weight: 600;
  color: #fff;
  font-family: 'Segoe UI', 'PingFang SC', monospace;
  letter-spacing: 1px;
}

.demo-session-panel {
  margin-bottom: 16px;
  overflow: hidden;
  border: 1px solid #dcdfe6;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}

.demo-session-panel.running {
  border-color: #95d475;
  box-shadow: 0 3px 14px rgba(103, 194, 58, 0.16);
}

.demo-session-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 13px 16px;
  background: linear-gradient(135deg, #f8fafc 0%, #f0f9eb 100%);
}

.demo-session-title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #303133;
  font-size: 15px;
  font-weight: 700;
}

.demo-session-title .el-icon {
  color: #67c23a;
}

.demo-session-subtitle {
  margin-top: 4px;
  color: #73767a;
  font-size: 12px;
}

.demo-warning {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 16px;
  border-top: 1px solid #fde2e2;
  color: #c45656;
  background: #fef0f0;
  font-size: 12px;
}

.demo-timeline {
  display: flex;
  align-items: stretch;
  padding: 14px 16px 16px;
}

.demo-step {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1;
  gap: 9px;
  padding: 10px;
  border: 1px solid #dcdfe6;
  border-radius: 9px;
  background: #f5f7fa;
}

.demo-step.done {
  border-color: #95d475;
  background: #f0f9eb;
}

.demo-step.active {
  border-color: #79bbff;
  background: #ecf5ff;
}

.demo-step-index {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 27px;
  height: 27px;
  flex: 0 0 27px;
  border-radius: 50%;
  color: #fff;
  background: #a8abb2;
  font-size: 12px;
  font-weight: 700;
}

.demo-step.done .demo-step-index {
  background: #67c23a;
}

.demo-step.active .demo-step-index {
  background: #409eff;
}

.demo-step-copy {
  min-width: 0;
}

.demo-step-name {
  color: #303133;
  font-size: 12px;
  font-weight: 700;
}

.demo-step-detail {
  margin-top: 3px;
  overflow: hidden;
  color: #73767a;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.demo-step-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  flex: 0 0 24px;
  color: #67c23a;
  font-weight: 700;
}

.buffer-panel,
.ai-panel,
.backup-control-bar,
.signal-actions,
.incident-card-actions,
.incident-panel-expanded .panel-actions .el-button {
  display: none;
}

/* 主网格布局 */
.main-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 16px;
  margin-bottom: 16px;
  align-items: start;
}

.grid-left, .grid-center, .grid-right {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}

.grid-left {
  grid-column: 1;
  grid-row: 1 / span 2;
}

.grid-center {
  grid-column: 2;
  grid-row: 1;
}

.grid-right {
  grid-column: 2;
  grid-row: 2;
}

/* 面板通用样式 */
.panel {
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  overflow: hidden;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: linear-gradient(135deg, #fafafa 0%, #f5f5f5 100%);
  border-bottom: 1px solid #eee;
}

.panel-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.panel-title .el-icon {
  color: #409EFF;
}

.panel-tags {
  display: flex;
  gap: 6px;
}

/* 视频面板 */
.video-panel {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

/* 视频固定 16:9 比例，永远不变形，不留多余背景 */
.video-wrapper {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: #1a1a2e;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
}

.video-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #fff;
}

.video-placeholder p {
  margin-top: 12px;
  color: #909399;
}

.video-start-button {
  min-width: 168px;
  margin-top: 8px;
}

.video-player-wrapper {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.video-player-wrapper :deep(.live-stream-player) {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.video-player-wrapper :deep(.live-stream-player > div),
.video-player-wrapper :deep(.live-stream-player .video-container),
.video-player-wrapper :deep(.live-stream-player .player-wrapper) {
  width: 100% !important;
  height: 100% !important;
  max-width: 100%;
  max-height: 100%;
  aspect-ratio: 16 / 9;
}

.video-player-wrapper :deep(.live-stream-player video) {
  width: 100% !important;
  height: 100% !important;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

/* 刷新按钮图标旋转动画 - 只旋转图标不旋转按钮 */
.refresh-icon-wrapper {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.refresh-icon-wrapper .refresh-icon {
  transition: transform 0.3s ease;
}

.el-button.is-loading .refresh-icon-wrapper .refresh-icon {
  animation: rotate 1s linear infinite;
}

@keyframes rotate {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.incident-overlay {
  position: absolute;
  top: 12px;
  right: 12px;
}

.incident-alert {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: rgba(245, 108, 108, 0.9);
  color: #fff;
  border-radius: 6px;
  font-size: 13px;
  animation: pulse 1s infinite;
}

/* 图表面板 */
.chart-panel .panel-header {
  flex-wrap: wrap;
  gap: 12px;
}

.flow-stats {
  display: flex;
  gap: 16px;
}

.flow-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.flow-stat .stat-label {
  font-size: 11px;
  color: #909399;
}

.flow-stat .stat-value {
  font-size: 16px;
  font-weight: 600;
  color: #67C23A;
}

.flow-stat .stat-value small {
  font-size: 11px;
  font-weight: normal;
}

.flow-stat.prediction .stat-value {
  color: #409EFF;
}

.chart-wrapper {
  padding: 12px 16px 0;
}

.trend-chart {
  height: 180px;
  width: 100%;
}

/* 下方三栏：自动闭环 / 信号命令 / 车牌识别，与车流量趋势图同宽 */
.bottom-row {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 16px;
  align-items: stretch;
}

.bottom-row > .panel {
  margin: 0;
  min-width: 0;
}

.bottom-row .auto-loop-panel .closed-loop-list {
  font-size: 12px;
}

.bottom-row .auto-loop-panel .closed-loop-title {
  font-size: 12px;
}

.bottom-row .auto-loop-panel .closed-loop-value {
  font-size: 11px;
  color: #606266;
}

.bottom-row .signal-panel .signal-command-item {
  padding: 8px 0;
}

.bottom-row .plate-panel .plate-item {
  padding: 6px 0;
}

.bottom-row .plate-panel .plate-thumb {
  width: 56px;
  height: 40px;
}

.chart-legend {
  display: flex;
  justify-content: center;
  gap: 24px;
  padding: 12px 16px;
  border-top: 1px solid #f0f0f0;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
}

.legend-dot {
  width: 20px;
  height: 3px;
  border-radius: 2px;
}

.legend-dot.history {
  background: #67C23A;
}

.legend-dot.prediction {
  background: #409EFF;
  background-image: repeating-linear-gradient(90deg, #409EFF 0, #409EFF 4px, transparent 4px, transparent 8px);
  background-size: 8px 2px;
  background-repeat: repeat-x;
}

/* 数据面板 */
.data-grid {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.data-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  background: #f5f7fa;
  border-radius: 10px;
  border-left: 4px solid #409EFF;
}

.data-card.primary {
  background: linear-gradient(135deg, #ecf5ff 0%, #f0f9ff 100%);
  border-left-color: #409EFF;
}

.data-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #409EFF;
  font-size: 20px;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}

.data-icon.normal { color: #67C23A; }
.data-icon.warning { color: #E6A23C; }
.data-icon.danger { color: #f56c6c; }

.data-content {
  flex: 1;
}

.data-value {
  font-size: 22px;
  font-weight: 700;
  color: #303133;
  line-height: 1.2;
}

.data-label {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}

.data-trend {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  font-weight: 500;
  padding: 4px 10px;
  border-radius: 12px;
}

.data-trend.up {
  color: #67C23A;
  background: rgba(103, 194, 58, 0.1);
}

.data-trend.down {
  color: #f56c6c;
  background: rgba(245, 108, 108, 0.1);
}

.data-status {
  font-size: 12px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 12px;
}

.data-status.normal {
  color: #67C23A;
  background: rgba(103, 194, 58, 0.1);
}

.data-status.warning {
  color: #E6A23C;
  background: rgba(230, 162, 60, 0.1);
}

.data-status.danger {
  color: #f56c6c;
  background: rgba(245, 108, 108, 0.1);
}

.road-metrics {
  margin: 0 16px 16px;
  border-top: 1px solid #ebeef5;
}

.road-metric-row {
  display: grid;
  grid-template-columns: 62px 40px 72px 1fr 1fr;
  gap: 6px;
  padding: 8px 0;
  color: #606266;
  font-size: 12px;
  border-bottom: 1px solid #f2f3f5;
}

.road-metric-name {
  color: #303133;
  font-weight: 600;
}

/* 状态面板 */
.status-list {
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.status-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  background: #f5f7fa;
  border-radius: 8px;
}

.status-icon {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: linear-gradient(135deg, #909399 0%, #b1b4b8 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
}

.status-item.status-online .status-icon {
  background: linear-gradient(135deg, #67C23A 0%, #85CE61 100%);
}

.status-info {
  flex: 1;
}

.status-name {
  font-size: 12px;
  color: #909399;
}

.status-value {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.indicator-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.indicator-dot.online {
  background: #67C23A;
  box-shadow: 0 0 8px rgba(103, 194, 58, 0.5);
}

.indicator-dot.offline {
  background: #f56c6c;
}

.indicator-dot.active {
  background: #E6A23C;
  animation: pulse 1.5s infinite;
}

/* 缓存面板 */
.buffer-content {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 16px;
}

.buffer-ring {
  position: relative;
  width: 80px;
  height: 80px;
  flex-shrink: 0;
}

.buffer-ring svg {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.buffer-ring circle:last-child {
  transition: stroke-dashoffset 1s linear;
}

.ring-center {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
}

.ring-value {
  font-size: 20px;
  font-weight: 700;
  color: #409EFF;
  line-height: 1;
}

.ring-label {
  font-size: 10px;
  color: #909399;
}

.buffer-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.info-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.info-label {
  color: #909399;
  min-width: 56px;
}

.info-value {
  color: #606266;
  font-weight: 500;
}

.buffer-progress {
  flex: 1;
}

.info-row.highlight .info-value {
  color: #409EFF;
  font-weight: 600;
}

/* 自动闭环面板 */
.closed-loop-list {
  padding: 14px 16px 16px;
}

.closed-loop-step {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid #e4e7ed;
  border-radius: 9px;
  background: #f8fafc;
}

.closed-loop-step.active {
  border-color: #95d475;
  background: #f0f9eb;
}

.closed-loop-step.waiting {
  border-color: #dcdfe6;
  background: #f5f7fa;
}

.closed-loop-icon {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  color: #fff;
  background: #409eff;
}

.closed-loop-step.active .closed-loop-icon {
  background: #67c23a;
}

.closed-loop-body {
  min-width: 0;
  flex: 1;
}

.closed-loop-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.closed-loop-value {
  margin-top: 3px;
  overflow: hidden;
  color: #606266;
  font-size: 11px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.closed-loop-arrow {
  height: 18px;
  color: #67c23a;
  font-size: 17px;
  line-height: 18px;
  text-align: center;
}

.backup-control-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-top: 1px dashed #dcdfe6;
  background: #fafafa;
}

.backup-label {
  color: #909399;
  font-size: 11px;
}

.backup-advice {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  color: #606266;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 信号灯面板 */
.signal-content {
  padding: 16px;
}

.signal-command-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 14px;
}

.signal-command-item {
  padding: 10px 12px;
  background: #f5f7fa;
  border-radius: 8px;
}

.signal-command-main,
.signal-command-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.signal-command-reason {
  margin-top: 6px;
  font-size: 11px;
  color: #606266;
}

.signal-command-action {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.signal-command-meta {
  margin-top: 6px;
  font-size: 11px;
  color: #909399;
}

.signal-lights {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
  justify-content: center;
  gap: 28px;
  padding: 20px 16px 22px;
  background: #f5f7fa;
  border-radius: 10px;
  margin-bottom: 14px;
}

.light {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  opacity: 0.28;
  transition: all 0.3s;
  position: relative;
}

.light::after {
  content: attr(data-label);
  position: absolute;
  top: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
  font-size: 11px;
  color: #909399;
  white-space: nowrap;
  letter-spacing: 1px;
}

.light.active::after {
  color: #303133;
  font-weight: 600;
}

.light.red { background: #f56c6c; }
.light.yellow { background: #E6A23C; }
.light.green { background: #67C23A; }

.light.red.active { opacity: 1; box-shadow: 0 0 18px #f56c6c; animation: pulseRed 1.5s infinite; }
.light.yellow.active { opacity: 1; box-shadow: 0 0 18px #E6A23C; animation: pulseYellow 1.5s infinite; }
.light.green.active { opacity: 1; box-shadow: 0 0 18px #67C23A; animation: pulseGreen 1.5s infinite; }

@keyframes pulseRed {
  0%, 100% { box-shadow: 0 0 18px #f56c6c; }
  50% { box-shadow: 0 0 28px #f56c6c; }
}
@keyframes pulseYellow {
  0%, 100% { box-shadow: 0 0 18px #E6A23C; }
  50% { box-shadow: 0 0 28px #E6A23C; }
}
@keyframes pulseGreen {
  0%, 100% { box-shadow: 0 0 18px #67C23A; }
  50% { box-shadow: 0 0 28px #67C23A; }
}

.signal-info {
  display: flex;
  justify-content: space-around;
  margin-bottom: 14px;
}

.signal-info .label {
  display: block;
  font-size: 11px;
  color: #909399;
  margin-bottom: 4px;
}

.signal-info .value {
  font-size: 16px;
  font-weight: 600;
}

.signal-info .value.green { color: #67C23A; }
.signal-info .value.yellow { color: #E6A23C; }
.signal-info .value.red { color: #f56c6c; }

.signal-actions {
  display: flex;
  justify-content: center;
}

/* AI分析面板 */
.ai-content {
  padding: 14px 16px;
}

.ai-metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}

.ai-metric {
  text-align: center;
  padding: 10px 6px;
  background: #f5f7fa;
  border-radius: 8px;
}

.metric-label {
  display: block;
  font-size: 10px;
  color: #909399;
  margin-bottom: 4px;
}

.metric-value {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.metric-value.normal { color: #67C23A; }
.metric-value.warning { color: #E6A23C; }
.metric-value.danger { color: #f56c6c; }

.ai-insights {
  margin-bottom: 12px;
}

.insights-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
  margin-bottom: 8px;
}

.insights-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.insight-item {
  padding: 8px 10px;
  background: #f5f7fa;
  border-radius: 6px;
  font-size: 12px;
  color: #606266;
  line-height: 1.4;
}

.ai-empty {
  text-align: center;
  padding: 16px;
  color: #909399;
  font-size: 13px;
}

.ai-loading {
  padding: 10px 0;
}

.ai-actions {
  display: flex;
  justify-content: center;
}

/* 事故面板 */
.incident-list {
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.incident-item {
  padding: 10px 12px;
  background: #fef0f0;
  border-radius: 6px;
  border-left: 3px solid #f56c6c;
}

.incident-type {
  font-size: 13px;
  font-weight: 600;
  color: #f56c6c;
  margin-bottom: 4px;
}

.incident-info {
  font-size: 11px;
  color: #909399;
}

.incident-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px;
  color: #67C23A;
}

/* 事故面板 - 扩大版 */
.incident-panel-expanded {
  margin-top: 12px;
}

.incident-panel-expanded .panel-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.incident-expanded-body {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 420px;
  overflow-y: auto;
}

.incident-card {
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  border-left: 4px solid #f56c6c;
  transition: box-shadow 0.2s;
}

.incident-card:hover {
  box-shadow: 0 2px 8px rgba(245, 108, 108, 0.15);
}

.incident-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.incident-card-title {
  display: flex;
  align-items: center;
  gap: 8px;
}

.incident-time {
  font-size: 11px;
  color: #909399;
}

.incident-card-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.incident-thumb {
  width: 100%;
  max-width: 360px;
  height: 180px;
  border-radius: 6px;
  overflow: hidden;
  position: relative;
  background: #f5f7fa;
}

.incident-image {
  width: 100%;
  height: 100%;
}

.incident-image :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.incident-image-count {
  position: absolute;
  bottom: 4px;
  right: 4px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
}

.incident-thumb-placeholder {
  width: 100%;
  max-width: 360px;
  height: 180px;
  flex-shrink: 0;
  border-radius: 6px;
  background: #f5f7fa;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  color: #909399;
  font-size: 11px;
  border: 1px dashed #dcdfe6;
}

.image-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #c0c4cc;
  font-size: 11px;
  gap: 4px;
}

.incident-meta {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 6px 12px;
  font-size: 12px;
  line-height: 1.5;
  border-top: 1px dashed #ebeef5;
  padding-top: 10px;
}

.meta-row {
  display: contents;
}

.meta-label {
  color: #909399;
  width: 56px;
}

.meta-value {
  color: #303133;
  word-break: break-all;
}

.incident-card-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.incident-empty-large {
  padding: 32px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #67C23A;
}

.incident-empty-large p {
  margin: 0;
  color: #909399;
  font-size: 13px;
}

/* 日志面板 */
.log-panel {
  margin-top: 0;
}

.log-list {
  max-height: 180px;
  overflow-y: auto;
  padding: 8px 12px;
}

.log-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid #f5f7fa;
  font-size: 12px;
}

.log-item:last-child {
  border-bottom: none;
}

.log-time {
  color: #909399;
  font-family: monospace;
  font-size: 11px;
}

.log-icon {
  color: #409EFF;
}

.log-content {
  flex: 1;
  color: #606266;
}

.log-detection .log-icon { color: #409EFF; }
.log-advice .log-icon { color: #E6A23C; }
.log-control .log-icon { color: #9c27b0; }
.log-execute .log-icon { color: #67C23A; }
.log-warning .log-icon { color: #f56c6c; }
.log-info .log-icon { color: #909399; }
.log-error .log-icon { color: #f56c6c; }

.log-empty {
  padding: 24px;
  text-align: center;
  color: #c0c4cc;
}

/* 响应式 */
@media (max-width: 1400px) {
  .main-grid {
    grid-template-columns: minmax(0, 1fr) 340px;
  }
}

@media (max-width: 1200px) {
  .demo-timeline {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .demo-step-arrow {
    display: none;
  }
  .main-grid {
    grid-template-columns: 1fr 1fr;
  }
  .grid-left {
    grid-column: span 2;
    grid-row: auto;
  }
  .grid-center {
    grid-column: 1;
    grid-row: auto;
  }
  .grid-right {
    grid-column: 2;
    grid-row: auto;
  }
  .bottom-row {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 768px) {
  .demo-session-head {
    align-items: stretch;
    flex-direction: column;
  }
  .demo-timeline {
    grid-template-columns: 1fr;
  }
  .control-bar {
    flex-direction: column;
    gap: 12px;
    align-items: flex-start;
  }
  .bar-right {
    width: 100%;
    justify-content: space-between;
  }
  .bar-left,
  .intersection-selector {
    width: 100%;
  }
  .intersection-select,
  .camera-selector {
    width: 100%;
  }
  .main-grid {
    grid-template-columns: 1fr;
  }
  .grid-left,
  .grid-center,
  .grid-right {
    grid-column: 1;
    grid-row: auto;
  }
  .bottom-row {
    grid-template-columns: 1fr;
  }
}

/* 车牌识别面板 */
.plate-list {
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 280px;
  overflow-y: auto;
}

.plate-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: #f5f7fa;
  border-radius: 8px;
  border-left: 3px solid #67C23A;
}

.plate-body {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.plate-thumbs {
  display: flex;
  gap: 6px;
}

.plate-thumb-wrap {
  flex: 0 0 auto;
  width: 72px;
  height: 48px;
  border-radius: 6px;
  overflow: hidden;
  background: #ebeef5;
  display: flex;
  align-items: center;
  justify-content: center;
}

.plate-thumb {
  width: 100%;
  height: 100%;
}

.plate-thumb :deep(.el-image__inner) {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.plate-thumb-empty,
.plate-thumb-error {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #C0C4CC;
  background: #f5f7fa;
}

.plate-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.plate-number {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
  letter-spacing: 1px;
}

.plate-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: #606266;
}

.plate-time {
  font-size: 11px;
  color: #909399;
}

.plate-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px;
  color: #909399;
}

/* 队列上传条目抽屉 */
.queue-drawer {
  padding: 16px;
}

.queue-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  color: #606266;
  font-size: 13px;
}

.queue-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
}

.queue-item {
  padding: 10px 12px;
  background: #f5f7fa;
  border-radius: 8px;
  border-left: 3px solid #409EFF;
}

.queue-item-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.queue-item-title {
  font-weight: 600;
  color: #303133;
  font-size: 13px;
}

.queue-item-time {
  font-size: 12px;
  color: #909399;
}

.queue-item-body {
  font-size: 12px;
  color: #606266;
  line-height: 1.5;
}

.queue-empty {
  text-align: center;
  color: #c0c4cc;
  padding: 24px;
}

/* 正式演示只保留真实闭环主链 */
.buffer-panel,
.ai-panel,
.backup-control-bar,
.signal-actions,
.incident-card-actions,
.incident-panel-expanded .panel-actions .el-button {
  display: none !important;
}
</style>
