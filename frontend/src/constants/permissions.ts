import type { UserRole } from '@/types'

/**
 * 按钮级权限表，与 03 §4 角色权限矩阵同源描述。
 * 路由守卫只做体验层拦截，服务端仍是最终判定。
 */
export const PERMISSIONS = {
  'user.manage': ['admin'],
  'category.manage': ['admin'],
  'audit.view': ['admin'],
  'event.create': ['organizer', 'admin'],
  'event.manage': ['organizer', 'admin'],
  'event.transfer': ['admin'],
  'registration.manage': ['organizer', 'admin'],
  'event.participate': ['admin', 'organizer', 'participant'],
} as const satisfies Record<string, readonly UserRole[]>

export type PermissionKey = keyof typeof PERMISSIONS
