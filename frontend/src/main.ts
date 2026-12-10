import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import { setUnauthorizedHandler } from './api/client'
import { resetSession } from './stores/session'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(ElementPlus, { locale: zhCn })

for (const [name, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, component)
}

// 401 刷新最终失败：清空会话并跳登录，保留当前路径用于登录后回跳（05 §5.2）。
setUnauthorizedHandler((redirectPath) => {
  resetSession()
  const query =
    redirectPath && !redirectPath.startsWith('/login') ? { redirect: redirectPath } : undefined
  void router.replace({ name: 'login', query })
})

app.use(router)
app.mount('#app')
