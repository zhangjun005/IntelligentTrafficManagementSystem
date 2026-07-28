<template>
  <div class="tags-view-container">
    <scroll-pane ref="scrollPane" class="tags-view-wrapper" @scroll="handleScroll">
      <router-link
        v-for="tag in visitedViews"
        :key="tag.path"
        :to="{ path: tag.path, query: tag.query, fullPath: tag.fullPath }"
        class="tags-view-item"
        :class="isActive(tag) ? 'active' : ''"
        @click.middle.prevent="!isAffix(tag) ? closeSelectedTag(tag) : ''"
        @contextmenu.prevent="openMenu(tag, $event)"
      >
        {{ tag.title }}
        <span v-if="!isAffix(tag)" class="close-btn" @click.prevent.stop="closeSelectedTag(tag)">
          <svg viewBox="0 0 1024 1024" width="12" height="12">
            <path d="M557.312 513.472l339.84-338.304a16.128 16.128 0 0 0 0-23.04 16.384 16.384 0 0 0-23.04 0L534.4 490.432 196.224 153.28a16.384 16.384 0 0 0-23.04 0 16.128 16.128 0 0 0 0 23.04L510.72 513.6 171.776 851.072a16.384 16.384 0 0 0 0 23.04 16.64 16.64 0 0 0 11.392 4.352 16.256 16.256 0 0 0 11.52-4.608L533.76 536.96l338.432 337.92a16.128 16.128 0 0 0 23.04 0 16.384 16.384 0 0 0 0-23.04L557.312 513.472z" fill="currentColor"/>
          </svg>
        </span>
      </router-link>
    </scroll-pane>
    <ul v-show="visible" class="contextmenu" :style="{ left: left + 'px', top: top + 'px' }">
      <li @click="refreshSelectedTag(selectedTag)">刷新</li>
      <li @click="closeSelectedTag(selectedTag)">关闭</li>
      <li @click="closeOthersTags">关闭其他</li>
      <li @click="closeAllTags(selectedTag)">关闭所有</li>
    </ul>
  </div>
</template>

<script setup>
import { ref, watch, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useTagsViewStore } from '@/stores/tagsView'
import ScrollPane from './ScrollPane.vue'

const route = useRoute()
const router = useRouter()
const tagsViewStore = useTagsViewStore()

const visible = ref(false)
const top = ref(0)
const left = ref(0)
const selectedTag = ref({})
const affixTags = ref([])

const visitedViews = computed(() => tagsViewStore.visitedViews)
const routes = computed(() => route.matched)

const isActive = (tag) => {
  return tag.path === route.path
}

const isAffix = (tag) => {
  return tag.meta && tag.meta.affix
}

const filterAffixTags = (routes) => {
  let tags = []
  routes.forEach(route => {
    if (route.meta && route.meta.affix) {
      tags.push({
        fullPath: route.fullPath,
        path: route.path,
        name: route.name,
        meta: { ...route.meta }
      })
    }
    if (route.children) {
      const tempTags = filterAffixTags(route.children)
      if (tempTags.length >= 1) {
        tags = [...tags, ...tempTags]
      }
    }
  })
  return tags
}

const initTags = () => {
  const affixTag = filterAffixTags(routes.value)
  affixTags.value = affixTag
  for (const tag of affixTag) {
    if (tag.name) {
      tagsViewStore.addVisitedView(tag)
    }
  }
}

const addTags = () => {
  const { name } = route
  if (name) {
    tagsViewStore.addView(route)
  }
  return false
}

const moveToCurrentTag = () => {
  const tags = tagsViewStore.visitedViews
  const { fullPath } = route
  const targetTag = tags.find(tag => tag.fullPath === fullPath)
  if (targetTag) {
    tagsViewStore.updateVisitedView(route)
  }
}

const refreshSelectedTag = (view) => {
  tagsViewStore.delView(view)
  return new Promise(resolve => {
    setTimeout(() => {
      router.replace({
        path: '/redirect' + view.fullPath
      })
      resolve()
    }, 100)
  })
}

const closeSelectedTag = (view) => {
  tagsViewStore.delView(view)
  if (isActive(view)) {
    toLastView(tagsViewStore.visitedViews, view)
  }
}

const closeOthersTags = () => {
  tagsViewStore.delOtherViews(selectedTag.value)
}

const closeAllTags = (view) => {
  tagsViewStore.delAllViews()
  if (!isActive(view)) {
    toLastView(tagsViewStore.visitedViews, view)
  }
}

const toLastView = (visitedViews, view) => {
  const latestView = visitedViews.slice(-1)[0]
  if (latestView) {
    router.push(latestView.fullPath)
  } else {
    router.push('/')
  }
}

const openMenu = (tag, e) => {
  visible.value = true
  left.value = e.clientX
  top.value = e.clientY
  selectedTag.value = tag
}

const closeMenu = () => {
  visible.value = false
}

const handleScroll = () => {
  closeMenu()
}

// Close menu when clicking outside
const handleClickOutside = (e) => {
  if (visible.value) {
    closeMenu()
  }
}

watch(() => route.path, () => {
  addTags()
  moveToCurrentTag()
  closeMenu()
})

watch(() => route.name, () => {
  addTags()
})

// Setup click outside listener
if (typeof window !== 'undefined') {
  document.addEventListener('click', handleClickOutside)
}

// Ensure initial tags are added
if (route.name) {
  initTags()
}
</script>

<style lang="scss" scoped>
.tags-view-container {
  height: 34px;
  width: 100%;
  background: #fff;
  border-bottom: 1px solid #d8dce5;
  box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.12), 0 0 3px 0 rgba(0, 0, 0, 0.04);

  .tags-view-wrapper {
    height: 100%;
    overflow: hidden;
  }

  .tags-view-item {
    display: inline-flex;
    align-items: center;
    position: relative;
    cursor: pointer;
    height: 26px;
    line-height: 26px;
    border: 1px solid #d8dce5;
    color: #495060;
    background: #fff;
    padding: 0 8px;
    font-size: 12px;
    margin-left: 5px;
    margin-top: 4px;
    text-decoration: none;

    &:first-of-type {
      margin-left: 15px;
    }

    &:hover {
      background: #f0f0f0;
      border-color: #b8c0cc;

      .close-btn {
        display: inline-flex;
      }
    }

    .close-btn {
      display: none;
      align-items: center;
      justify-content: center;
      width: 14px;
      height: 14px;
      margin-left: 6px;
      line-height: 14px;
      font-size: 12px;
      color: #999;
      text-align: center;
      border-radius: 50%;
      transition: all 0.3s;

      &:hover {
        background: #ccc;
        color: #fff;
      }
    }

    &.active {
      background-color: #42b983;
      color: #fff;
      border-color: #42b983;

      &::before {
        content: '';
        background: #fff;
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        margin-right: 4px;
      }

      &:hover {
        background: #3aa876;
        border-color: #3aa876;
      }

      .close-btn {
        color: #fff;

        &:hover {
          background: rgba(255, 255, 255, 0.3);
        }
      }
    }
  }

  .contextmenu {
    margin: 0;
    background: #fff;
    z-index: 9999;
    position: fixed;
    list-style-type: none;
    padding: 5px 0;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 400;
    color: #333;
    box-shadow: 2px 2px 3px 0 rgba(0, 0, 0, 0.3);

    li {
      margin: 0;
      padding: 7px 16px;
      cursor: pointer;

      &:hover {
        background: #eee;
        color: #42b983;
      }
    }
  }
}
</style>
