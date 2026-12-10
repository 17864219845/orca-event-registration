import 'vue-router'
import type { UserRole } from './enums'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    /** 公开页面：无需登录（登录 / 403 / 404）。 */
    public?: boolean
    /** 允许访问的角色；缺省表示仅需登录。 */
    roles?: UserRole[]
  }
}

export {}
