import { PERMISSIONS, type PermissionKey } from '@/constants/permissions'
import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types'

/**
 * 按钮级权限与角色判断统一入口（05 §6）。
 * 模板中使用 `v-if="can('event.publish')"`，不散写角色字符串。
 */
export function usePermission() {
  const auth = useAuthStore()

  function can(permission: PermissionKey): boolean {
    const roles = PERMISSIONS[permission]
    return auth.hasRole(roles)
  }

  function hasRole(roles: UserRole | readonly UserRole[]): boolean {
    return auth.hasRole(roles)
  }

  return { can, hasRole }
}
