import { defineStore } from 'pinia'

export const useTagsViewStore = defineStore('tagsView', {
  state: () => ({
    visitedViews: [],
    cachedViews: [],
    maxVisitedViews: 50
  }),

  actions: {
    addView(view) {
      this.addVisitedView(view)
      this.addCachedView(view)
    },
    addVisitedView(view) {
      if (this.visitedViews.some(v => v.path === view.path)) return
      this.visitedViews.push(
        Object.assign({}, view, {
          title: view.meta.title || 'no-name',
          name: view.name
        })
      )
      // Limit the number of visited views
      if (this.visitedViews.length > this.maxVisitedViews) {
        this.visitedViews.splice(1, 1) // Keep the first (Dashboard) always
      }
    },
    addCachedView(view) {
      if (this.cachedViews.includes(view.name)) return
      if (!view.meta.noCache) {
        this.cachedViews.push(view.name)
      }
    },
    delView(view) {
      return new Promise(resolve => {
        const index = this.visitedViews.findIndex(v => v.path === view.path)
        index > -1 && this.visitedViews.splice(index, 1)
        const cacheIndex = this.cachedViews.indexOf(view.name)
        cacheIndex > -1 && this.cachedViews.splice(cacheIndex, 1)
        resolve({
          visitedViews: [...this.visitedViews],
          cachedViews: [...this.cachedViews]
        })
      })
    },
    delOtherViews(view) {
      this.visitedViews = this.visitedViews.filter(v => {
        return v.meta.affix || v.path === view.path
      })
      const index = this.cachedViews.indexOf(view.name)
      if (index > -1) {
        this.cachedViews = this.cachedViews.slice(index, index + 1)
      } else {
        this.cachedViews = []
      }
    },
    delAllViews() {
      return new Promise(resolve => {
        // keep affix tags
        const affixTags = this.visitedViews.filter(tag => tag.meta && tag.meta.affix)
        this.visitedViews = affixTags
        this.cachedViews = []
        resolve({
          visitedViews: [...this.visitedViews],
          cachedViews: [...this.cachedViews]
        })
      })
    },
    updateVisitedView(view) {
      for (let v of this.visitedViews) {
        if (v.path === view.path) {
          Object.assign(v, view)
          break
        }
      }
    },
    delLeftViews(view) {
      return new Promise(resolve => {
        const index = this.visitedViews.findIndex(v => v.path === view.path)
        if (index > -1) {
          this.visitedViews = this.visitedViews.filter((item, idx) => {
            if (idx === 0) return true // Dashboard
            if (idx >= index) return true
            const cacheIndex = this.cachedViews.indexOf(item.name)
            if (cacheIndex > -1) this.cachedViews.splice(cacheIndex, 1)
            return false
          })
        }
        resolve([...this.visitedViews])
      })
    },
    delRightViews(view) {
      return new Promise(resolve => {
        const index = this.visitedViews.findIndex(v => v.path === view.path)
        if (index > -1) {
          this.visitedViews = this.visitedViews.filter((item, idx) => {
            if (idx === 0) return true
            if (idx <= index) return true
            const cacheIndex = this.cachedViews.indexOf(item.name)
            if (cacheIndex > -1) this.cachedViews.splice(cacheIndex, 1)
            return false
          })
        }
        resolve([...this.visitedViews])
      })
    }
  }
})
