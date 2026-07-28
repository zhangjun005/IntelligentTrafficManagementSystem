<template>
  <div id="search-box" :class="{ 'show': isShow }" v-click-outside="handleClickOutside">
    <div class="search-icon" @click="handleToggle">
      <el-icon><Search /></el-icon>
    </div>
    <el-select
      ref="searchInput"
      v-model="searchWord"
      :remote-method="querySearch"
      filterable
      default-first-option
      remote
      placeholder="Search..."
      class="search-input"
      @focus="handleFocus"
      @blur="handleBlur"
      @select="handleSelect"
    >
      <el-option
        v-for="item in searchResults"
        :key="item.path"
        :label="item.title"
        :value="item.path"
      >
        <div class="search-result-item">
          <span>{{ item.title }}</span>
          <span class="path">{{ item.path }}</span>
        </div>
      </el-option>
    </el-select>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import Fuse from 'fuse.js'
import { asyncRoutes } from '@/stores/permission'

const router = useRouter()
const isShow = ref(false)
const searchWord = ref('')
const searchResults = ref([])
const searchInput = ref(null)
const fuse = ref(null)

const routes = computed(() => {
  const res = []
  const getRoutes = (routes, basePath = '') => {
    routes.forEach(route => {
      if (route.hidden) return
      const data = {
        title: route.meta && route.meta.title ? route.meta.title : route.name,
        path: basePath + route.path,
        icon: route.meta && route.meta.icon
      }
      res.push(data)
      if (route.children) {
        getRoutes(route.children, route.path + '/')
      }
    })
  }
  getRoutes(asyncRoutes)
  return res
})

const initFuse = () => {
  fuse.value = new Fuse(routes.value, {
    shouldSort: true,
    threshold: 0.4,
    location: 0,
    distance: 100,
    maxPatternLength: 32,
    minMatchCharLength: 1,
    keys: [
      { name: 'title', weight: 0.7 },
      { name: 'path', weight: 0.3 }
    ]
  })
}

const querySearch = (query) => {
  if (query !== '') {
    searchResults.value = fuse.value.search(query).map(result => result.item)
  } else {
    searchResults.value = []
  }
}

const handleToggle = () => {
  isShow.value = !isShow.value
  if (isShow.value) {
    nextTick(() => {
      searchInput.value.focus()
    })
  }
}

const handleFocus = () => {
  // optional
}

const handleBlur = () => {
  // optional
}

const handleSelect = (item) => {
  router.push(item)
  searchWord.value = ''
  searchResults.value = []
  isShow.value = false
}

const handleClickOutside = () => {
  isShow.value = false
}

onMounted(() => {
  initFuse()
})

// Re-init when routes change
watch(routes, () => {
  initFuse()
})
</script>

<style scoped>
#search-box {
  display: inline-block;
  position: relative;
  margin-right: 10px;
}

.search-icon {
  cursor: pointer;
  font-size: 18px;
  vertical-align: middle;
}

.search-input {
  width: 0;
  opacity: 0;
  transition: width 0.3s, opacity 0.3s;
}

#search-box.show .search-input {
  width: 200px;
  opacity: 1;
}

.search-result-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.search-result-item .path {
  font-size: 12px;
  color: #999;
}
</style>
