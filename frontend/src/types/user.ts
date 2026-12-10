import type { UserRole, UserStatus, UserSortField, SortParam } from './enums'
import type { PageQuery } from './common'

/** 用户详情（03 §6.12 UserDetail）；密码只写不读。 */
export interface UserDetail {
  id: string
  username: string
  display_name: string
  email: string | null
  role: UserRole
  status: UserStatus
  last_login_at: string | null
  created_at: string
  updated_at: string
}

export interface UserListQuery extends PageQuery {
  role?: UserRole
  status?: UserStatus
  q?: string
  sort?: SortParam<UserSortField>
}

export interface CreateUserRequest {
  username: string
  display_name: string
  email?: string | null
  role?: UserRole
  password: string
}

/** `username` 创建后不可修改（03 §5.2 #7）。 */
export interface UpdateUserRequest {
  display_name?: string
  email?: string | null
  role?: UserRole
  status?: UserStatus
  password?: string
}
