<template>
  <div class="lr_titles">
    <div class="item_title" v-if="title !== ''">
      <div class="zuo"></div>
      <span class="title-inner">{{ title }}</span>
      <div class="you"></div>
    </div>
    <div :class="title !== '' ? 'item_title_content' : 'item_title_content_def'">
      <slot></slot>
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    default: ''
  }
})
</script>

<style scoped lang="scss">
$item-title-height: 38px;

.lr_titles {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;

  .item_title {
    height: $item-title-height;
    line-height: $item-title-height;
    width: 100%;
    color: #31abe3;
    text-align: center;
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;

    .zuo,
    .you {
      width: 58px;
      height: 14px;
      background-image: url('@/assets/map/zuo.png');
      background-size: contain;
      background-repeat: no-repeat;
    }

    .you {
      transform: rotate(180deg);
    }

    .title-inner {
      font-size: 20px;
      font-weight: 900;
      letter-spacing: 3px;
      margin: 0 10px;
      background: linear-gradient(92deg, #0072ff 0%, #00eaff 48.85%, #01aaff 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
  }

  .item_title_content {
    flex: 1;
    min-height: 0;
    overflow: hidden;
  }

  .item_title_content_def {
    width: 100%;
    height: 100%;
  }
}
</style>
