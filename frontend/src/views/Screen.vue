<template>
  <ScaleScreen
    :width="1920"
    :height="1180"
    :autoScale="true"
    :fullScreen="false"
    class="scale-wrap"
  >
    <div class="bigbox">
      <dv-loading v-if="loading">Loading...</dv-loading>
      <div v-else class="host-body">
        <!-- 头部 -->
        <div class="title_wrap">
          <div class="zuojuxing"></div>
          <div class="youjuxing"></div>
          <div class="guang"></div>
          <div class="title-center">
            <div class="title">
              <span class="title-text">交通枢纽智慧中心</span>
            </div>
          </div>
          <div class="timers">
            {{ dateYear }} {{ dateWeek }} {{ dateDay }}
          </div>
        </div>

        <!-- 主体页面盒子 -->
        <div class="mainbox">
          <!-- 左侧列 -->
          <div class="column">
            <dv-border-box-1 style="height: 360px;">
              <div class="panel7">
                <Map4 />
                <Map9 />
              </div>
            </dv-border-box-1>
            <dv-border-box-12 style="height: 360px;">
              <div class="panel8">
                <Map2 />
              </div>
            </dv-border-box-12>
            <dv-border-box-12 style="height: 360px;">
              <div class="panel9">
                <Map3 />
              </div>
            </dv-border-box-12>
          </div>

          <!-- 中间列 -->
          <div class="column">
            <dv-border-box-12 style="height: 180px;">
              <div class="panel10">
                <ItemWrap title="当日值班人员">
                  <Map10 />
                </ItemWrap>
              </div>
            </dv-border-box-12>
            <dv-border-box-12 style="height: 900px;">
              <div class="panel2">
                <ItemWrap title="监控总览">
                  <Map5 />
                </ItemWrap>
              </div>
            </dv-border-box-12>
          </div>

          <!-- 中间大屏列 -->
          <div class="column">
            <dv-border-box-13 style="height: 600px;">
              <div class="panel3">
                <ItemWrap title="地图监控">
                  <Map1 />
                </ItemWrap>
              </div>
            </dv-border-box-13>
            <dv-border-box-12 style="height: 480px;">
              <div class="panel4">
                <ItemWrap title="重点监测区域">
                  <Map6 />
                </ItemWrap>
              </div>
            </dv-border-box-12>
          </div>

          <!-- 右侧列 -->
          <div class="column">
            <dv-border-box-12 style="height: 480px;">
              <div class="panel6">
                <ItemWrap title="异常车辆跟踪">
                  <Map7 />
                </ItemWrap>
              </div>
            </dv-border-box-12>
            <dv-border-box-12 style="height: 600px;">
              <div class="panel5">
                <ItemWrap title="车流量统计">
                  <Map8 />
                </ItemWrap>
              </div>
            </dv-border-box-12>
          </div>
        </div>
      </div>
    </div>
  </ScaleScreen>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, defineAsyncComponent } from 'vue'
import ScaleScreen from 'vue3-scale-box'
import ItemWrap from './components/ItemWrap.vue'

// DataView 组件
import { BorderBox1 as DvBorderBox1 } from 'datav-vue3/es/components/border-box-1'
import { BorderBox12 as DvBorderBox12 } from 'datav-vue3/es/components/border-box-12'
import { BorderBox13 as DvBorderBox13 } from 'datav-vue3/es/components/border-box-13'
import { Loading as DvLoading } from 'datav-vue3/es/components/loading'

// 懒加载地图组件（带 loading 状态）
const loadingOptions = {
  loading: true,
  delay: 200,  // 延迟加载，减少初始带宽压力
  timeout: 30000
}

const Map1 = defineAsyncComponent(() => import('./maps/Map1.vue'))
const Map2 = defineAsyncComponent(() => import('./maps/Map2.vue'))
const Map3 = defineAsyncComponent(() => import('./maps/Map3.vue'))
const Map4 = defineAsyncComponent(() => import('./maps/Map4.vue'))
const Map5 = defineAsyncComponent(() => import('./maps/Map5.vue'))
const Map6 = defineAsyncComponent(() => import('./maps/Map6.vue'))
const Map7 = defineAsyncComponent(() => import('./maps/Map7.vue'))
const Map8 = defineAsyncComponent(() => import('./maps/Map8.vue'))
const Map9 = defineAsyncComponent(() => import('./maps/Map9.vue'))
const Map10 = defineAsyncComponent(() => import('./maps/Map10.vue'))

const loading = ref(true)
const dateDay = ref('')
const dateYear = ref('')
const dateWeek = ref('')
const weekday = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
let timing = null

const timeFn = () => {
  timing = setInterval(() => {
    const now = new Date()
    const hours = String(now.getHours()).padStart(2, '0')
    const minutes = String(now.getMinutes()).padStart(2, '0')
    const seconds = String(now.getSeconds()).padStart(2, '0')
    dateDay.value = `${hours}: ${minutes}: ${seconds}`
    dateYear.value = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
    dateWeek.value = weekday[now.getDay()]
  }, 1000)
}

const cancelLoading = () => {
  setTimeout(() => {
    loading.value = false
  }, 800)
}

onMounted(() => {
  timeFn()
  cancelLoading()
})

onBeforeUnmount(() => {
  if (timing) {
    clearInterval(timing)
  }
})
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body {
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: #0a0e27;
}

#app {
  width: 100%;
  height: 100%;
}

.scale-wrap {
  width: 100%;
  height: 100%;
}

.bigbox {
  width: 1920px;
  height: 1180px;
  padding: 16px 16px 10px 16px;
  box-sizing: border-box;
  background: url('@/assets/img/pageBg.png') no-repeat;
  background-size: cover;
  background-position: center center;
}

.host-body {
  height: 100%;
}

.title_wrap {
  height: 60px;
  background-image: url('@/assets/img/top.png');
  background-size: cover;
  background-position: center center;
  position: relative;
  margin-bottom: 4px;
  display: flex;
  justify-content: center;
  align-items: center;
}

.guang {
  position: absolute;
  bottom: -26px;
  background-image: url('@/assets/img/guang.png');
  background-position: 80px center;
  width: 100%;
  height: 56px;
}

.zuojuxing,
.you juxing {
  position: absolute;
  top: -2px;
  width: 140px;
  height: 6px;
  background-image: url('@/assets/img/headers/juxing1.png');
}

.zuojuxing {
  left: 11%;
}

.youjuxing {
  right: 11%;
  transform: rotate(180deg);
}

.title-center {
  display: flex;
  align-items: center;
}

.title {
  position: relative;
  text-align: center;
}

.title-text {
  font-size: 38px;
  font-weight: 900;
  letter-spacing: 6px;
  background: linear-gradient(92deg, #0072FF 0%, #00EAFF 48.8525390625%, #01AAFF 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.timers {
  position: absolute;
  right: 0;
  top: 30px;
  font-size: 18px;
  color: white;
  display: flex;
  align-items: center;
}

.mainbox {
  display: flex;
  min-width: 1024px;
  max-width: 1920px;
  min-height: 1010px;
  margin: 0 auto;
  padding: 10px 10px 0;
}

.mainbox .column {
  flex: 3;
  margin: 0 12px;
}

.mainbox .column:nth-child(1) {
  flex: 3;
}

.mainbox .column:nth-child(2) {
  flex: 3;
}

.mainbox .column:nth-child(3) {
  position: relative;
  flex: 7;
  margin: 0 12px;
}

.mainbox .column:nth-child(4) {
  flex: 3;
}

.panel7,
.panel8,
.panel9,
.panel10,
.panel2,
.panel3,
.panel4,
.panel5,
.panel6 {
  position: relative;
  margin-bottom: 0.1875rem;
  padding: 10px;
  display: flex;
  flex-direction: column;
  height: 100%;
  box-sizing: border-box;
}

.panel7 { height: 360px; }
.panel8 { height: 360px; }
.panel9 { height: 360px; }
.panel10 { height: 180px; }
.panel2 { height: 900px; }
.panel3 { height: 600px; }
.panel4 { height: 480px; }
.panel5 { height: 600px; }
.panel6 { height: 480px; }
</style>
