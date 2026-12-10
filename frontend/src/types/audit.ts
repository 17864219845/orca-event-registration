import type { AuditAction, AuditLogSortField, ResourceType, SortParam, UserRole } from './enums'
import type { PageQuery, UserSummary } from './common'

/** 操作日志（03 §6.12 AuditLog）。 */
export interface AuditLog {
  id: string
  actor: UserSummary | null
  actor_role: UserRole
  action: AuditAction
  resource_type: ResourceType
  resource_id: string | null
  summary: string | null
  detail: Record<string, unknown> | null
  ip: string | null
  request_id: string | null
  created_at: string
}

export interface AuditLogListQuery extends PageQuery {
  q?: string
  actor_id?: string
  action?: AuditAction
  resource_type?: ResourceType
  resource_id?: string
  request_id?: string
  created_from?: string
  created_to?: string
  sort?: SortParam<AuditLogSortField>
}
