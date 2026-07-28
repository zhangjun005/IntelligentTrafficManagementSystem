import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
// import * as ElementPlusIconsVue from '@element-plus/icons-vue' // 移除未使用的图标导入
import router from './router'
import { setupPermissionGuard } from './permission'
import permissionDirective from './directives/permission'
import App from './App.vue'

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus)

setupPermissionGuard(router)

for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}

app.directive('permission', permissionDirective)

app.mount('#app')
