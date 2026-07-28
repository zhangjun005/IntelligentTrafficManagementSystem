<template>
  <div class="map7-container">
    <div class="content">
      <div class="title">异常车辆跟踪</div>
      <div class="list">
        <div class="item" v-for="(item, index) in cars" :key="index">
          <div class="car-info">
            <div class="plate">{{ item.plate }}</div>
            <div class="type">{{ item.type }}</div>
          </div>
          <div class="location">{{ item.location }}</div>
          <div class="time">{{ item.time }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
const cars = [
  { plate: '鄂A·12345', type: '危化品车', location: '东广场附近', time: '10:23:15' },
  { plate: '鄂B·67890', type: '超限车辆', location: '西入口', time: '10:22:08' },
  { plate: '鄂C·11111', type: '违停', location: '停车场A', time: '10:21:45' },
  { plate: '鄂D·22222', type: '异常行驶', location: '南出口', time: '10:20:33' }
]
</script>

<style scoped lang="scss">
.map7-container {
  width: 100%;
  height: 100%;
  padding: 10px;

  .content {
    .title {
      font-size: 18px;
      color: #31abe3;
      margin-bottom: 15px;
      text-align: center;
    }

    .list {
      .item {
        padding: 10px;
        margin-bottom: 8px;
        background: rgba(255, 0, 0, 0.1);
        border: 1px solid rgba(255, 0, 0, 0.3);
        border-radius: 4px;

        .car-info {
          display: flex;
          justify-content: space-between;
          margin-bottom: 5px;

          .plate {
            color: #ff0000;
            font-size: 14px;
            font-weight: bold;
          }

          .type {
            color: #ffaa00;
            font-size: 12px;
          }
        }

        .location {
          color: #fff;
          font-size: 12px;
          margin-bottom: 3px;
        }

        .time {
          color: #888;
          font-size: 11px;
          text-align: right;
        }
      }
    }
  }
}
</style>
