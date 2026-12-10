import { http } from './client'
import type {
  ApiEnvelope,
  CreateUserRequest,
  Paginated,
  UpdateUserRequest,
  UserDetail,
  UserListQuery,
} from '@/types'

/** #4 用户列表（admin）。 */
export function listUsers(params?: UserListQuery): Promise<Paginated<UserDetail>> {
  return http.get<Paginated<UserDetail>>('/users', { params })
}

/** #5 创建用户（admin）。 */
export async function createUser(payload: CreateUserRequest): Promise<UserDetail> {
  const response = await http.post<ApiEnvelope<UserDetail>>('/users', payload)
  return response.data
}

/** #6 用户详情（admin）。 */
export async function getUser(id: string): Promise<UserDetail> {
  const response = await http.get<ApiEnvelope<UserDetail>>(`/users/${id}`)
  return response.data
}

/** #7 编辑用户（admin）；username 不可提交。 */
export async function updateUser(id: string, payload: UpdateUserRequest): Promise<UserDetail> {
  const response = await http.patch<ApiEnvelope<UserDetail>>(`/users/${id}`, payload)
  return response.data
}

/** #8 软删除用户（admin）；204 无返回体。 */
export function removeUser(id: string): Promise<void> {
  return http.delete<void>(`/users/${id}`)
}
