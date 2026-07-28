/**
 * 路由配置 - 侧边栏菜单结构
 *
 * 菜单分组（通过 meta.section 标识分组标题）：
 * 注意：/screen 路由已移至 constantRoutes，作为常驻路由
 * 1. 指挥中心 - 独立顶级菜单
 * 2. 态势总览 - 首页、地图
 * 3. 信息管理 - 路段管理、车辆管理、监控管理
 * 4. 现场实况 - 监控视频、现场演示、车流监控、信号控制、报告生成
 * 5. 系统管理 - 用户管理(含用户规模子页面)、设备管理
 * 6. 工具箱 - RTSP测试
 */

export const asyncRoutes = [
  // ===== Admin 主布局 =====
  {
    path: '/admin',
    component: () => import('@/views/Admin.vue'),
    name: 'Admin',
    meta: { title: 'Admin', icon: 'Setting' },
    redirect: '/admin/dashboard',
    children: [
      // ==================== 态势总览 ====================
      {
        path: '',
        name: 'SituationSection',
        meta: { title: '态势总览', section: true, icon: 'DataLine' },
        children: [
          {
            path: 'dashboard',
            name: 'Dashboard',
            component: () => import('@/views/dashboard/index.vue'),
            meta: { title: '首页', icon: 'Odometer', affix: true }
          },
          // 地图页面暂时禁用（3D地图组件存在兼容性问题）
          // {
          //   path: 'map',
          //   name: 'Map',
          //   component: () => import('@/views/maps/Map1.vue'),
          //   meta: { title: '地图', icon: 'Location' }
          // }
        ]
      },

      // ==================== 信息管理 ====================
      {
        path: '',
        name: 'InfoSection',
        meta: { title: '信息管理', section: true, icon: 'Management' },
        children: [
          {
            path: 'roads',
            name: 'Roads',
            component: () => import('@/views/admin/RoadManage.vue'),
            meta: { title: '路段管理', icon: 'Guide' }
          },
          {
            path: 'vehicles',
            name: 'Vehicles',
            component: () => import('@/views/admin/VehicleManage.vue'),
            meta: { title: '车辆管理', icon: 'Van' }
          },
          {
            path: 'monitors',
            name: 'Monitors',
            component: () => import('@/views/admin/MonitorManage.vue'),
            meta: { title: '监控管理', icon: 'Monitor' }
          }
        ]
      },

      // ==================== 现场实况 ====================
      {
        path: '',
        name: 'LiveSection',
        meta: { title: '现场实况', section: true, icon: 'VideoPlay' },
        children: [
          {
            path: 'monitors/video',
            name: 'MonitorVideo',
            component: () => import('@/views/admin/MonitorVideo.vue'),
            meta: { title: '监控视频', icon: 'VideoCamera' }
          },
          {
            path: 'live/demo',
            name: 'LiveDemo',
            component: () => import('@/views/admin/live/LiveDemo.vue'),
            meta: { title: '现场演示', icon: 'VideoPlay' }
          },
          {
            path: 'traffic',
            name: 'Traffic',
            component: () => import('@/views/admin/traffic/TrafficMonitor.vue'),
            meta: { title: '车流监控', icon: 'Van' }
          },
          {
            path: 'traffic/signal',
            name: 'SignalControl',
            component: () => import('@/views/admin/traffic/SignalControl.vue'),
            meta: { title: '信号控制', icon: 'Guide' }
          },
          {
            path: 'traffic/report',
            name: 'AIRecord',
            component: () => import('@/views/admin/traffic/AIRecord.vue'),
            meta: { title: '报告生成', icon: 'Document' }
          },
          {
            path: 'traffic/agent',
            name: 'TrafficAgent',
            component: () => import('@/views/admin/traffic/TrafficAgent.vue'),
            meta: { title: 'AI智能体', icon: 'MagicStick' }
          },
          {
            path: 'traffic/reports',
            name: 'AgentReports',
            component: () => import('@/views/admin/traffic/ReportManagement.vue'),
            meta: { title: '日报管理', icon: 'Document' }
          },
          {
            path: 'traffic/road-analysis',
            name: 'RoadAnalysis',
            component: () => import('@/views/admin/traffic/RoadAnalysis.vue'),
            meta: { title: '道路分析', icon: 'Guide' }
          }
        ]
      },

      // ==================== 系统管理 ====================
      {
        path: '',
        name: 'SystemSection',
        meta: { title: '系统管理', section: true, icon: 'Setting' },
        children: [
          {
            path: 'users',
            name: 'Users',
            component: () => import('@/views/admin/UserManage.vue'),
            meta: { title: '用户管理', icon: 'User' }
          },
          {
            path: 'devices',
            name: 'Devices',
            component: () => import('@/views/admin/DeviceOps.vue'),
            meta: { title: '设备管理', icon: 'Cpu' }
          }
        ]
      },

      // ==================== 工具箱 ====================
      {
        path: '',
        name: 'ToolsSection',
        meta: { title: '工具箱', section: true, icon: 'Tools' },
        children: [
          {
            path: 'test/rtsp',
            name: 'TestRTSP',
            component: () => import('@/views/test/TestRTSP.vue'),
            meta: { title: 'RTSP测试', icon: 'VideoPlay' }
          }
        ]
      }
    ]
  }
]
