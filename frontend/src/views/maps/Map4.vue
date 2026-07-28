<template>
  <div class="card-list">
    <div
      v-for="(item, index) in data"
      :key="index"
      class="card"
      :style="{ borderTopColor: item.color }"
    >
      <dv-border-box-8 style="padding: 5px; width: 100%; height: 100%;">
        <div class="icon">
          <img :src="item.icon" class="icon-img" :style="{ width: iconSize + 'px', height: iconSize + 'px' }" />
        </div>
        <div class="content">
          <div class="title" :style="{ color: item.color }">{{ item.title }}</div>
          <div class="value">{{ item.value }}</div>
        </div>
      </dv-border-box-8>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { BorderBox8 as DvBorderBox8 } from 'datav-vue3/es/components/border-box-8'
import monitorIcon from '@/assets/map/monitor1.png'
import roadIcon from '@/assets/map/road1.png'
import warningIcon from '@/assets/map/warning1.png'

const iconSize = 40

const data = [
  { title: '工作监控', value: '12/12', color: '#fff', icon: monitorIcon },
  { title: '拥挤路口', value: '2/12', color: '#fff', icon: roadIcon },
  { title: '违规路口', value: '0/12', color: '#fff', icon: warningIcon }
]
</script>

<style scoped>
.card-list {
  display: flex;
  gap: 10px;
  width: 100%;
  height: 100%;
  padding: 5px;
  box-sizing: border-box;
}

.card {
  display: flex;
  flex-direction: column;
  align-items: center;
  border-radius: 8px;
  width: 100%;
  height: 100%;
  border-top: 3px solid;
  min-width: 0;
}

.icon {
  margin-top: 5px;
  flex: 1;
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 0;
}

.icon-img {
  object-fit: contain;
  max-width: 100%;
  max-height: 100%;
}

.content {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #fff;
  min-height: 0;
}

.title {
  font-size: 14px;
  font-weight: bold;
  white-space: nowrap;
}

.value {
  text-align: center;
  width: 100%;
  font-size: 16px;
  white-space: nowrap;
}
</style>
