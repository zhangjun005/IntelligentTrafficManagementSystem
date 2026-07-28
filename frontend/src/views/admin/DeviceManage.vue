<template>
  <div class="device-manage-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <el-button type="primary" :icon="Refresh" @click="loadDevices">
        刷新
      </el-button>
      <el-select
        v-model="filterStatus"
        placeholder="按状态筛选"
        clearable
        style="width: 150px;"
        @change="loadDevices"
      >
        <el-option label="全部" value="" />
        <el-option label="在线" value="online" />
        <el-option label="离线" value="offline" />
        <el-option label="异常" value="error" />
      </el-select>
      <el-input
        v-model="searchKeyword"
        placeholder="搜索设备ID/名称"
        clearable
        style="width: 200px;"
        @input="handleSearch"
      />
    </div>

    <!-- 统计卡片 -->
    <el-row :gutter="20" class="status-cards">
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-total">
          <div class="stat-icon">
            <el-icon :size="32"><Cpu /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.total }}</div>
            <div class="stat-label">设备总数</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-online">
          <div class="stat-icon">
            <el-icon :size="32"><CircleCheck /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.online_count }}</div>
            <div class="stat-label">在线设备</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-offline">
          <div class="stat-icon">
            <el-icon :size="32"><CircleClose /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.offline_count }}</div>
            <div class="stat-label">离线设备</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6">
        <div class="stat-card stat-error">
          <div class="stat-icon">
            <el-icon :size="32"><Warning /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.error_count }}</div>
            <div class="stat-label">异常设备</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- CPU和内存使用率曲线图 -->
    <el-row :gutter="20" class="chart-row">
      <el-col :xs="24" :sm="12">
        <el-card class="chart-card" shadow="hover">
          <template #header>
            <div class="chart-header">
              <span>CPU使用率趋势</span>
              <el-tag type="warning" size="small">平均 {{ cpuChartData.current }}%</el-tag>
            </div>
          </template>
          <div class="chart-wrapper">
            <Line :option="cpuChartOption" height="200px" />
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12">
        <el-card class="chart-card" shadow="hover">
          <template #header>
            <div class="chart-header">
              <span>内存使用率趋势</span>
              <el-tag type="success" size="small">平均 {{ memoryChartData.current }}%</el-tag>
            </div>
          </template>
          <div class="chart-wrapper">
            <Line :option="memoryChartOption" height="200px" />
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 设备列表 -->
    <el-card class="device-list-card">
      <template #header>
        <span>设备列表</span>
      </template>
      <el-table
        v-loading="loading"
        :data="filteredDevices"
        stripe
        style="width: 100%"
        @row-click="handleRowClick"
      >
        <el-table-column prop="id" label="设备ID" width="180" show-overflow-tooltip />
        <el-table-column prop="device_name" label="设备名称" width="150" show-overflow-tooltip />
        <el-table-column prop="device_type" label="类型" width="120">
          <template #default="{ row }">
            <el-tag size="small">{{ getDeviceTypeLabel(row.device_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)" size="small">
              {{ getStatusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="ip_address" label="IP地址" width="140" />
        <el-table-column label="管理路口" width="120">
          <template #default="{ row }">
            <span>{{ row.managed_intersections?.length || 0 }} 个</span>
          </template>
        </el-table-column>
        <el-table-column label="RTSP流" width="100">
          <template #default="{ row }">
            <span>{{ row.rtsp_streams?.length || 0 }} 个</span>
          </template>
        </el-table-column>
        <el-table-column prop="last_heartbeat" label="最后心跳" width="160">
          <template #default="{ row }">
            {{ formatTime(row.last_heartbeat) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" size="small" link @click.stop="openDetail(row)">
              详情
            </el-button>
            <el-button type="success" size="small" link @click.stop="openControl(row)">
              控制
            </el-button>
            <el-button type="danger" size="small" link @click.stop="confirmDelete(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 设备详情抽屉 -->
    <el-drawer v-model="detailDrawerVisible" title="设备详情" size="600px" direction="rtl">
      <el-tabs v-if="selectedDevice">
        <!-- 基本信息 -->
        <el-tab-pane label="基本信息" name="info">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="设备ID">{{ selectedDevice.id }}</el-descriptions-item>
            <el-descriptions-item label="设备名称">
              {{ selectedDevice.device_name || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="设备类型">
              {{ getDeviceTypeLabel(selectedDevice.device_type) }}
            </el-descriptions-item>
            <el-descriptions-item label="芯片型号">
              {{ selectedDevice.chip_model || selectedDevice.hardware_version || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="固件版本">
              {{ selectedDevice.firmware_version || selectedDevice.software_version || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="通信模式">
              {{ selectedDevice.communication_mode || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="IP地址">
              {{ selectedDevice.ip_address || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="MAC地址">
              {{ selectedDevice.mac_address || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="网络信息">
              {{ selectedDevice.network_info || `信号: ${selectedDevice.signal_strength || '-'} dBm` }}
            </el-descriptions-item>
            <el-descriptions-item label="CPU温度">
              {{ selectedDevice.cpu_temp ? `${selectedDevice.cpu_temp}℃` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="CPU使用率">
              {{ selectedDevice.cpu_usage ? `${selectedDevice.cpu_usage}%` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="内存使用率">
              {{ selectedDevice.memory_usage ? `${selectedDevice.memory_usage}%` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="磁盘使用率">
              {{ selectedDevice.disk_usage ? `${selectedDevice.disk_usage}%` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="推理帧率">
              {{ selectedDevice.inference_fps ? `${selectedDevice.inference_fps} FPS` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="电源状态">
              {{ selectedDevice.power_status || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="运行时间">
              {{ formatUptime(selectedDevice.uptime_seconds) }}
            </el-descriptions-item>
            <el-descriptions-item label="最后心跳">
              {{ formatTime(selectedDevice.last_heartbeat) }}
            </el-descriptions-item>
            <el-descriptions-item label="注册时间">
              {{ formatTime(selectedDevice.registered_at) }}
            </el-descriptions-item>
          </el-descriptions>
        </el-tab-pane>

        <!-- 管理路口 -->
        <el-tab-pane label="管理路口" name="intersections">
          <div class="section-header">
            <span>路口列表</span>
            <el-button type="primary" size="small" @click="showBindDialog = true">
              绑定路口
            </el-button>
          </div>
          <el-table :data="selectedDevice.managed_intersections" stripe size="small">
            <el-table-column prop="intersection_id" label="路口ID" width="150" />
            <el-table-column prop="intersection_name" label="路口名称" />
            <el-table-column prop="role" label="角色" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.is_primary ? 'primary' : 'info'">
                  {{ row.role === 'primary' ? '主控' : row.role === 'secondary' ? '副控' : '备份' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">
                  {{ row.status === 'active' ? '活跃' : row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="{ row }">
                <el-button type="danger" size="small" link @click="handleUnbindIntersection(row)">
                  解绑
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- RTSP 流 -->
        <el-tab-pane label="视频流" name="streams">
          <div class="section-header">
            <span>视频流列表</span>
            <el-button type="primary" size="small" @click="showStreamDialog = true">
              添加流
            </el-button>
          </div>
          <el-table :data="selectedDevice.rtsp_streams" stripe size="small">
            <el-table-column prop="stream_id" label="流ID" width="150" />
            <el-table-column prop="stream_name" label="播放后缀" />
            <el-table-column prop="intersection_id" label="路口ID" width="120" />
            <el-table-column prop="position" label="位置" width="100" />
            <el-table-column prop="status" label="状态" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="getStreamStatusType(row.status)">
                  {{ getStreamStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="RTSP 地址" min-width="200">
              <template #default="{ row }">
                <div class="rtsp-cell">
                  <el-tooltip :content="row.rtsp_url || '未配置'" placement="top" :disabled="!row.rtsp_url">
                    <span class="rtsp-url">{{ row.rtsp_url || '未配置' }}</span>
                  </el-tooltip>
                  <el-button
                    v-if="row.rtsp_url"
                    type="primary"
                    size="small"
                    link
                    @click="copyRtsp(row.rtsp_url)"
                  >
                    复制
                  </el-button>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="180" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.status !== 'active'"
                  type="success"
                  size="small"
                  link
                  @click="toggleStream(row, true)"
                >
                  启动
                </el-button>
                <el-button
                  v-else
                  type="warning"
                  size="small"
                  link
                  @click="toggleStream(row, false)"
                >
                  停止
                </el-button>
                <el-button type="primary" size="small" link @click="previewStream(row)">
                  预览
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 道路映射 -->
        <el-tab-pane label="道路映射" name="roadMappings">
          <div class="section-header">
            <span>道路映射列表</span>
            <el-button type="primary" size="small" @click="openRoadMappingDialog">
              添加映射
            </el-button>
          </div>
          <el-alert
            title="道路映射说明"
            type="info"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          >
            道路映射用于将开发板上报的 per_road 字段（如 R1, R2）与系统道路ID进行关联。
            请先在"管理路口"中绑定路口，然后在此配置该路口下各道路的映射关系。
          </el-alert>
          <el-table :data="roadMappings" stripe size="small" v-loading="roadMappingLoading">
            <el-table-column prop="intersection_id" label="路口ID" width="150" />
            <el-table-column prop="device_road_key" label="开发板道路标识" width="150">
              <template #default="{ row }">
                <el-tag size="small" type="warning">{{ row.device_road_key }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="road_id" label="系统道路ID" width="150">
              <template #default="{ row }">
                <el-tag size="small" type="success">{{ row.road_id }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="direction" label="方向" width="100">
              <template #default="{ row }">
                {{ row.direction || '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">
                  {{ row.status === 'active' ? '活跃' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button type="primary" size="small" link @click="openEditRoadMappingDialog(row)">
                  编辑
                </el-button>
                <el-button type="danger" size="small" link @click="handleDeleteRoadMapping(row)">
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 通信日志 -->
        <el-tab-pane label="通信日志" name="logs">
          <div class="section-header">
            <span>最近通信日志</span>
            <el-button size="small" @click="loadDeviceLogs">
              刷新
            </el-button>
          </div>
          <el-table :data="deviceLogs" stripe size="small" max-height="400">
            <el-table-column prop="timestamp" label="时间" width="160">
              <template #default="{ row }">
                {{ formatTime(row.timestamp) }}
              </template>
            </el-table-column>
            <el-table-column prop="log_type" label="类型" width="100">
              <template #default="{ row }">
                {{ getLogTypeLabel(row.log_type) }}
              </template>
            </el-table-column>
            <el-table-column prop="direction" label="方向" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.direction === 'uplink' ? 'info' : 'primary'">
                  {{ row.direction === 'uplink' ? '↑上报' : '↓下发' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="command" label="命令" width="120" />
            <el-table-column prop="result" label="结果" width="100">
              <template #default="{ row }">
                <el-tag
                  v-if="row.result"
                  size="small"
                  :type="row.result === 'success' ? 'success' : row.result === 'failed' ? 'danger' : 'info'"
                >
                  {{ row.result }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- OTA 升级 -->
        <el-tab-pane label="OTA升级" name="ota">
          <div class="section-header">
            <span>固件升级</span>
            <el-button type="primary" size="small" @click="openOtaDialog">
              创建升级任务
            </el-button>
          </div>
          <el-alert
            title="OTA远程升级说明"
            type="info"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          >
            系统会让BM1684下载固件包并校验SHA256。校验通过后进入待安装状态，避免直接覆盖运行目录。
          </el-alert>
          <el-table :data="otaTasks" stripe size="small" v-loading="otaLoading">
            <el-table-column prop="task_id" label="任务ID" width="180" />
            <el-table-column prop="version" label="目标版本" width="120">
              <template #default="{ row }">
                <el-tag size="small" type="success">{{ row.target_version || row.version }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="getOtaStatusType(row.status)">
                  {{ getOtaStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="progress" label="进度" width="120">
              <template #default="{ row }">
                <el-progress :percentage="row.progress || 0" :stroke-width="10" />
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="160">
              <template #default="{ row }">
                {{ formatTime(row.created_at) }}
              </template>
            </el-table-column>
            <el-table-column label="操作" width="120">
              <template #default="{ row }">
                <el-button type="primary" size="small" link @click="viewOtaDetail(row)">
                  详情
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 运行日志 -->
        <el-tab-pane label="运行日志" name="runtimeLogs">
          <div class="section-header">
            <span>设备运行日志</span>
            <el-select v-model="logLevelFilter" placeholder="日志级别" clearable style="width: 120px; margin-right: 10px;">
              <el-option label="全部" value="" />
              <el-option label="INFO" value="INFO" />
              <el-option label="WARNING" value="WARNING" />
              <el-option label="ERROR" value="ERROR" />
            </el-select>
            <el-button size="small" @click="loadRuntimeLogs">
              刷新
            </el-button>
          </div>
          <div class="log-container" v-loading="runtimeLogLoading">
            <div v-if="runtimeLogs.length === 0" class="empty-state">
              暂无运行日志
            </div>
            <div v-else class="log-list">
              <div v-for="(log, index) in filteredRuntimeLogs" :key="index" class="log-item" :class="'log-' + log.level.toLowerCase()">
                <span class="log-time">{{ formatTime(log.timestamp) }}</span>
                <span class="log-level" :class="'level-' + log.level.toLowerCase()">{{ log.level }}</span>
                <span class="log-message">{{ log.message }}</span>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- 检测控制 -->
        <el-tab-pane label="检测控制" name="detection">
          <div class="detection-container">
            <!-- 状态显示 -->
            <el-alert
              :title="detectionStatusText"
              :type="detectionStatusType"
              :closable="false"
              show-icon
              style="margin-bottom: 20px;"
            >
              <template #default>
                当前检测状态: <strong>{{ detectionStatusText }}</strong>
              </template>
            </el-alert>

            <!-- 路口选择 -->
            <el-form label-width="100px" style="margin-bottom: 20px;">
              <el-form-item label="选择路口">
                <el-select
                  v-model="selectedIntersection"
                  placeholder="请选择路口（可选）"
                  clearable
                  style="width: 100%;"
                >
                  <el-option
                    v-for="item in selectedDevice?.managed_intersections || []"
                    :key="item.intersection_id"
                    :label="item.intersection_name || item.intersection_id"
                    :value="item.intersection_id"
                  />
                </el-select>
                <div class="form-tip">不选择路口则对设备绑定的所有路口生效</div>
              </el-form-item>
            </el-form>

            <!-- 控制按钮 -->
            <div class="detection-actions">
              <el-button
                type="success"
                size="large"
                :icon="VideoPlay"
                :loading="detectionLoading && detectionStatus === 'starting'"
                :disabled="detectionStatus === 'running' || detectionLoading"
                @click="handleStartDetection"
              >
                启动检测
              </el-button>
              <el-button
                type="warning"
                size="large"
                :icon="VideoPause"
                :loading="detectionLoading && detectionStatus === 'stopping'"
                :disabled="detectionStatus === 'stopped' || detectionLoading"
                @click="handleStopDetection"
              >
                停止检测
              </el-button>
            </div>

            <!-- 检测任务记录 -->
            <div class="detection-tasks" v-loading="detectionLoading2">
              <div class="section-header" style="margin-top: 30px;">
                <span>检测任务记录</span>
                <el-button size="small" @click="loadDetectionTasks">
                  刷新
                </el-button>
              </div>
              <el-table :data="detectionTasks" stripe size="small" max-height="300">
                <el-table-column prop="operation" label="操作" width="120">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.operation === 'start_detection' ? 'success' : 'warning'">
                      {{ row.operation === 'start_detection' ? '启动检测' : '停止检测' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="status" label="状态" width="100">
                  <template #default="{ row }">
                    <el-tag size="small" :type="getTaskStatusType(row.status)">
                      {{ getTaskStatusLabel(row.status) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="created_at" label="时间" width="160">
                  <template #default="{ row }">
                    {{ formatTime(row.created_at) }}
                  </template>
                </el-table-column>
                <el-table-column prop="result" label="结果" min-width="150">
                  <template #default="{ row }">
                    <span v-if="row.result" class="result-text">{{ row.result }}</span>
                    <span v-else-if="row.error" class="error-text">{{ row.error }}</span>
                    <span v-else>-</span>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <!-- 设备控制对话框 -->
    <el-dialog v-model="controlDialogVisible" title="设备控制" width="500px">
      <el-form :model="controlForm" label-width="100px">
        <el-form-item label="控制命令">
          <el-select v-model="controlForm.command" placeholder="选择命令" style="width: 100%;">
            <el-option label="重启设备" value="restart" />
            <el-option label="重置设备" value="reset" />
            <el-option label="配置更新" value="config" />
          </el-select>
        </el-form-item>
        <el-form-item label="原因">
          <el-input v-model="controlForm.reason" type="textarea" placeholder="输入控制原因" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="controlDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="sendControlCommand" :loading="controlLoading">
          发送
        </el-button>
      </template>
    </el-dialog>

    <!-- 绑定路口对话框 -->
    <el-dialog v-model="showBindDialog" title="绑定路口" width="500px">
      <el-form :model="bindForm" label-width="100px">
        <el-form-item label="路口ID" required>
          <el-select
            v-model="bindForm.intersection_id"
            placeholder="选择路口"
            filterable
            style="width: 100%;"
          >
            <el-option
              v-for="item in availableIntersections"
              :key="item.id"
              :label="item.name || item.id"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="角色">
          <el-radio-group v-model="bindForm.role">
            <el-radio label="primary">主控</el-radio>
            <el-radio label="secondary">副控</el-radio>
            <el-radio label="backup">备份</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showBindDialog = false">取消</el-button>
        <el-button type="primary" @click="handleBindIntersection" :loading="bindLoading">
          绑定
        </el-button>
      </template>
    </el-dialog>

    <!-- 添加流对话框 -->
    <el-dialog v-model="showStreamDialog" title="添加视频流" width="500px">
      <el-form :model="streamForm" label-width="100px">
        <el-form-item label="流ID" required>
          <el-input v-model="streamForm.stream_id" placeholder="输入流ID" />
        </el-form-item>
        <el-form-item label="播放后缀">
          <el-input v-model="streamForm.stream_name" placeholder="可选，作为 MediaMTX 播放路径后缀" />
        </el-form-item>
        <el-form-item label="路口ID">
          <el-select v-model="streamForm.intersection_id" placeholder="选择路口" clearable style="width: 100%;">
            <el-option
              v-for="item in selectedDevice?.managed_intersections || []"
              :key="item.intersection_id"
              :label="item.intersection_name || item.intersection_id"
              :value="item.intersection_id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="位置">
          <el-input v-model="streamForm.position" placeholder="如: 北向南" />
        </el-form-item>
        <el-form-item label="RTSP地址" required>
          <el-input v-model="streamForm.rtsp_url" placeholder="rtsp://..." />
        </el-form-item>
        <el-form-item label="分辨率">
          <el-input v-model="streamForm.resolution" placeholder="如: 1920x1080" />
        </el-form-item>
        <el-form-item label="帧率">
          <el-input-number v-model="streamForm.fps" :min="1" :max="60" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showStreamDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreateStream" :loading="streamLoading">
          添加
        </el-button>
      </template>
    </el-dialog>

    <!-- 视频预览对话框 -->
    <el-dialog v-model="previewDialogVisible" :title="`视频预览 - ${previewingStream?.stream_name || previewingStream?.stream_id}`" width="800px">
      <div v-loading="previewLoading" class="video-preview">
        <video
          v-if="hlsUrl"
          ref="previewVideo"
          controls
          muted
          autoplay
          playsinline
        ></video>
        <div v-else class="preview-placeholder">
          <el-icon :size="64" color="#909399"><VideoCamera /></el-icon>
          <p>视频加载中...</p>
          <p v-if="hlsError" class="hint">{{ hlsError }}</p>
        </div>
      </div>
    </el-dialog>

    <!-- 道路映射对话框 -->
    <el-dialog v-model="showRoadMappingDialog" :title="roadMappingForm.id ? '编辑道路映射' : '添加道路映射'" width="600px">
      <el-form :model="roadMappingForm" label-width="120px">
        <el-form-item label="路口" required>
          <el-select
            v-model="roadMappingForm.intersection_id"
            placeholder="选择路口"
            style="width: 100%;"
            :disabled="!!roadMappingForm.id"
          >
            <el-option
              v-for="item in selectedDevice?.managed_intersections || []"
              :key="item.intersection_id"
              :label="item.intersection_name || item.intersection_id"
              :value="item.intersection_id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="系统道路" required>
          <el-select
            v-model="roadMappingForm.road_id"
            placeholder="选择系统道路"
            style="width: 100%;"
            filterable
          >
            <el-option
              v-for="item in availableRoads"
              :key="item.road_id"
              :label="`${item.road_name || item.road_id} (${item.intersection_name || item.intersection_id})`"
              :value="item.road_id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="开发板道路标识" required>
          <el-input
            v-model="roadMappingForm.device_road_key"
            placeholder="开发板使用的道路标识，如 R1, N, 北向南"
          />
          <div class="form-tip">请输入开发板在上报数据时使用的道路标识名称</div>
        </el-form-item>
        <el-form-item label="方向">
          <el-select v-model="roadMappingForm.direction" placeholder="选择方向" style="width: 100%;">
            <el-option label="A→B" value="A→B" />
            <el-option label="B→A" value="B→A" />
            <el-option label="双向" value="bidirectional" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="roadMappingForm.description" type="textarea" placeholder="备注说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRoadMappingDialog = false">取消</el-button>
        <el-button type="primary" @click="handleSaveRoadMapping" :loading="roadMappingLoading">
          保存
        </el-button>
      </template>
    </el-dialog>

    <!-- OTA 升级对话框 -->
    <el-dialog v-model="showOtaDialog" title="创建OTA升级任务" width="500px">
      <el-form :model="otaForm" label-width="100px">
        <el-form-item label="设备ID">
          <el-input :value="selectedDevice?.id" disabled />
        </el-form-item>
        <el-form-item label="当前版本">
          <el-input :value="selectedDevice?.firmware_version || selectedDevice?.software_version || '未知'" disabled />
        </el-form-item>
        <el-form-item label="目标版本" required>
          <el-input v-model="otaForm.target_version" placeholder="输入目标固件版本" />
        </el-form-item>
        <el-form-item label="固件URL" required>
          <el-input v-model="otaForm.firmware_url" placeholder="http://example.com/firmware.bin" />
        </el-form-item>
        <el-form-item label="SHA256" required>
          <el-input v-model="otaForm.sha256" placeholder="输入64位SHA256校验值" />
        </el-form-item>
        <el-form-item label="升级说明">
          <el-input v-model="otaForm.description" type="textarea" placeholder="本次升级的变更说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showOtaDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreateOtaTask" :loading="otaLoading">
          创建任务
        </el-button>
      </template>
    </el-dialog>

    <!-- OTA 详情对话框 -->
    <el-dialog v-model="showOtaDetailDialog" title="OTA升级详情" width="600px">
      <el-descriptions :column="2" border v-if="selectedOtaTask">
        <el-descriptions-item label="任务ID">{{ selectedOtaTask.task_id }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="getOtaStatusType(selectedOtaTask.status)">
            {{ getOtaStatusLabel(selectedOtaTask.status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="目标版本">{{ selectedOtaTask.target_version || selectedOtaTask.version }}</el-descriptions-item>
        <el-descriptions-item label="当前版本">{{ selectedOtaTask.current_version || selectedDevice?.firmware_version || '-' }}</el-descriptions-item>
        <el-descriptions-item label="进度" :span="2">
          <el-progress :percentage="selectedOtaTask.progress || 0" :stroke-width="15" />
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatTime(selectedOtaTask.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ formatTime(selectedOtaTask.started_at) }}</el-descriptions-item>
        <el-descriptions-item label="完成时间">{{ formatTime(selectedOtaTask.completed_at) }}</el-descriptions-item>
        <el-descriptions-item label="升级说明" :span="2">{{ selectedOtaTask.description || '-' }}</el-descriptions-item>
        <el-descriptions-item label="错误信息" :span="2" v-if="selectedOtaTask.error">
          <span style="color: #f56c6c;">{{ selectedOtaTask.error }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Refresh, Cpu, CircleCheck, CircleClose, Warning, VideoCamera,
  TrendCharts, Odometer, Coin, Timer, UploadFilled, DataLine,
  VideoPlay, VideoPause
} from '@element-plus/icons-vue'
import Line from '@/components/Charts/Line.vue'
import {
  getDeviceList, getDeviceStatistics, getDevice, deleteDevice,
  getDeviceIntersections, bindIntersectionToDevice, unbindIntersection,
  getDeviceStreams, createDeviceStream, updateDeviceStream, deleteDeviceStream,
  getDeviceLogs, controlDevice, startStream, stopStream, getIntersections,
  getDeviceRoadMappings, createDeviceRoadMapping, updateDeviceRoadMapping,
  deleteDeviceRoadMapping, getAvailableRoadsForDevice, getHlsUrl,
  otaUpdate, getDeviceOtaTasks, getDeviceRuntimeLogs
} from '@/api/device'
import { operateDevice, getDeviceOperationTasks } from '@/api/deviceOps'

// 图标组件
const iconComponents = {
  Refresh,
  Cpu,
  CircleCheck,
  CircleClose,
  Warning,
  VideoCamera,
  TrendCharts,
  Odometer,
  Coin,
  Timer,
  UploadFilled,
  DataLine,
  VideoPlay,
  VideoPause
}

// 数据
const loading = ref(false)
const devices = ref([])
const statistics = ref({ total: 0, online_count: 0, offline_count: 0, error_count: 0 })

// 运维指标（写死数据用于展示）
const operationMetrics = ref({
  onlineRate: 95,
  rtspStreamCount: 24,
  totalInferenceFps: 480,
  trafficDataCount: 12580
})

// CPU使用率图表数据
const cpuChartData = ref({
  current: 42,
  history: [38, 42, 45, 40, 43, 41, 42, 39, 44, 41, 43, 42]
})
const cpuChartOption = computed(() => ({
  tooltip: {
    trigger: 'axis',
    formatter: '{b}: {c}%'
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '3%',
    top: '10px',
    containLabel: true
  },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: ['00:00', '02:00', '04:00', '06:00', '08:00', '10:00', '12:00', '14:00', '16:00', '18:00', '20:00', '22:00'],
    axisLine: { lineStyle: { color: '#e0e0e0' } },
    axisLabel: { color: '#666', fontSize: 10 }
  },
  yAxis: {
    type: 'value',
    min: 0,
    max: 100,
    axisLabel: { formatter: '{value}%', color: '#666' },
    splitLine: { lineStyle: { color: '#f0f0f0' } }
  },
  series: [{
    name: 'CPU使用率',
    type: 'line',
    smooth: true,
    symbol: 'circle',
    symbolSize: 6,
    data: cpuChartData.value.history,
    lineStyle: { color: '#e6a23c', width: 2 },
    itemStyle: { color: '#e6a23c' },
    areaStyle: {
      color: {
        type: 'linear',
        x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [
          { offset: 0, color: 'rgba(230, 162, 60, 0.3)' },
          { offset: 1, color: 'rgba(230, 162, 60, 0.05)' }
        ]
      }
    }
  }]
}))

// 内存使用率图表数据
const memoryChartData = ref({
  current: 58,
  history: [55, 58, 60, 56, 59, 57, 58, 55, 61, 58, 59, 58]
})
const memoryChartOption = computed(() => ({
  tooltip: {
    trigger: 'axis',
    formatter: '{b}: {c}%'
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '3%',
    top: '10px',
    containLabel: true
  },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: ['00:00', '02:00', '04:00', '06:00', '08:00', '10:00', '12:00', '14:00', '16:00', '18:00', '20:00', '22:00'],
    axisLine: { lineStyle: { color: '#e0e0e0' } },
    axisLabel: { color: '#666', fontSize: 10 }
  },
  yAxis: {
    type: 'value',
    min: 0,
    max: 100,
    axisLabel: { formatter: '{value}%', color: '#666' },
    splitLine: { lineStyle: { color: '#f0f0f0' } }
  },
  series: [{
    name: '内存使用率',
    type: 'line',
    smooth: true,
    symbol: 'circle',
    symbolSize: 6,
    data: memoryChartData.value.history,
    lineStyle: { color: '#67c23a', width: 2 },
    itemStyle: { color: '#67c23a' },
    areaStyle: {
      color: {
        type: 'linear',
        x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [
          { offset: 0, color: 'rgba(103, 194, 58, 0.3)' },
          { offset: 1, color: 'rgba(103, 194, 58, 0.05)' }
        ]
      }
    }
  }]
}))

const filterStatus = ref('')
const searchKeyword = ref('')
const selectedDevice = ref(null)
const detailDrawerVisible = ref(false)
const controlDialogVisible = ref(false)
const controlLoading = ref(false)
const showBindDialog = ref(false)
const bindLoading = ref(false)
const showStreamDialog = ref(false)
const streamLoading = ref(false)
const previewDialogVisible = ref(false)
const previewingStream = ref(null)
const previewLoading = ref(false)
const previewVideo = ref(null)
const hlsUrl = ref('')
const hlsError = ref('')
const deviceLogs = ref([])
const availableIntersections = ref([])

// 道路映射相关
const showRoadMappingDialog = ref(false)
const roadMappingLoading = ref(false)
const roadMappings = ref([])
const availableRoads = ref([])
const roadMappingForm = reactive({
  id: '',
  intersection_id: '',
  road_id: '',
  device_road_key: '',
  direction: '',
  description: ''
})

// OTA 升级相关
const showOtaDialog = ref(false)
const showOtaDetailDialog = ref(false)
const otaLoading = ref(false)
const otaTasks = ref([])
const selectedOtaTask = ref(null)
const otaForm = reactive({
  target_version: '',
  firmware_url: '',
  sha256: '',
  description: ''
})

// 运行日志相关
const runtimeLogLoading = ref(false)
const runtimeLogs = ref([])
const logLevelFilter = ref('')

// 检测控制相关
const detectionLoading = ref(false)
const detectionTasks = ref([])
const detectionLoading2 = ref(false)
const detectionStatus = ref('stopped') // stopped, starting, running, stopping
const selectedIntersection = ref('')

// 表单
const controlForm = reactive({
  command: 'restart',
  reason: ''
})

const bindForm = reactive({
  intersection_id: '',
  role: 'primary'
})

const streamForm = reactive({
  stream_id: '',
  stream_name: '',
  intersection_id: '',
  position: '',
  rtsp_url: '',
  resolution: '',
  fps: 25
})

// 计算属性
const filteredDevices = computed(() => {
  let result = devices.value

  if (filterStatus.value) {
    result = result.filter(d => d.status === filterStatus.value)
  }

  if (searchKeyword.value) {
    const keyword = searchKeyword.value.toLowerCase()
    result = result.filter(d =>
      d.id.toLowerCase().includes(keyword) ||
      (d.device_name && d.device_name.toLowerCase().includes(keyword))
    )
  }

  return result
})

const serverHost = computed(() => {
  return window.location.hostname
})

// 过滤运行日志
const filteredRuntimeLogs = computed(() => {
  if (!logLevelFilter.value) {
    return runtimeLogs.value
  }
  return runtimeLogs.value.filter(log => log.level === logLevelFilter.value)
})

// 方法
const loadDevices = async () => {
  loading.value = true
  try {
    const [listRes, statsRes] = await Promise.all([
      getDeviceList({ limit: 100 }),
      getDeviceStatistics()
    ])

    devices.value = listRes.devices || listRes || []
    statistics.value = {
      total: listRes.total || 0,
      online_count: listRes.online_count || 0,
      offline_count: listRes.offline_count || 0,
      error_count: listRes.error_count || 0
    }

    if (statsRes) {
      statistics.value = { ...statistics.value, ...statsRes }
    }
  } catch (error) {
    console.error('加载设备列表失败:', error)
    ElMessage.error('加载设备列表失败')
  } finally {
    loading.value = false
  }
}

const loadDeviceDetail = async (deviceId) => {
  try {
    const res = await getDevice(deviceId)
    selectedDevice.value = res
  } catch (error) {
    console.error('加载设备详情失败:', error)
  }
}

const loadDeviceLogs = async () => {
  if (!selectedDevice.value) return
  try {
    const res = await getDeviceLogs(selectedDevice.value.id, { limit: 50 })
    deviceLogs.value = res.logs || []
  } catch (error) {
    console.error('加载通信日志失败:', error)
  }
}

const loadAvailableIntersections = async () => {
  try {
    const res = await getIntersections({ limit: 100 })
    // 处理两种响应格式：数组或对象
    if (Array.isArray(res)) {
      availableIntersections.value = res
    } else if (res && res.intersections) {
      availableIntersections.value = res.intersections
    } else {
      availableIntersections.value = []
    }
  } catch (error) {
    console.error('加载路口列表失败:', error)
  }
}

const openDetail = async (row) => {
  selectedDevice.value = row
  detailDrawerVisible.value = true
  // 初始化检测状态
  detectionStatus.value = 'stopped'
  selectedIntersection.value = ''
  await Promise.all([
    loadDeviceDetail(row.id),
    loadDeviceLogs(),
    loadRoadMappings(),
    loadOtaTasks(),
    loadRuntimeLogs(),
    loadDetectionTasks()
  ])
}

const handleRowClick = (row) => {
  openDetail(row)
}

const openControl = (row) => {
  selectedDevice.value = row
  controlForm.command = 'restart'
  controlForm.reason = ''
  controlDialogVisible.value = true
}

const sendControlCommand = async () => {
  if (!selectedDevice.value) return

  controlLoading.value = true
  try {
    await controlDevice(selectedDevice.value.id, {
      command: controlForm.command,
      reason: controlForm.reason,
      target: 'all'
    })
    ElMessage.success('控制命令已发送')
    controlDialogVisible.value = false
  } catch (error) {
    console.error('发送控制命令失败:', error)
    ElMessage.error('发送控制命令失败')
  } finally {
    controlLoading.value = false
  }
}

const confirmDelete = async (row) => {
  try {
    await ElMessageBox.confirm(`确定要删除设备 ${row.id} 吗?`, '提示', {
      type: 'warning'
    })

    await deleteDevice(row.id)
    ElMessage.success('设备已删除')
    loadDevices()
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除设备失败:', error)
      ElMessage.error('删除设备失败')
    }
  }
}

const handleBindIntersection = async () => {
  if (!bindForm.intersection_id) {
    ElMessage.warning('请选择路口')
    return
  }

  bindLoading.value = true
  try {
    // 获取选中的路口对象以传递名称
    const selectedIntersection = availableIntersections.value.find(
      item => item.id === bindForm.intersection_id
    )
    
    await bindIntersectionToDevice(selectedDevice.value.id, {
      intersection_id: bindForm.intersection_id,
      role: bindForm.role,
      intersection_name: selectedIntersection?.name || bindForm.intersection_id
    })
    ElMessage.success('路口绑定成功')
    showBindDialog.value = false
    await loadDeviceDetail(selectedDevice.value.id)
    bindForm.intersection_id = ''
    bindForm.role = 'primary'
  } catch (error) {
    console.error('绑定路口失败:', error)
    ElMessage.error('绑定路口失败')
  } finally {
    bindLoading.value = false
  }
}

const handleUnbindIntersection = async (row) => {
  try {
    await ElMessageBox.confirm(`确定要解绑路口 ${row.intersection_id} 吗?`, '提示', {
      type: 'warning'
    })

    await unbindIntersection(selectedDevice.value.id, row.intersection_id)
    ElMessage.success('路口已解绑')
    await loadDeviceDetail(selectedDevice.value.id)
  } catch (error) {
    if (error !== 'cancel') {
      console.error('解绑路口失败:', error)
      ElMessage.error('解绑路口失败')
    }
  }
}

const handleCreateStream = async () => {
  if (!streamForm.stream_id || !streamForm.rtsp_url) {
    ElMessage.warning('请填写流ID和RTSP地址')
    return
  }

  streamLoading.value = true
  try {
    await createDeviceStream(selectedDevice.value.id, streamForm)
    ElMessage.success('视频流添加成功')
    showStreamDialog.value = false
    await loadDeviceDetail(selectedDevice.value.id)
    resetStreamForm()
  } catch (error) {
    console.error('添加视频流失败:', error)
    ElMessage.error('添加视频流失败')
  } finally {
    streamLoading.value = false
  }
}

const resetStreamForm = () => {
  streamForm.stream_id = ''
  streamForm.stream_name = ''
  streamForm.intersection_id = ''
  streamForm.position = ''
  streamForm.rtsp_url = ''
  streamForm.resolution = ''
  streamForm.fps = 25
}

const toggleStream = async (row, start) => {
  try {
    if (start) {
      await startStream(row.stream_id)
      ElMessage.success(`流 ${row.stream_id} 已启动`)
    } else {
      await stopStream(row.stream_id)
      ElMessage.success(`流 ${row.stream_id} 已停止`)
    }
    await loadDeviceDetail(selectedDevice.value.id)
  } catch (error) {
    console.error('切换流状态失败:', error)
    ElMessage.error('操作失败')
  }
}

const copyRtsp = (url) => {
  navigator.clipboard.writeText(url).then(() => {
    ElMessage.success('RTSP 地址已复制')
  }).catch(() => {
    ElMessage.error('复制失败')
  })
}

const previewStream = (row) => {
  previewingStream.value = row
  previewDialogVisible.value = true
  loadHlsUrl(row)
}

const loadHlsUrl = async (stream) => {
  previewLoading.value = true
  hlsUrl.value = ''
  hlsError.value = ''
  
  try {
    // 先确保流已启动
    if (stream.status !== 'active') {
      await startStream(stream.stream_id)
    }
    
    // 获取 HLS URL
    const res = await getHlsUrl(stream.stream_id)
    if (res?.url) {
      hlsUrl.value = res.url
      // 等待 video 元素挂载后设置 src
      setTimeout(() => {
        if (previewVideo.value) {
          previewVideo.value.src = res.url
          previewVideo.value.play().catch(e => console.warn('播放失败:', e))
        }
      }, 100)
    } else {
      hlsError.value = '无法获取视频地址'
    }
  } catch (error) {
    console.error('加载 HLS 失败:', error)
    hlsError.value = '视频加载失败'
  } finally {
    previewLoading.value = false
  }
}

// ==================== 道路映射方法 ====================

const loadRoadMappings = async () => {
  if (!selectedDevice.value) return
  roadMappingLoading.value = true
  try {
    const res = await getDeviceRoadMappings(selectedDevice.value.id)
    roadMappings.value = res.mappings || []
  } catch (error) {
    console.error('加载道路映射失败:', error)
    roadMappings.value = []
  } finally {
    roadMappingLoading.value = false
  }
}

const loadAvailableRoads = async (intersectionId) => {
  if (!selectedDevice.value) return
  try {
    const res = await getAvailableRoadsForDevice(selectedDevice.value.id, intersectionId)
    availableRoads.value = res.roads || []
  } catch (error) {
    console.error('加载可用道路失败:', error)
    availableRoads.value = []
  }
}

const openRoadMappingDialog = async () => {
  if (!selectedDevice.value?.managed_intersections?.length) {
    ElMessage.warning('请先绑定路口后再配置道路映射')
    return
  }
  // 重置表单
  roadMappingForm.id = ''
  roadMappingForm.intersection_id = selectedDevice.value.managed_intersections[0]?.intersection_id || ''
  roadMappingForm.road_id = ''
  roadMappingForm.device_road_key = ''
  roadMappingForm.direction = ''
  roadMappingForm.description = ''
  showRoadMappingDialog.value = true
  // 加载可用道路
  await loadAvailableRoads(roadMappingForm.intersection_id)
}

const openEditRoadMappingDialog = async (row) => {
  roadMappingForm.id = row.id
  roadMappingForm.intersection_id = row.intersection_id
  roadMappingForm.road_id = row.road_id
  roadMappingForm.device_road_key = row.device_road_key
  roadMappingForm.direction = row.direction || ''
  roadMappingForm.description = row.description || ''
  showRoadMappingDialog.value = true
  // 加载可用道路
  await loadAvailableRoads(row.intersection_id)
}

const handleSaveRoadMapping = async () => {
  if (!roadMappingForm.intersection_id) {
    ElMessage.warning('请选择路口')
    return
  }
  if (!roadMappingForm.road_id) {
    ElMessage.warning('请选择系统道路')
    return
  }
  if (!roadMappingForm.device_road_key) {
    ElMessage.warning('请输入开发板道路标识')
    return
  }

  roadMappingLoading.value = true
  try {
    if (roadMappingForm.id) {
      // 更新
      await updateDeviceRoadMapping(selectedDevice.value.id, roadMappingForm.id, {
        device_road_key: roadMappingForm.device_road_key,
        direction: roadMappingForm.direction || undefined,
        description: roadMappingForm.description || undefined
      })
      ElMessage.success('道路映射更新成功')
    } else {
      // 创建
      await createDeviceRoadMapping(selectedDevice.value.id, {
        intersection_id: roadMappingForm.intersection_id,
        road_id: roadMappingForm.road_id,
        device_road_key: roadMappingForm.device_road_key,
        direction: roadMappingForm.direction || undefined,
        description: roadMappingForm.description || undefined
      })
      ElMessage.success('道路映射创建成功')
    }
    showRoadMappingDialog.value = false
    await loadRoadMappings()
  } catch (error) {
    console.error('保存道路映射失败:', error)
    ElMessage.error('保存道路映射失败')
  } finally {
    roadMappingLoading.value = false
  }
}

const handleDeleteRoadMapping = async (row) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除道路映射吗？\n路口: ${row.intersection_id}\n开发板标识: ${row.device_road_key}\n系统道路: ${row.road_id}`,
      '提示',
      { type: 'warning' }
    )

    await deleteDeviceRoadMapping(selectedDevice.value.id, row.id)
    ElMessage.success('道路映射已删除')
    await loadRoadMappings()
  } catch (error) {
    if (error !== 'cancel') {
      console.error('删除道路映射失败:', error)
      ElMessage.error('删除道路映射失败')
    }
  }
}

// ==================== OTA 升级方法 ====================

const loadOtaTasks = async () => {
  if (!selectedDevice.value) return
  otaLoading.value = true
  try {
    const res = await getDeviceOtaTasks(selectedDevice.value.id)
    otaTasks.value = res.tasks || []
  } catch (error) {
    console.error('加载OTA任务失败:', error)
    otaTasks.value = []
  } finally {
    otaLoading.value = false
  }
}

const openOtaDialog = () => {
  otaForm.target_version = ''
  otaForm.firmware_url = ''
  otaForm.sha256 = ''
  otaForm.description = ''
  showOtaDialog.value = true
}

const handleCreateOtaTask = async () => {
  if (!otaForm.target_version) {
    ElMessage.warning('请输入目标版本')
    return
  }
  if (!otaForm.firmware_url) {
    ElMessage.warning('请输入固件URL')
    return
  }
  if (!/^[0-9a-fA-F]{64}$/.test(otaForm.sha256)) {
    ElMessage.warning('请输入64位SHA256校验值')
    return
  }

  otaLoading.value = true
  try {
    await otaUpdate({
      device_id: selectedDevice.value.id,
      target_version: otaForm.target_version,
      firmware_url: otaForm.firmware_url,
      sha256: otaForm.sha256.toLowerCase(),
      description: otaForm.description || undefined
    })
    ElMessage.success('OTA升级任务已创建')
    showOtaDialog.value = false
    await loadOtaTasks()
  } catch (error) {
    console.error('创建OTA任务失败:', error)
    ElMessage.error('创建OTA任务失败')
  } finally {
    otaLoading.value = false
  }
}

const viewOtaDetail = (row) => {
  selectedOtaTask.value = row
  showOtaDetailDialog.value = true
}

const getOtaStatusLabel = (status) => {
  const labels = {
    pending: '待处理',
    downloading: '下载中',
    verifying: '验证中',
    installing: '安装中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消'
  }
  return labels[status] || status
}

const getOtaStatusType = (status) => {
  const types = {
    pending: 'info',
    downloading: 'warning',
    verifying: 'warning',
    installing: 'warning',
    completed: 'success',
    failed: 'danger',
    cancelled: 'info'
  }
  return types[status] || 'info'
}

// ==================== 运行日志方法 ====================

const loadRuntimeLogs = async () => {
  if (!selectedDevice.value) return
  runtimeLogLoading.value = true
  try {
    const res = await getDeviceRuntimeLogs(selectedDevice.value.id)
    runtimeLogs.value = res.logs || []
  } catch (error) {
    console.error('加载运行日志失败:', error)
    runtimeLogs.value = []
  } finally {
    runtimeLogLoading.value = false
  }
}

// ==================== 检测控制方法 ====================

const loadDetectionTasks = async () => {
  if (!selectedDevice.value) return
  detectionLoading2.value = true
  try {
    const res = await getDeviceOperationTasks(selectedDevice.value.id, 20)
    detectionTasks.value = (res || []).filter(t =>
      t.operation === 'start_detection' || t.operation === 'stop_detection'
    )
    // 根据最新任务更新状态
    if (detectionTasks.value.length > 0) {
      const latest = detectionTasks.value[0]
      if (latest.operation === 'start_detection' && latest.status === 'completed') {
        detectionStatus.value = 'running'
      } else if (latest.operation === 'stop_detection' && latest.status === 'completed') {
        detectionStatus.value = 'stopped'
      } else if (latest.status === 'pending' || latest.status === 'sending' || latest.status === 'executing') {
        detectionStatus.value = latest.operation === 'start_detection' ? 'starting' : 'stopping'
      }
    }
  } catch (error) {
    console.error('加载检测任务失败:', error)
    detectionTasks.value = []
  } finally {
    detectionLoading2.value = false
  }
}

const handleStartDetection = async () => {
  if (!selectedDevice.value) return
  detectionLoading.value = true
  detectionStatus.value = 'starting'
  try {
    await operateDevice(selectedDevice.value.id, {
      operation: 'start_detection',
      params: selectedIntersection.value ? { intersection_id: selectedIntersection.value } : {}
    })
    ElMessage.success('启动检测命令已下发')
    await loadDetectionTasks()
  } catch (error) {
    console.error('启动检测失败:', error)
    ElMessage.error('启动检测失败')
    detectionStatus.value = 'stopped'
  } finally {
    detectionLoading.value = false
  }
}

const handleStopDetection = async () => {
  if (!selectedDevice.value) return
  detectionLoading.value = true
  detectionStatus.value = 'stopping'
  try {
    await operateDevice(selectedDevice.value.id, {
      operation: 'stop_detection',
      params: selectedIntersection.value ? { intersection_id: selectedIntersection.value } : {}
    })
    ElMessage.success('停止检测命令已下发')
    await loadDetectionTasks()
  } catch (error) {
    console.error('停止检测失败:', error)
    ElMessage.error('停止检测失败')
    detectionStatus.value = 'running'
  } finally {
    detectionLoading.value = false
  }
}

const detectionStatusText = computed(() => {
  const texts = {
    stopped: '已停止',
    starting: '启动中...',
    running: '检测中',
    stopping: '停止中...'
  }
  return texts[detectionStatus.value] || '未知'
})

const detectionStatusType = computed(() => {
  const types = {
    stopped: 'info',
    starting: 'warning',
    running: 'success',
    stopping: 'warning'
  }
  return types[detectionStatus.value] || 'info'
})

const getTaskStatusLabel = (status) => {
  const labels = {
    pending: '待处理',
    sending: '下发中',
    executing: '执行中',
    completed: '已完成',
    failed: '失败'
  }
  return labels[status] || status
}

const getTaskStatusType = (status) => {
  const types = {
    pending: 'info',
    sending: 'warning',
    executing: 'warning',
    completed: 'success',
    failed: 'danger'
  }
  return types[status] || 'info'
}

const handleSearch = () => {
  // 搜索时会自动通过计算属性过滤
}

// 工具函数
const getDeviceTypeLabel = (type) => {
  const types = {
    traffic_controller: '交通控制器',
    rtsp_gateway: 'RTSP网关',
    hybrid: '混合型'
  }
  return types[type] || type
}

const getStatusLabel = (status) => {
  const labels = {
    online: '在线',
    offline: '离线',
    error: '异常',
    maintenance: '维护中'
  }
  return labels[status] || status
}

const getStatusType = (status) => {
  const types = {
    online: 'success',
    offline: 'info',
    error: 'danger',
    maintenance: 'warning'
  }
  return types[status] || 'info'
}

const getStreamStatusLabel = (status) => {
  const labels = {
    active: '活跃',
    inactive: '未激活',
    error: '异常',
    connecting: '连接中',
    unknown: '未知'
  }
  return labels[status] || status
}

const getStreamStatusType = (status) => {
  const types = {
    active: 'success',
    inactive: 'info',
    error: 'danger',
    connecting: 'warning',
    unknown: 'info'
  }
  return types[status] || 'info'
}

const getLogTypeLabel = (type) => {
  const labels = {
    signal: '信号',
    sensor: '传感器',
    heartbeat: '心跳',
    config: '配置',
    error: '错误',
    ota: 'OTA'
  }
  return labels[type] || type
}

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  return new Date(timestamp).toLocaleString('zh-CN')
}

const formatUptime = (seconds) => {
  if (!seconds) return '-'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  return `${hours}小时${minutes}分钟`
}

// 定时刷新
let refreshTimer = null

onMounted(() => {
  loadDevices()
  loadAvailableIntersections()

  // 每30秒刷新一次
  refreshTimer = setInterval(loadDevices, 30000)
})

// 监听道路映射对话框的路口选择变化
watch(() => roadMappingForm.intersection_id, async (newVal) => {
  if (newVal && showRoadMappingDialog.value && !roadMappingForm.id) {
    // 只有在添加模式（非编辑）且已打开对话框时才加载
    await loadAvailableRoads(newVal)
  }
})

onUnmounted(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
  }
})

// 监听预览对话框关闭，清理视频
watch(previewDialogVisible, (newVal) => {
  if (!newVal) {
    // 对话框关闭时清理
    if (previewVideo.value) {
      previewVideo.value.pause()
      previewVideo.value.src = ''
    }
    hlsUrl.value = ''
    hlsError.value = ''
  }
})
</script>

<style scoped>
.device-manage-container {
  padding: 20px;
  background-color: #f0f2f5;
}

.control-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 20px;
  align-items: center;
  background: #fff;
  padding: 16px;
  border-radius: 8px;
}

/* 统计卡片 */
.status-cards {
  margin-bottom: 20px;
}

/* 运维指标卡片 */
.metrics-cards {
  margin-bottom: 20px;
}

/* 图表行 */
.chart-row {
  margin-bottom: 20px;
}

.chart-card {
  height: 100%;
}

.chart-card :deep(.el-card__header) {
  padding: 12px 16px;
  border-bottom: 1px solid #ebeef5;
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  color: #303133;
}

.chart-wrapper {
  padding: 10px 0;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  margin-bottom: 20px;
  transition: all 0.3s ease;
}

.stat-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.stat-icon {
  width: 50px;
  height: 50px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
  color: #fff;
}

.stat-total .stat-icon {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
}

.stat-online .stat-icon {
  background: linear-gradient(135deg, #67c23a 0%, #85ce61 100%);
}

.stat-offline .stat-icon {
  background: linear-gradient(135deg, #909399 0%, #a6a9ad 100%);
}

.stat-error .stat-icon {
  background: linear-gradient(135deg, #f56c6c 0%, #f78989 100%);
}

/* 运维指标卡片样式 */
.stat-rate .stat-icon {
  background: linear-gradient(135deg, #409eff 0%, #66b1ff 100%);
}

.stat-cpu .stat-icon {
  background: linear-gradient(135deg, #e6a23c 0%, #ebb563 100%);
}

.stat-memory .stat-icon {
  background: linear-gradient(135deg, #9c27b0 0%, #ba68c8 100%);
}

.stat-stream .stat-icon {
  background: linear-gradient(135deg, #00bcd4 0%, #26c6da 100%);
}

.stat-fps .stat-icon {
  background: linear-gradient(135deg, #ff5722 0%, #ff8a65 100%);
}

.stat-ota .stat-icon {
  background: linear-gradient(135deg, #8bc34a 0%, #aed581 100%);
}

.stat-uptime .stat-icon {
  background: linear-gradient(135deg, #795548 0%, #a1887f 100%);
}

.stat-traffic .stat-icon {
  background: linear-gradient(135deg, #607d8b 0%, #90a4ae 100%);
}

.stat-content {
  flex: 1;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

/* 设备列表 */
.device-list-card {
  background: #fff;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

/* 视频预览 */
.video-preview {
  width: 100%;
  aspect-ratio: 16/9;
  background: #000;
  border-radius: 8px;
  overflow: hidden;
}

.preview-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
}

.preview-placeholder .hint {
  font-size: 12px;
  color: #606266;
  margin-top: 8px;
}

/* RTSP 地址单元格 */
.rtsp-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rtsp-url {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: monospace;
  font-size: 12px;
  color: #606266;
}

/* 表单提示 */
.form-tip {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
  line-height: 1.4;
}

/* 运行日志样式 */
.log-container {
  background: #1e1e1e;
  border-radius: 8px;
  padding: 12px;
  max-height: 400px;
  overflow-y: auto;
  font-family: 'Consolas', 'Monaco', monospace;
}

.log-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.log-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 6px 8px;
  border-radius: 4px;
  font-size: 13px;
  line-height: 1.4;
}

.log-item.log-info {
  background: rgba(64, 158, 255, 0.1);
}

.log-item.log-warning {
  background: rgba(230, 162, 60, 0.1);
}

.log-item.log-error {
  background: rgba(245, 108, 108, 0.1);
}

.log-time {
  color: #909399;
  flex-shrink: 0;
}

.log-level {
  font-weight: bold;
  flex-shrink: 0;
  min-width: 70px;
}

.log-level.level-info {
  color: #409eff;
}

.log-level.level-warning {
  color: #e6a23c;
}

.log-level.level-error {
  color: #f56c6c;
}

.log-message {
  color: #e0e0e0;
  word-break: break-all;
}

.empty-state {
  text-align: center;
  color: #909399;
  padding: 40px 20px;
}

/* 响应式 */
@media (max-width: 768px) {
  .control-bar {
    flex-wrap: wrap;
  }

  .stat-card {
    margin-bottom: 10px;
  }
}

/* 检测控制样式 */
.detection-container {
  padding: 8px 0;
}

.detection-actions {
  display: flex;
  gap: 16px;
  justify-content: center;
  margin: 20px 0;
}

.detection-tasks {
  margin-top: 10px;
}

.result-text {
  font-size: 13px;
  color: #606266;
}

.error-text {
  font-size: 13px;
  color: #f56c6c;
}
</style>
