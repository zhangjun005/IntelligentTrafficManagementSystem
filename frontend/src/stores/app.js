import { defineStore } from 'pinia'

export const useAppStore = defineStore('app', {
  state: () => ({
    device: 'desktop',
    sidebar: {
      opened: true,
      withoutAnimation: false
    },
    isMobile: false,
    sidebarLogo: true
  }),

  actions: {
    toggleSideBar() {
      if (this.sidebar.opened) {
        this.sidebar.withoutAnimation = false
      }
      this.sidebar.opened = !this.sidebar.opened
    },
    closeSideBar({ withoutAnimation = false } = {}) {
      this.sidebar.withoutAnimation = withoutAnimation
      this.sidebar.opened = false
    },
    toggleDevice(val) {
      this.device = val
    }
  }
})
