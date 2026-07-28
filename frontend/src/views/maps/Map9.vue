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
import discarIcon from '@/assets/map/discar1.png'
import dangercarIcon from '@/assets/map/dangercar1.png'
import carIcon from '@/assets/map/car1.png'

const iconSize = 40

const data = [
  { title: '违规车辆', value: '2辆', color: '#fff', icon: discarIcon },
  { title: '危险车辆', value: '无', color: '#fff', icon: dangercarIcon },
  { title: '事故风险', value: '安全', color: '#fff', icon: carIcon }
]
</script>

<style scoped>
.card-list {
  display: flex;
  gap: 5px;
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
