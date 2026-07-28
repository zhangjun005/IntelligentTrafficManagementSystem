<template>
  <div class="map10-container">
    <div class="content">
      <div class="title">当日值班人员</div>
      <div class="list">
        <div class="item" v-for="(item, index) in staff" :key="index">
          <div class="avatar">{{ item.avatar }}</div>
          <div class="info">
            <div class="name">{{ item.name }}</div>
            <div class="role">{{ item.role }}</div>
          </div>
          <div class="status" :class="item.status">{{ item.statusText }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
const staff = [
  { avatar: '张', name: '张三', role: '值班队长', status: 'on', statusText: '在岗' },
  { avatar: '李', name: '李四', role: '监控员', status: 'on', statusText: '在岗' },
  { avatar: '王', name: '王五', role: '疏导员', status: 'break', statusText: '休息' },
  { avatar: '赵', name: '赵六', role: '安保员', status: 'on', statusText: '在岗' }
]
</script>

<style scoped lang="scss">
.map10-container {
  width: 100%;
  height: 100%;
  padding: 10px;

  .content {
    .title {
      font-size: 16px;
      color: #31abe3;
      margin-bottom: 10px;
      text-align: center;
    }

    .list {
      .item {
        display: flex;
        align-items: center;
        padding: 8px;
        margin-bottom: 6px;
        background: rgba(0, 212, 255, 0.1);
        border: 1px solid rgba(0, 212, 255, 0.3);
        border-radius: 4px;

        .avatar {
          width: 32px;
          height: 32px;
          border-radius: 50%;
          background: linear-gradient(135deg, #00d4ff, #0066ff);
          color: #fff;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 14px;
          font-weight: bold;
          margin-right: 10px;
        }

        .info {
          flex: 1;

          .name {
            color: #fff;
            font-size: 13px;
          }

          .role {
            color: #888;
            font-size: 11px;
          }
        }

        .status {
          padding: 2px 8px;
          border-radius: 3px;
          font-size: 11px;

          &.on {
            background: rgba(0, 255, 0, 0.2);
            color: #00ff00;
          }

          &.break {
            background: rgba(255, 170, 0, 0.2);
            color: #ffaa00;
          }
        }
      }
    }
  }
}
</style>
