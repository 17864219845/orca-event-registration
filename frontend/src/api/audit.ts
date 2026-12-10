/**
 * 操作日志 API —— 占位壳（T-01）。
 * 该文件由审计页 worker 实现，对应 docs/03 #28。
 */
import { http } from './client'
import type { AuditLog, AuditLogListQuery, Paginated } from '@/types'

/** #28 操作日志查询（admin）。 */
export async function listAuditLogs(params: AuditLogListQuery = {}): Promise<Paginated<AuditLog>> {
  return http.get<Paginated<AuditLog>>('/audit-logs', { params })
}
