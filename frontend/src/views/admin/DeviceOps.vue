<template>
  <div class="device-ops-container">
    <!-- 顶部控制栏 -->
    <div class="control-bar">
      <el-button type="primary" :icon="Refresh" @click="loadDevices" :loading="loading">
        刷新
      </el-button>
      <el-button type="success" :icon="Plus" @click="showAddDialog = true">
        添加设备
      </el-button>
      <el-select
        v-model="filterStatus"
        placeholder="按状态筛选"
        clearable
        style="width: 150px;"
        @change="handleFilterChange"
      >
        <el-option label="全部" value="" />
        <el-option label="在线" value="online" />
        <el-option label="离线" value="offline" />
      </el-select>
      <el-select
        v-model="filterHealthLevel"
        placeholder="按健康等级筛选"
        clearable
        style="width: 150px;"
        @change="handleFilterChange"
      >
        <el-option label="优秀" value="excellent" />
        <el-option label="良好" value="good" />
        <el-option label="警告" value="warning" />
        <el-option label="危险" value="danger" />
        <el-option label="严重" value="critical" />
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
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card stat-total">
          <div class="stat-icon">
            <el-icon :size="28"><Cpu /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.total }}</div>
            <div class="stat-label">设备总数</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card stat-online">
          <div class="stat-icon">
            <el-icon :size="28"><CircleCheck /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.online_count }}</div>
            <div class="stat-label">在线设备</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card stat-offline">
          <div class="stat-icon">
            <el-icon :size="28"><CircleClose /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.offline_count }}</div>
            <div class="stat-label">离线设备</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card" :class="avgScoreClass">
          <div class="stat-icon">
            <el-icon :size="28"><DataAnalysis /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ healthSummary?.avg_health_score || 0 }}</div>
            <div class="stat-label">平均健康分</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card stat-intersection">
          <div class="stat-icon">
            <el-icon :size="28"><Location /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.intersection_count }}</div>
            <div class="stat-label">管理路口</div>
          </div>
        </div>
      </el-col>
      <el-col :xs="12" :sm="6" :md="4">
        <div class="stat-card stat-stream">
          <div class="stat-icon">
            <el-icon :size="28"><VideoCamera /></el-icon>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ statistics.stream_count }}</div>
            <div class="stat-label">视频流</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 系统资源概览 -->
    <el-row :gutter="20" class="resource-cards">
      <el-col :xs="24" :sm="8">
        <div class="resource-card">
          <div class="resource-header">
            <span class="resource-title">平均CPU使用率</span>
            <span class="resource-value" :class="getResourceClass(systemResources.avgCpu)">{{ systemResources.avgCpu }}%</span>
          </div>
          <el-progress
            :percentage="systemResources.avgCpu"
            :color="getResourceColor(systemResources.avgCpu)"
            :stroke-width="12"
            :show-text="false"
          />
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="resource-card">
          <div class="resource-header">
            <span class="resource-title">平均内存使用率</span>
            <span class="resource-value" :class="getResourceClass(systemResources.avgMemory)">{{ systemResources.avgMemory }}%</span>
          </div>
          <el-progress
            :percentage="systemResources.avgMemory"
            :color="getResourceColor(systemResources.avgMemory)"
            :stroke-width="12"
            :show-text="false"
          />
        </div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="resource-card">
          <div class="resource-header">
            <span class="resource-title">平均温度</span>
            <span class="resource-value" :class="getTempClass(systemResources.avgTemp)">{{ systemResources.avgTemp }}°C</span>
          </div>
          <el-progress
            :percentage="Math.min(100, systemResources.avgTemp)"
            :color="getTempColor(systemResources.avgTemp)"
            :stroke-width="12"
            :show-text="false"
          />
        </div>
      </el-col>
    </el-row>

    <!-- 健康等级分布 & 版本分布 -->
    <el-row :gutter="20" class="chart-cards">
      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <div class="card-header">
              <span>健康等级分布</span>
            </div>
          </template>
          <div class="health-distribution">
            <div v-for="item in healthDistribution" :key="item.level" class="dist-item">
              <div class="dist-label">
                <span class="dist-dot" :style="{ background: item.color }"></span>
                {{ item.label }}
              </div>
              <div class="dist-bar-wrapper">
                <div class="dist-bar" :style="{ width: item.percent + '%', background: item.color }"></div>
              </div>
              <div class="dist-count">{{ item.count }} ({{ item.percent }}%)</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <div class="card-header">
              <span>版本分布</span>
            </div>
          </template>
          <div class="version-list">
            <div v-for="item in versionDistribution" :key="item.version" class="version-item">
              <div class="version-info">
                <el-tag size="small">{{ item.version }}</el-tag>
                <span class="version-count">{{ item.count }} 台设备</span>
              </div>
              <el-progress
                :percentage="item.percent"
                :stroke-width="8"
                :show-text="false"
                style="width: 100px;"
              />
            </div>
            <div v-if="versionDistribution.length === 0" class="no-data">
              暂无版本数据
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 设备列表 -->
    <el-card class="device-list-card">
      <template #header>
        <div class="card-header">
          <span>设备列表</span>
        </div>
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
        <el-table-column label="健康评分" width="180">
          <template #default="{ row }">
            <div class="health-score-cell">
              <el-progress
                :percentage="row.health_score || 0"
                :color="getHealthColor(row.health_score)"
                :stroke-width="8"
                :show-text="false"
                style="width: 60px;"
              />
              <span class="score-value">{{ row.health_score || 0 }}</span>
              <el-tag :type="getHealthTagType(row.health_level)" size="small">
                {{ getHealthLabel(row.health_level) }}
              </el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="系统状态" width="200">
          <template #default="{ row }">
            <div class="system-status">
              <span class="status-item" title="CPU">
                <el-icon><Cpu /></el-icon>
                {{ row.cpu_usage || '-' }}%
              </span>
              <span class="status-item" title="内存">
                <el-icon><Monitor /></el-icon>
                {{ row.memory_usage || '-' }}%
              </span>
              <span class="status-item" title="温度">
                <el-icon><Odometer /></el-icon>
                {{ row.cpu_temp ? row.cpu_temp + '°C' : '-' }}
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="ip_address" label="IP地址" width="140" />
        <el-table-column label="管理路口" width="100">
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
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" size="small" link @click.stop="openDetail(row)">
              详情
            </el-button>
            <el-button type="success" size="small" link @click.stop="openControl(row)">
              控制
            </el-button>
            <el-button type="warning" size="small" link @click.stop="openOps(row)">
              运维
            </el-button>
            <el-button type="danger" size="small" link @click.stop="confirmDelete(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 设备详情抽屉 -->
    <el-drawer v-model="detailDrawerVisible" title="设备详情" size="650px" direction="rtl">
      <el-tabs v-if="selectedDevice" v-model="detailTab">
        <!-- 基本信息 -->
        <el-tab-pane label="基本信息" name="info">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="设备ID">{{ selectedDevice.id }}</el-descriptions-item>
            <el-descriptions-item label="设备名称">
              {{ selectedDevice.device_name || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="设备类型">
              {{ getDeviceTypeLabel(selectedDevice.device_type) }}
            </el-descriptions-item>
            <el-descriptions-item label="固件版本">
              {{ selectedDevice.firmware_version || '-' }}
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
            <el-descriptions-item label="信号强度">
              {{ selectedDevice.signal_strength ? `${selectedDevice.signal_strength} dBm` : '-' }}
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

          <!-- 健康评分卡片 -->
          <div class="health-card" v-if="selectedDeviceHealth">
            <h4>健康评分</h4>
            <div class="health-detail">
              <div class="health-score-display">
                <el-progress
                  type="circle"
                  :percentage="selectedDeviceHealth.score"
                  :color="getHealthColor(selectedDeviceHealth.score)"
                  :width="100"
                />
              </div>
              <div class="health-info">
                <div class="health-level">
                  等级: <el-tag :type="getHealthTagType(selectedDeviceHealth.level)" size="small">
                    {{ getHealthLabel(selectedDeviceHealth.level) }}
                  </el-tag>
                </div>
                <div class="health-issues" v-if="selectedDeviceHealth.issues?.length">
                  <div v-for="(issue, idx) in selectedDeviceHealth.issues" :key="idx">
                    <el-tag type="warning" size="small">{{ issue }}</el-tag>
                  </div>
                </div>
                <div v-else class="no-issues">
                  <el-icon color="#67C23A"><CircleCheck /></el-icon>
                  设备运行正常
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- 管理路口 -->
        <el-tab-pane label="管理路口" name="intersections">
          <div class="section-header">
            <span>路口列表</span>
            <el-button type="primary" size="small" @click="showBindDialog = true">
              绑定路口
            </el-button>
          </div>
          <el-table :data="selectedDevice.managed_intersections || []" stripe size="small">
            <el-table-column prop="intersection_id" label="路口ID" width="150" />
            <el-table-column prop="intersection_name" label="路口名称" />
            <el-table-column prop="role" label="角色" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.is_primary ? 'primary' : 'info'">
                  {{ row.role === 'primary' ? '主控' : row.role === 'secondary' ? '副控' : '备份' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">
                  {{ row.status === 'active' ? '活跃' : row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="80">
              <template #default="{ row }">
                <el-button type="danger" size="small" link @click="handleUnbindIntersection(row)">
                  解绑
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 视频流 -->
        <el-tab-pane label="视频流" name="streams">
          <div class="section-header">
            <span>视频流列表</span>
            <el-button type="primary" size="small" @click="openStreamDialog">
              添加流
            </el-button>
          </div>
          <el-table :data="selectedDevice.rtsp_streams || []" stripe size="small">
            <el-table-column prop="stream_id" label="流ID" width="120" />
            <el-table-column prop="stream_name" label="流名称" />
            <el-table-column prop="intersection_id" label="路口ID" width="100" />
            <el-table-column prop="status" label="状态" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">
                  {{ row.status === 'active' ? '活跃' : '停止' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="RTSP地址" min-width="150">
              <template #default="{ row }">
                <span class="rtsp-url">{{ row.rtsp_url || '未配置' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="120">
              <template #default="{ row }">
                <el-button type="primary" size="small" link @click="previewStream(row)">
                  预览
                </el-button>
              </template>
            </el-table-column>
          </el-table>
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
              当前检测状态: <strong>{{ detectionStatusText }}</strong>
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
                    <el-tag size="small" :type="getDetectionTaskStatusType(row.status)">
                      {{ getDetectionTaskStatusLabel(row.status) }}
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

        <el-tab-pane label="OTA升级" name="ota">
          <div class="section-header">
            <span>固件暂存任务</span>
            <div>
              <el-button size="small" @click="loadOtaTasks" :loading="otaLoading">刷新</el-button>
              <el-button type="primary" size="small" @click="openOtaDialog">创建任务</el-button>
            </div>
          </div>
          <el-alert
            title="板端下载固件后会先校验SHA256并暂存，不会直接覆盖运行目录"
            type="info"
            :closable="false"
            show-icon
            style="margin-bottom: 16px;"
          />
          <el-table :data="otaTasks" stripe size="small" v-loading="otaLoading">
            <el-table-column prop="target_version" label="目标版本" width="120" />
            <el-table-column prop="status" label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="getOtaStatusType(row.status)">
                  {{ getOtaStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="进度" width="110">
              <template #default="{ row }">
                <el-progress :percentage="row.progress || 0" :stroke-width="10" />
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="145">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="结果" min-width="120" show-overflow-tooltip>
              <template #default="{ row }">
                <span v-if="row.error" class="error-text">{{ row.error }}</span>
                <span v-else-if="row.result?.status">{{ getOtaResultLabel(row.result.status) }}</span>
                <span v-else>-</span>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <el-dialog v-model="otaDialogVisible" title="创建OTA暂存任务" width="520px">
      <el-form label-width="100px">
        <el-form-item label="设备ID">
          <el-input :model-value="selectedDevice?.id" disabled />
        </el-form-item>
        <el-form-item label="目标版本" required>
          <el-input v-model.trim="otaForm.target_version" placeholder="例如1.1.0" />
        </el-form-item>
        <el-form-item label="固件URL" required>
          <el-input v-model.trim="otaForm.firmware_url" placeholder="https://example.com/firmware.tar.gz" />
        </el-form-item>
        <el-form-item label="SHA256" required>
          <el-input v-model.trim="otaForm.sha256" maxlength="64" placeholder="64位SHA256校验值" />
        </el-form-item>
        <el-form-item label="升级说明">
          <el-input v-model.trim="otaForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="otaDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="createOtaTask" :loading="otaLoading">创建任务</el-button>
      </template>
    </el-dialog>

    <!-- 运维对话框 -->
    <el-dialog
      v-model="opsDialogVisible"
      :title="`运维操作 - ${currentDevice?.device_name || currentDevice?.id}`"
      width="680px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <div v-if="currentDevice" class="ops-dialog-body">
        <!-- 运维操作 5×2 -->
        <div class="ops-buttons-grid">
          <div
            v-for="op in availableOperations"
            :key="op.id"
            class="op-btn"
            @click="handleOperation(op)"
          >
            <el-icon :size="22">
              <component :is="getIconComponent(op.icon)" />
            </el-icon>
            <span>{{ op.name }}</span>
          </div>
          <div class="op-btn code-btn" @click="codeBrowserExpanded = !codeBrowserExpanded">
            <el-icon :size="22"><Document /></el-icon>
            <span>{{ codeBrowserExpanded ? '收起代码' : '代码浏览' }}</span>
          </div>
        </div>

        <!-- 代码浏览（展开时） -->
        <div v-if="codeBrowserExpanded" class="code-browser-section">
          <div class="code-browser-layout">
            <div class="tree-panel">
              <div class="panel-title">
                项目目录
                <el-button type="primary" size="small" :loading="treeLoading" @click="loadProjectTree" style="margin-left: auto;">
                  刷新
                </el-button>
              </div>
              <div v-if="treeError" class="panel-empty panel-error">{{ treeError }}</div>
              <div v-else-if="treeLoading" class="panel-empty">加载中...</div>
              <div v-else-if="!projectTree.length" class="panel-empty">暂无目录</div>
              <div v-else class="tree-list">
                <div v-for="node in projectTree" :key="node.path || node.label">
                  <div class="tree-node-label" :class="node.type" @click="handleTreeNodeClick(node)">
                    {{ node.type === 'directory' ? '📁' : '📄' }} {{ node.label }}
                  </div>
                  <div v-if="node.children?.length" class="tree-children">
                    <div v-for="child in node.children" :key="child.path || child.label">
                      <div class="tree-node-label" :class="child.type" @click="handleTreeNodeClick(child)">
                        {{ child.type === 'directory' ? '📁' : '📄' }} {{ child.label }}
                      </div>
                      <div v-if="child.children?.length" class="tree-children">
                        <div v-for="gc in child.children" :key="gc.path || gc.label">
                          <div class="tree-node-label" :class="gc.type" @click="handleTreeNodeClick(gc)">
                            {{ gc.type === 'directory' ? '📁' : '📄' }} {{ gc.label }}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div class="file-panel">
              <div class="panel-title">文件内容</div>
              <div v-if="selectedFilePath" class="selected-path">{{ selectedFilePath }}</div>
              <div v-if="fileError" class="panel-empty panel-error">{{ fileError }}</div>
              <div v-else-if="fileLoading" class="panel-empty">加载中...</div>
              <div v-else-if="!selectedFilePath" class="panel-empty">点击文件查看</div>
              <pre v-else class="file-content">{{ fileContent || '文件为空' }}</pre>
            </div>
          </div>
        </div>

        <!-- 命令行（流式） -->
        <div class="terminal-output" v-if="terminalLines.length && !codeBrowserExpanded" ref="terminalRef">
          <div v-for="(line, idx) in displayTerminalLines" :key="line._id ?? idx" class="terminal-line" :class="line.type || 'info'">
            <span class="t-prompt">›</span>
            <template v-if="line.type === 'log'">
              <span class="t-level">[{{ line.level }}]</span> {{ line.text }}
            </template>
            <template v-else>{{ line.text }}</template>
          </div>
        </div>

        <!-- 最近任务（默认折叠） -->
        <div class="tasks-section">
          <div class="section-header" @click="tasksExpanded = !tasksExpanded" style="cursor:pointer;">
            <h4>最近任务</h4>
            <el-icon class="collapse-arrow" :class="{ expanded: tasksExpanded }"><ArrowDown /></el-icon>
          </div>
          <div v-show="tasksExpanded" class="tasks-scroll">
            <div v-if="!deviceTasks.length" class="panel-empty">暂无任务记录</div>
            <div v-else>
              <div v-for="task in deviceTasks.slice(0, 10)" :key="task.task_id" class="task-row">
                <span class="task-name">{{ getOperationName(task.operation) }}</span>
                <el-tag :type="getTaskTagType(task.status)" size="small">{{ getTaskStatusLabel(task.status) }}</el-tag>
                <span class="task-time">{{ formatTime(task.created_at) }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <el-button @click="opsDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 添加设备对话框 -->
    <el-dialog v-model="showAddDialog" title="添加设备" width="500px">
      <el-form :model="deviceForm" :rules="deviceRules" ref="deviceFormRef" label-width="100px">
        <el-form-item label="设备ID" prop="id">
          <el-input v-model="deviceForm.id" placeholder="如: DEV_001" />
        </el-form-item>
        <el-form-item label="设备名称" prop="device_name">
          <el-input v-model="deviceForm.device_name" placeholder="设备显示名称" />
        </el-form-item>
        <el-form-item label="设备类型" prop="device_type">
          <el-select v-model="deviceForm.device_type" style="width: 100%;">
            <el-option label="混合型" value="hybrid" />
            <el-option label="交通控制器" value="traffic_controller" />
            <el-option label="RTSP网关" value="rtsp_gateway" />
          </el-select>
        </el-form-item>
        <el-form-item label="通信模式" prop="communication_mode">
          <el-select v-model="deviceForm.communication_mode" style="width: 100%;">
            <el-option label="MQTT" value="mqtt" />
            <el-option label="TCP" value="tcp" />
            <el-option label="HTTP" value="http" />
          </el-select>
        </el-form-item>
        <el-form-item label="固件版本">
          <el-input v-model="deviceForm.firmware_version" placeholder="固件版本" />
        </el-form-item>
        <el-form-item label="IP地址">
          <el-input v-model="deviceForm.ip_address" placeholder="IP地址" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAddDialog = false">取消</el-button>
        <el-button type="primary" @click="handleAddDevice" :loading="submitting">确定</el-button>
      </template>
    </el-dialog>

    <!-- 控制对话框 -->
    <el-dialog v-model="controlDialogVisible" :title="`设备控制 - ${currentDevice?.device_name || currentDevice?.id}`" width="500px">
      <el-form :model="controlForm" label-width="100px">
        <el-form-item label="信号方案">
          <el-select v-model="controlForm.signal_plan" placeholder="选择信号方案" style="width: 100%;">
            <el-option label="自适应控制" value="adaptive" />
            <el-option label="定时方案1" value="plan1" />
            <el-option label="定时方案2" value="plan2" />
            <el-option label="黄闪" value="flash" />
            <el-option label="全红" value="allred" />
            <el-option label="关灯" value="off" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="controlDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleControl">下发控制</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Refresh, Cpu, CircleCheck, CircleClose, DataAnalysis, Monitor, Odometer,
  Plus, RefreshRight, RefreshLeft, Document, Delete, Timer, Connection, Download,
  Location, VideoCamera, ArrowDown, VideoPlay, VideoPause
} from '@element-plus/icons-vue'
import {
  getDeviceHealthReport,
  getDeviceHealth,
  getAvailableOperations,
  operateDevice,
  getDeviceOperationTasks
} from '@/api/deviceOps'
import {
  createProjectTreeCommand,
  createProjectFileCommand,
  getDeviceCommandDetail,
  otaUpdate,
  getDeviceOtaTasks
} from '@/api/device'
import api from '@/utils/api'

// 状态
const loading = ref(false)
const submitting = ref(false)
const devices = ref([])
const healthSummary = ref(null)
const availableOperations = ref([])
const searchKeyword = ref('')
const filterStatus = ref('')
const filterHealthLevel = ref('')

// 统计
const statistics = computed(() => {
  const list = devices.value
  let intersectionCount = 0
  let streamCount = 0

  list.forEach(d => {
    intersectionCount += d.managed_intersections?.length || 0
    streamCount += d.rtsp_streams?.length || 0
  })

  return {
    total: list.length,
    online_count: list.filter(d => d.status === 'online').length,
    offline_count: list.filter(d => d.status === 'offline').length,
    error_count: list.filter(d => d.status === 'error').length,
    intersection_count: intersectionCount,
    stream_count: streamCount
  }
})

// 系统资源概览
const systemResources = computed(() => {
  const onlineDevices = devices.value.filter(d => d.status === 'online')
  if (onlineDevices.length === 0) {
    return { avgCpu: 0, avgMemory: 0, avgTemp: 0 }
  }

  const avgCpu = Math.round(
    onlineDevices.reduce((sum, d) => sum + (d.cpu_usage || 0), 0) / onlineDevices.length
  )
  const avgMemory = Math.round(
    onlineDevices.reduce((sum, d) => sum + (d.memory_usage || 0), 0) / onlineDevices.length
  )
  const avgTemp = Math.round(
    onlineDevices.reduce((sum, d) => sum + (d.cpu_temp || 0), 0) / onlineDevices.length
  )

  return { avgCpu, avgMemory, avgTemp }
})

// 健康等级分布
const healthDistribution = computed(() => {
  const summary = healthSummary.value || {}
  const total = statistics.value.total || 1

  return [
    { level: 'excellent', label: '优秀 (90-100)', count: summary.excellent_count || 0, color: '#67C23A' },
    { level: 'good', label: '良好 (70-89)', count: summary.good_count || 0, color: '#409EFF' },
    { level: 'warning', label: '警告 (50-69)', count: summary.warning_count || 0, color: '#E6A23C' },
    { level: 'danger', label: '危险 (30-49)', count: summary.danger_count || 0, color: '#F56C6C' },
    { level: 'critical', label: '严重 (0-29)', count: summary.critical_count || 0, color: '#909399' }
  ].map(item => ({
    ...item,
    percent: Math.round((item.count / total) * 100)
  }))
})

// 版本分布
const versionDistribution = computed(() => {
  const versions = {}
  devices.value.forEach(d => {
    const ver = d.firmware_version || '未知'
    versions[ver] = (versions[ver] || 0) + 1
  })

  const total = devices.value.length || 1
  return Object.entries(versions)
    .map(([version, count]) => ({
      version,
      count,
      percent: Math.round((count / total) * 100)
    }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 5)
})

const avgScoreClass = computed(() => {
  const score = healthSummary.value?.avg_health_score || 0
  if (score >= 70) return 'stat-good'
  if (score >= 50) return 'stat-warning'
  return 'stat-danger'
})

// 过滤后的设备列表
const filteredDevices = computed(() => {
  let list = devices.value

  if (filterStatus.value) {
    list = list.filter(d => d.status === filterStatus.value)
  }

  if (searchKeyword.value) {
    const kw = searchKeyword.value.toLowerCase()
    list = list.filter(d =>
      d.id?.toLowerCase().includes(kw) ||
      d.device_name?.toLowerCase().includes(kw)
    )
  }

  return list
})

// 资源样式方法
const getResourceClass = (value) => {
  if (value >= 90) return 'danger'
  if (value >= 70) return 'warning'
  return ''
}

const getResourceColor = (value) => {
  if (value >= 90) return '#F56C6C'
  if (value >= 70) return '#E6A23C'
  return '#67C23A'
}

const getTempClass = (value) => {
  if (value >= 80) return 'danger'
  if (value >= 70) return 'warning'
  return ''
}

const getTempColor = (value) => {
  if (value >= 80) return '#F56C6C'
  if (value >= 70) return '#E6A23C'
  return '#67C23A'
}

// 详情抽屉
const detailDrawerVisible = ref(false)
const selectedDevice = ref(null)
const selectedDeviceHealth = ref(null)
const detailTab = ref('info')

// 检测控制相关
const detectionLoading = ref(false)
const detectionTasks = ref([])
const detectionLoading2 = ref(false)
const detectionStatus = ref('stopped') // stopped, starting, running, stopping
const selectedIntersection = ref('')

const otaLoading = ref(false)
const otaTasks = ref([])
const otaDialogVisible = ref(false)
const otaForm = ref({
  target_version: '',
  firmware_url: '',
  sha256: '',
  description: ''
})

// 运维对话框
const opsDialogVisible = ref(false)
const currentDevice = ref(null)
const deviceTasks = ref([])
const displayTerminalLines = computed(() => {
  if (terminalLines.value.length <= MAX_TERMINAL_LINES) return terminalLines.value
  return terminalLines.value.slice(-MAX_TERMINAL_LINES)
})
const projectTree = ref([])
const selectedFilePath = ref('')
const fileContent = ref('')
const treeLoading = ref(false)
const fileLoading = ref(false)
const treeError = ref('')
const fileError = ref('')
const activeTreeCommandId = ref('')
const activeFileCommandId = ref('')
const codeBrowserExpanded = ref(false)
const operationResult = ref(null)
const tasksExpanded = ref(false)
let commandPollingTimer = null
let taskPollingTimer = null
let operationPollingTimer = null
const terminalLines = ref([])
const terminalRef = ref(null)
let terminalLineId = 0

const MAX_TERMINAL_LINES = 500

// 命令行追加（组件级别，轮询函数也能访问）
const appendTerminalLine = (text, type = 'info') => {
  terminalLines.value.push({ _id: ++terminalLineId, type, text, time: new Date().toLocaleTimeString() })
  scrollToBottom()
}

// 添加设备
const showAddDialog = ref(false)
const deviceFormRef = ref(null)
const deviceForm = ref({
  id: '',
  device_name: '',
  device_type: 'hybrid',
  communication_mode: 'mqtt',
  firmware_version: '',
  ip_address: ''
})
const deviceRules = {
  id: [{ required: true, message: '请输入设备ID', trigger: 'blur' }]
}

// 控制对话框
const controlDialogVisible = ref(false)
const controlForm = ref({
  signal_plan: 'adaptive'
})

// 图标映射
const iconMap = {
  Refresh: RefreshRight,
  RefreshLeft: RefreshLeft,
  Document: Document,
  Monitor: Monitor,
  Delete: Delete,
  Timer: Timer,
  Connection: Connection,
  Download: Download
}

const getIconComponent = (iconName) => {
  return iconMap[iconName] || Refresh
}

const stopCommandPolling = () => {
  if (commandPollingTimer) {
    clearTimeout(commandPollingTimer)
    commandPollingTimer = null
  }
}

const stopTaskPolling = () => {
  if (taskPollingTimer) {
    clearInterval(taskPollingTimer)
    taskPollingTimer = null
  }
}

const startTaskPolling = () => {
  stopTaskPolling()
  taskPollingTimer = setInterval(async () => {
    if (!currentDevice.value) return
    try {
      const tasksRes = await getDeviceOperationTasks(currentDevice.value.id)
      deviceTasks.value = tasksRes
    } catch (e) {
      // ignore polling errors silently
    }
  }, 5000)
}

const resetCodeBrowserState = () => {
  stopCommandPolling()
  projectTree.value = []
  selectedFilePath.value = ''
  fileContent.value = ''
  treeError.value = ''
  fileError.value = ''
  treeLoading.value = false
  fileLoading.value = false
  activeTreeCommandId.value = ''
  activeFileCommandId.value = ''
}

const normalizeCommandPayload = (payload) => {
  if (!payload) return null
  if (payload.command) return payload.command
  if (payload.data?.command) return payload.data.command
  if (payload.data && payload.data.id && payload.data.status) return payload.data
  return payload
}

const extractCommandResult = (command) => {
  if (!command) return null
  const raw = command.result ?? command.data?.result ?? command.payload?.result ?? null
  if (typeof raw === 'string') {
    try { return JSON.parse(raw) } catch { return raw }
  }
  return raw
}

const pollCommandUntilDone = async (deviceId, commandId, onSuccess, onFailed) => {
  const maxAttempts = 30
  let attempt = 0

  stopCommandPolling()

  const poll = async () => {
    attempt += 1

    try {
      const response = await getDeviceCommandDetail(deviceId, commandId)
      const command = normalizeCommandPayload(response)
      const status = command?.status

      if (status === 'executed' || status === 'completed') {
        stopCommandPolling()
        onSuccess(command)
        return
      }

      if (['failed', 'expired', 'cancelled'].includes(status)) {
        stopCommandPolling()
        onFailed(command)
        return
      }

      if (attempt >= maxAttempts) {
        stopCommandPolling()
        onFailed({ error_message: '命令执行超时，请稍后重试。' })
        return
      }

      commandPollingTimer = window.setTimeout(poll, 2000)
    } catch (error) {
      stopCommandPolling()
      onFailed({ error_message: error.message || '获取命令结果失败' })
    }
  }

  await poll()
}

const normalizeTreeNodes = (nodes = []) => {
  return nodes.map(node => {
    const children = normalizeTreeNodes(node.children || node.items || [])
    const nodePath = node.path || node.full_path || node.name || ''
    const isDirectory = node.type === 'directory' || node.is_dir || node.kind === 'directory' || children.length > 0

    return {
      label: node.name || node.label || nodePath || '未命名',
      path: nodePath,
      type: isDirectory ? 'directory' : 'file',
      children
    }
  })
}

const applyProjectTreeResult = (command) => {
  const result = extractCommandResult(command)
  const treeNodes = result?.tree || result?.items || result?.nodes || result?.entries || []
  projectTree.value = normalizeTreeNodes(treeNodes)
  treeError.value = projectTree.value.length ? '' : '设备未返回可展示的目录结构。'
}

const applyProjectFileResult = (command) => {
  const result = extractCommandResult(command)
  fileContent.value = result?.content || result?.text || result?.file_content || ''
  if (!fileContent.value) {
    fileError.value = '设备未返回文件内容。'
  }
}

const loadProjectTree = async () => {
  if (!currentDevice.value) return

  treeLoading.value = true
  treeError.value = ''
  projectTree.value = []
  selectedFilePath.value = ''
  fileContent.value = ''
  fileError.value = ''

  try {
    const sessionId = `session_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const response = await createProjectTreeCommand(currentDevice.value.id, {
      session_id: sessionId,
      root: 'docs',
      max_depth: 3
    })
    const command = normalizeCommandPayload(response)
    const commandId = command?.id || command?.command_id

    if (!commandId) {
      throw new Error('未获取到目录查询命令ID')
    }

    activeTreeCommandId.value = commandId

    await pollCommandUntilDone(
      currentDevice.value.id,
      commandId,
      (resolvedCommand) => {
        activeTreeCommandId.value = ''
        treeLoading.value = false
        applyProjectTreeResult(resolvedCommand)
      },
      (failedCommand) => {
        activeTreeCommandId.value = ''
        treeLoading.value = false
        treeError.value = failedCommand?.error_message || failedCommand?.error || '目录加载失败'
      }
    )
  } catch (error) {
    treeLoading.value = false
    treeError.value = error.message || '目录加载失败'
  }
}

const handleTreeNodeClick = async (node) => {
  if (!currentDevice.value || !node || node.type === 'directory' || !node.path) return

  selectedFilePath.value = node.path
  fileLoading.value = true
  fileError.value = ''
  fileContent.value = ''

  try {
    const fileSessionId = `session_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const response = await createProjectFileCommand(currentDevice.value.id, {
      session_id: fileSessionId,
      root: 'docs',
      path: node.path,
      start_line: 1,
      limit_lines: 200,
      max_bytes: 32768
    })
    const command = normalizeCommandPayload(response)
    const commandId = command?.id || command?.command_id

    if (!commandId) {
      throw new Error('未获取到文件读取命令ID')
    }

    activeFileCommandId.value = commandId

    await pollCommandUntilDone(
      currentDevice.value.id,
      commandId,
      (resolvedCommand) => {
        activeFileCommandId.value = ''
        fileLoading.value = false
        applyProjectFileResult(resolvedCommand)
      },
      (failedCommand) => {
        activeFileCommandId.value = ''
        fileLoading.value = false
        fileError.value = failedCommand?.error_message || failedCommand?.error || '文件加载失败'
      }
    )
  } catch (error) {
    fileLoading.value = false
    fileError.value = error.message || '文件加载失败'
  }
}

// 加载数据
const loadDevices = async () => {
  loading.value = true
  try {
    // 获取设备列表
    const deviceRes = await api.get('/devices/list')
    devices.value = (deviceRes.devices || deviceRes || [])
      .filter(d => d.id !== 'FIBO_SC171')
      .map(d => d.id === 'BM1684_001' ? { ...d, device_name: 'BM1684' } : d)

    // 获取健康报告
    const healthRes = await getDeviceHealthReport()
    const visibleIds = new Set(devices.value.map(d => d.id))
    const visibleHealth = (healthRes.devices || []).filter(d => visibleIds.has(d.device_id))
    const levelCount = level => visibleHealth.filter(d => d.health_level === level).length
    healthSummary.value = {
      avg_health_score: visibleHealth.length
        ? Math.round(visibleHealth.reduce((sum, d) => sum + (d.health_score || 0), 0) / visibleHealth.length)
        : 0,
      excellent_count: levelCount('excellent'),
      good_count: levelCount('good'),
      warning_count: levelCount('warning'),
      danger_count: levelCount('danger'),
      critical_count: levelCount('critical')
    }

    // 获取可用操作
    const opsRes = await getAvailableOperations()
    availableOperations.value = opsRes

    // 合并健康数据到设备
    const healthMap = {}
    healthRes.devices?.forEach(d => {
      healthMap[d.device_id] = d
    })
    devices.value = devices.value.map(d => ({
      ...d,
      health_score: healthMap[d.id]?.health_score,
      health_level: healthMap[d.id]?.health_level
    }))

  } catch (error) {
    console.error('加载失败:', error)
    ElMessage.error('加载数据失败')
  } finally {
    loading.value = false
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

const getDetectionTaskStatusLabel = (status) => {
  const labels = {
    pending: '待处理',
    sending: '下发中',
    executing: '执行中',
    completed: '已完成',
    failed: '失败'
  }
  return labels[status] || status
}

const getDetectionTaskStatusType = (status) => {
  const types = {
    pending: 'info',
    sending: 'warning',
    executing: 'warning',
    completed: 'success',
    failed: 'danger'
  }
  return types[status] || 'info'
}

const loadOtaTasks = async () => {
  if (!selectedDevice.value) return
  otaLoading.value = true
  try {
    const response = await getDeviceOtaTasks(selectedDevice.value.id)
    otaTasks.value = response.tasks || []
  } catch (error) {
    otaTasks.value = []
    ElMessage.error('加载OTA任务失败')
  } finally {
    otaLoading.value = false
  }
}

const openOtaDialog = () => {
  otaForm.value = {
    target_version: '',
    firmware_url: '',
    sha256: '',
    description: ''
  }
  otaDialogVisible.value = true
}

const createOtaTask = async () => {
  const form = otaForm.value
  if (!form.target_version || !/^https?:\/\//i.test(form.firmware_url)) {
    ElMessage.warning('请填写目标版本和有效的固件URL')
    return
  }
  if (!/^[0-9a-f]{64}$/i.test(form.sha256)) {
    ElMessage.warning('请输入64位SHA256校验值')
    return
  }
  otaLoading.value = true
  try {
    await otaUpdate({
      device_id: selectedDevice.value.id,
      target_version: form.target_version,
      firmware_url: form.firmware_url,
      sha256: form.sha256.toLowerCase(),
      description: form.description || undefined
    })
    otaDialogVisible.value = false
    ElMessage.success('OTA暂存任务已创建')
    await loadOtaTasks()
  } catch (error) {
    ElMessage.error('创建OTA任务失败')
  } finally {
    otaLoading.value = false
  }
}

const getOtaStatusLabel = (status) => ({
  pending: '待下发',
  acked: '执行中',
  executed: '已完成',
  failed: '失败',
  expired: '已过期'
}[status] || status)

const getOtaStatusType = (status) => ({
  pending: 'info',
  acked: 'warning',
  executed: 'success',
  failed: 'danger',
  expired: 'info'
}[status] || 'info')

const getOtaResultLabel = (status) => ({
  verified_and_staged: '已校验并暂存'
}[status] || status)

// 加载设备详情
const loadDeviceDetail = async (device) => {
  try {
    const res = await api.get(`/devices/${device.id}`)
    selectedDevice.value = res

    // 加载健康评分
    try {
      const healthRes = await getDeviceHealth(device.id)
      selectedDeviceHealth.value = healthRes
    } catch (e) {
      selectedDeviceHealth.value = null
    }
  } catch (error) {
    console.error('加载详情失败:', error)
  }
}

// 打开详情
const openDetail = async (row) => {
  detailTab.value = 'info'
  detailDrawerVisible.value = true
  // 初始化检测状态
  detectionStatus.value = 'stopped'
  selectedIntersection.value = ''
  await loadDeviceDetail(row)
  await loadDetectionTasks()
  await loadOtaTasks()
}

// 打开运维
const openOps = async (row) => {
  currentDevice.value = row
  opsDialogVisible.value = true
  operationResult.value = null
  terminalLines.value = []
  resetCodeBrowserState()
  codeBrowserExpanded.value = false
  tasksExpanded.value = false

  // 加载运维任务
  try {
    const tasksRes = await getDeviceOperationTasks(row.id)
    deviceTasks.value = tasksRes
  } catch (e) {
    deviceTasks.value = []
  }

  // 启动任务轮询
  startTaskPolling()
}

// 打开控制
const openControl = (row) => {
  currentDevice.value = row
  controlForm.value.signal_plan = 'adaptive'
  controlDialogVisible.value = true
}

// 行点击
const handleRowClick = (row) => {
  openDetail(row)
}

// 添加设备
const handleAddDevice = async () => {
  try {
    await deviceFormRef.value.validate()
  } catch {
    return
  }

  submitting.value = true
  try {
    await api.post('/devices/create', deviceForm.value)
    ElMessage.success('设备添加成功')
    showAddDialog.value = false
    deviceForm.value = {
      id: '',
      device_name: '',
      device_type: 'hybrid',
      communication_mode: 'mqtt',
      firmware_version: '',
      ip_address: ''
    }
    await loadDevices()
  } catch (error) {
    ElMessage.error('添加失败: ' + (error.message || '未知错误'))
  } finally {
    submitting.value = false
  }
}

// 删除设备
const confirmDelete = (row) => {
  ElMessageBox.confirm(`确定要删除设备 "${row.device_name || row.id}" 吗？`, '确认删除', {
    type: 'warning'
  }).then(async () => {
    try {
      await api.delete(`/devices/${row.id}`)
      ElMessage.success('删除成功')
      await loadDevices()
    } catch (error) {
      ElMessage.error('删除失败')
    }
  }).catch(() => {})
}

// 解绑路口
const handleUnbindIntersection = async (row) => {
  try {
    await api.delete(`/devices/${selectedDevice.value.id}/intersections/${row.id}`)
    ElMessage.success('解绑成功')
    await loadDeviceDetail(selectedDevice.value)
  } catch (error) {
    ElMessage.error('解绑失败')
  }
}

// 预览视频流
const previewStream = (row) => {
  if (row.rtsp_url) {
    window.open(`/video/stream/${row.stream_id}`, '_blank')
  }
}

// 解析日志结果
const isJsonString = (str) => {
  try {
    const obj = JSON.parse(str)
    return typeof obj === 'object' && obj !== null
  } catch {
    return false
  }
}

const parseLogResult = (str) => {
  try {
    const obj = JSON.parse(str)
    if (obj.output) {
      return obj.output.split('\n').filter(Boolean).map(line => {
        const match = line.match(/^\[(\w+)\]\s*(.*)/)
        if (match) {
          return { level: match[1], type: match[1].toLowerCase(), text: match[2] }
        }
        return { level: 'INFO', type: 'info', text: line }
      })
    }
    return [{ level: 'INFO', type: 'info', text: str }]
  } catch {
    return [{ level: 'INFO', type: 'info', text: str }]
  }
}

// 运维操作
const scrollToBottom = () => {
  setTimeout(() => {
    if (terminalRef.value) {
      terminalRef.value.scrollTop = terminalRef.value.scrollHeight
    }
  }, 30)
}

const pollOperationUntilDone = async (deviceId, taskId, onSuccess, onFailed) => {
  const maxAttempts = 30
  let attempt = 0

  if (operationPollingTimer) {
    clearTimeout(operationPollingTimer)
  }

  const poll = async () => {
    attempt += 1

    try {
      const tasksRes = await getDeviceOperationTasks(deviceId)
      const task = tasksRes.find(t => t.task_id === taskId)

      if (!task) {
        if (attempt >= maxAttempts) {
          onFailed({ error_message: '未找到任务记录' })
          return
        }
        operationPollingTimer = window.setTimeout(poll, 2000)
        return
      }

      const status = task.status
      appendTerminalLine(`[${attempt}] 状态: ${status} - ${task.message || ''}`, 'info')

      if (['completed', 'success'].includes(status)) {
        onSuccess(task)
        return
      }

      if (['failed', 'error', 'cancelled'].includes(status)) {
        onFailed(task)
        return
      }

      if (attempt >= maxAttempts) {
        onFailed({ error_message: '命令执行超时，请稍后重试。' })
        return
      }

      operationPollingTimer = window.setTimeout(poll, 2000)
    } catch (error) {
      if (attempt >= maxAttempts) {
        onFailed({ error_message: error.message || '获取任务状态失败' })
      } else {
        operationPollingTimer = window.setTimeout(poll, 2000)
      }
    }
  }

  await poll()
}

const handleOperation = async (op) => {
  if (!currentDevice.value) return

  if (op.confirm_required) {
    try {
      await ElMessageBox.confirm(`确定要执行 "${op.name}" 操作吗？`, '确认操作', { type: 'warning' })
    } catch {
      return
    }
  }

  terminalLines.value = []
  const cmdLine = { _id: ++terminalLineId, type: 'cmd', text: `$ ${op.name}`, time: new Date().toLocaleTimeString() }
  terminalLines.value.push(cmdLine)
  scrollToBottom()

  try {
    const res = await operateDevice(currentDevice.value.id, { operation: op.id, params: {} })
    const taskId = res.task_id
    appendTerminalLine(`任务已创建: ${taskId}，等待设备响应...`, 'info')

    await pollOperationUntilDone(
      currentDevice.value.id,
      taskId,
      (task) => {
        appendTerminalLine(`✅ 操作完成`, 'success')
        if (task.result) {
          try {
            const parsed = JSON.parse(task.result)
            appendTerminalLine('📋 返回数据:', 'info')
            if (typeof parsed === 'object') {
              Object.entries(parsed).forEach(([k, v]) => {
                appendTerminalLine(`  ${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`, 'info')
              })
            } else {
              appendTerminalLine(`  ${parsed}`, 'info')
            }
          } catch {
            appendTerminalLine(`  ${task.result}`, 'info')
          }
        }
        if (task.error) {
          appendTerminalLine(`⚠️ 错误信息: ${task.error}`, 'error')
        }
        getDeviceOperationTasks(currentDevice.value.id).then(tasksRes => {
          deviceTasks.value = tasksRes
        })
      },
      (task) => {
        appendTerminalLine(`❌ 操作失败: ${task?.error || task?.message || '未知错误'}`, 'error')
        getDeviceOperationTasks(currentDevice.value.id).then(tasksRes => {
          deviceTasks.value = tasksRes
        })
      }
    )
  } catch (error) {
    ElMessage.error('操作失败: ' + (error.message || '未知错误'))
    appendTerminalLine('错误: ' + (error.message || '未知错误'), 'error')
  }

  scrollToBottom()
}

// 下发控制
const handleControl = async () => {
  if (!currentDevice.value) return

  try {
    // 使用运维接口下发控制命令
    await operateDevice(currentDevice.value.id, {
      operation: 'control',
      params: { signal_plan: controlForm.value.signal_plan }
    })
    ElMessage.success('控制命令已下发')
    controlDialogVisible.value = false
  } catch (error) {
    ElMessage.error('控制失败')
  }
}

// 辅助函数
const getDeviceTypeLabel = (type) => {
  const labels = {
    hybrid: '混合型',
    traffic_controller: '交通控制器',
    rtsp_gateway: 'RTSP网关'
  }
  return labels[type] || type
}

const getStatusType = (status) => {
  const types = { online: 'success', offline: 'info', error: 'danger', maintenance: 'warning' }
  return types[status] || 'info'
}

const getStatusLabel = (status) => {
  const labels = { online: '在线', offline: '离线', error: '异常', maintenance: '维护' }
  return labels[status] || status
}

const getHealthColor = (score) => {
  if (score >= 90) return '#67C23A'
  if (score >= 70) return '#409EFF'
  if (score >= 50) return '#E6A23C'
  if (score >= 30) return '#F56C6C'
  return '#909399'
}

const getHealthTagType = (level) => {
  const types = { excellent: 'success', good: '', warning: 'warning', danger: 'danger', critical: 'info' }
  return types[level] || 'info'
}

const getHealthLabel = (level) => {
  const labels = { excellent: '优秀', good: '良好', warning: '警告', danger: '危险', critical: '严重' }
  return labels[level] || level
}

const getTaskColor = (status) => {
  const colors = { pending: '#909399', sending: '#E6A23C', executing: '#409EFF', completed: '#67C23A', failed: '#F56C6C' }
  return colors[status] || '#909399'
}

const getTaskTagType = (status) => {
  const types = { pending: 'info', sending: 'warning', executing: '', completed: 'success', failed: 'danger' }
  return types[status] || 'info'
}

const getTaskStatusLabel = (status) => {
  const labels = { pending: '等待', sending: '发送', executing: '执行', completed: '完成', failed: '失败' }
  return labels[status] || status
}

const getOperationName = (opId) => {
  const op = availableOperations.value.find(o => o.id === opId)
  return op?.name || opId
}

const formatTime = (timeStr) => {
  if (!timeStr) return '-'
  const date = new Date(timeStr)
  return date.toLocaleString('zh-CN')
}

const formatUptime = (seconds) => {
  if (!seconds) return '-'
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days > 0) return `${days}天 ${hours}小时`
  if (hours > 0) return `${hours}小时 ${minutes}分钟`
  return `${minutes}分钟`
}

const handleFilterChange = () => {}
const handleSearch = () => {}

// 初始化
onMounted(() => {
  loadDevices()
})

// 监听弹窗关闭，停止轮询
watch(() => opsDialogVisible.value, (val) => {
  if (!val) {
    stopTaskPolling()
  }
})

onBeforeUnmount(() => {
  stopCommandPolling()
  stopTaskPolling()
})
</script>

<style scoped>
.device-ops-container {
  padding: 20px;
}

.control-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.status-cards {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
}

.stat-icon {
  width: 50px;
  height: 50px;
  border-radius: 50%;
  background: #f0f2f5;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 16px;
  color: #409EFF;
}

.stat-total .stat-icon { background: #ecf5ff; color: #409EFF; }
.stat-online .stat-icon { background: #e1f3d8; color: #67C23A; }
.stat-offline .stat-icon { background: #f4f4f5; color: #909399; }
.stat-good .stat-icon { background: #e1f3d8; color: #67C23A; }
.stat-warning .stat-icon { background: #faecd8; color: #E6A23C; }
.stat-danger .stat-icon { background: #fef0f0; color: #F56C6C; }

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
}

.device-list-card {
  margin-bottom: 20px;
}

/* 新增统计卡片样式 */
.stat-intersection .stat-icon { background: #fdf6ec; color: #E6A23C; }
.stat-stream .stat-icon { background: #ecf5ff; color: #409EFF; }

/* 系统资源概览 */
.resource-cards {
  margin-bottom: 20px;
}

.resource-card {
  padding: 16px 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
}

.resource-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.resource-title {
  font-size: 14px;
  color: #606266;
}

.resource-value {
  font-size: 18px;
  font-weight: bold;
  color: #67C23A;
}

.resource-value.warning {
  color: #E6A23C;
}

.resource-value.danger {
  color: #F56C6C;
}

/* 图表卡片 */
.chart-cards {
  margin-bottom: 20px;
}

.health-distribution {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dist-item {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dist-label {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 120px;
  font-size: 13px;
  color: #606266;
}

.dist-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dist-bar-wrapper {
  flex: 1;
  height: 16px;
  background: #f0f2f5;
  border-radius: 4px;
  overflow: hidden;
}

.dist-bar {
  height: 100%;
  border-radius: 4px;
  transition: width 0.3s ease;
}

.dist-count {
  width: 80px;
  text-align: right;
  font-size: 13px;
  color: #303133;
}

.version-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.version-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.version-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.version-count {
  font-size: 13px;
  color: #909399;
}

.no-data {
  text-align: center;
  color: #909399;
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.health-score-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score-value {
  font-weight: bold;
  width: 25px;
}

.system-status {
  display: flex;
  gap: 12px;
}

.status-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #606266;
}

/* 详情抽屉 */
.health-card {
  margin-top: 20px;
  padding: 16px;
  background: #f5f7fa;
  border-radius: 8px;
}

.health-card h4 {
  margin: 0 0 12px 0;
}

.health-detail {
  display: flex;
  align-items: center;
  gap: 20px;
}

.health-info {
  flex: 1;
}

.health-level {
  margin-bottom: 8px;
}

.health-issues {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.no-issues {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #67C23A;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.rtsp-url {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 运维对话框 */
.ops-dialog-body {
  max-height: 70vh;
  overflow-y: auto;
  padding-right: 4px;
}

.ops-dialog-body::-webkit-scrollbar {
  width: 4px;
}

.ops-dialog-body::-webkit-scrollbar-thumb {
  background: #dcdfe6;
  border-radius: 2px;
}

/* 5×2 操作按钮网格 */
.ops-buttons-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 8px;
  margin-bottom: 12px;
}

.op-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 10px 4px;
  background: #f5f7fa;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 12px;
  color: #606266;
}

.op-btn:hover {
  background: #ecf5ff;
  color: #409eff;
  border-color: #409eff;
}

.op-btn.code-btn {
  color: #909399;
}

.op-btn.code-btn:hover {
  color: #409eff;
}

/* 代码浏览区 */
.code-browser-section {
  margin-bottom: 12px;
}

.tasks-section {
  margin-bottom: 4px;
}

.section-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  cursor: pointer;
  user-select: none;
}

.section-header:hover {
  color: #409eff;
}

.section-header h4 {
  margin: 0;
  font-size: 13px;
}

.collapse-arrow {
  transition: transform 0.3s;
  color: #909399;
}

.collapse-arrow.expanded {
  transform: rotate(180deg);
}

/* 任务列表 */
.tasks-scroll {
  max-height: 180px;
  overflow-y: auto;
}

.tasks-scroll::-webkit-scrollbar {
  width: 4px;
}

.tasks-scroll::-webkit-scrollbar-thumb {
  background: #dcdfe6;
  border-radius: 2px;
}

.task-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid #f2f6fc;
  font-size: 12px;
}

.task-row:last-child {
  border-bottom: none;
}

.task-name {
  flex: 1;
  color: #303133;
}

.task-time {
  color: #909399;
  font-size: 11px;
}

/* 命令行输出 */
.terminal-output {
  background: #1e1e1e;
  border-radius: 6px;
  padding: 10px 14px;
  margin-bottom: 12px;
  font-family: 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.7;
  max-height: 200px;
  overflow-y: auto;
}

.terminal-output::-webkit-scrollbar {
  width: 4px;
}

.terminal-output::-webkit-scrollbar-thumb {
  background: #555;
  border-radius: 2px;
}

.terminal-line {
  color: #d4d4d4;
}

.terminal-line.info { color: #6cb6ff; }
.terminal-line.warn { color: #f0b429; }
.terminal-line.error { color: #f87171; }

.t-prompt {
  color: #4ec9b0;
  margin-right: 6px;
}

.t-level {
  font-weight: bold;
  margin-right: 6px;
}

/* 代码面板 */
.code-browser-layout {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: 12px;
}

.tree-panel,
.file-panel {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  background: #fff;
}

.panel-title {
  padding: 8px 12px;
  border-bottom: 1px solid #ebeef5;
  font-weight: 600;
  font-size: 12px;
  display: flex;
  align-items: center;
}

.tree-list {
  max-height: 260px;
  overflow: auto;
  padding: 4px 0;
}

.tree-node-label {
  padding: 5px 12px;
  font-size: 12px;
  cursor: pointer;
  transition: background-color 0.2s;
}

.tree-node-label:hover {
  background: #f5f7fa;
}

.tree-node-label.directory {
  color: #606266;
}

.tree-node-label.file {
  color: #409eff;
}

.tree-children {
  padding-left: 14px;
}

.selected-path {
  padding: 6px 12px;
  font-size: 11px;
  color: #909399;
  border-bottom: 1px solid #f2f6fc;
  word-break: break-all;
}

.file-content {
  margin: 0;
  padding: 10px;
  font-size: 11px;
  line-height: 1.5;
  background: #fafafa;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 260px;
  overflow: auto;
}

.panel-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
  color: #909399;
  font-size: 12px;
}

.panel-error {
  color: #f56c6c;
}

.log-line {
  line-height: 1.6;
  font-family: monospace;
}

.log-line.info .log-prefix { color: #409eff; }
.log-line.warn .log-prefix { color: #e6a23c; }
.log-line.warn { color: #e6a23c; }
.log-line.error .log-prefix { color: #f56c6c; }
.log-line.error { color: #f56c6c; }
.log-prefix {
  font-weight: bold;
  margin-right: 4px;
}

/* 详情抽屉 */
.health-card {
  margin-top: 20px;
  padding: 16px;
  background: #f5f7fa;
  border-radius: 8px;
}

.rtsp-url {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 其他样式 */
.device-ops-container {
  padding: 20px;
}

.control-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.status-cards {
  margin-bottom: 20px;
}

.stat-card {
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.3s;
}

.stat-card:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.stat-value {
  font-size: 24px;
  font-weight: bold;
  color: #303133;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

.filter-bar {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
  align-items: center;
}

.search-input {
  width: 240px;
}

.filter-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.filter-tag {
  cursor: pointer;
  padding: 4px 12px;
  border-radius: 16px;
  border: 1px solid #dcdfe6;
  font-size: 12px;
  transition: all 0.2s;
}

.filter-tag:hover,
.filter-tag.active {
  color: #fff;
  background: #409eff;
  border-color: #409eff;
}

.device-table {
  width: 100%;
}

.device-table th {
  background: #f5f7fa;
}

.device-row {
  cursor: pointer;
  transition: background-color 0.2s;
}

.device-row:hover {
  background: #f5f7fa;
}

.running-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  background: #67c23a;
  border-radius: 50%;
  margin-right: 6px;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.type-tag {
  border-radius: 4px;
}

.action-buttons {
  display: flex;
  gap: 8px;
}

.preset-cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.preset-card {
  padding: 12px;
  border: 1px solid #dcdfe6;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  text-align: center;
}

.preset-card:hover {
  border-color: #409eff;
  color: #409eff;
}

.preset-card.selected {
  background: #ecf5ff;
  border-color: #409eff;
  color: #409eff;
}

.preset-name {
  font-weight: bold;
  margin-bottom: 4px;
}

.preset-desc {
  font-size: 11px;
  color: #909399;
}

.custom-control {
  margin-top: 16px;
}

.form-tip {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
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
