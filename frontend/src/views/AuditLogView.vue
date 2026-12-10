<template>
  <div class="audit-log-view">
    <PageHeader title="操作日志" description="按操作人、动作、资源与时间范围查询审计日志" />

    <ForbiddenState v-if="!allowed" />
    <el-card v-else shadow="never">
      <div class="filter-bar">
        <el-input
          v-model="filters.q"
          placeholder="操作人用户名/显示名"
          clearable
          data-test="audit-actor-filter"
          @keyup.enter="applyFilters"
        />
        <el-input
          v-model="filters.actorId"
          placeholder="操作人 ID"
          clearable
          @keyup.enter="applyFilters"
        />
        <el-select
          v-model="filters.action"
          placeholder="动作"
          clearable
          data-test="audit-action-filter"
        >
          <el-option
            v-for="item in AUDIT_ACTION_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-select v-model="filters.resourceType" placeholder="资源类型" clearable>
          <el-option
            v-for="item in RESOURCE_TYPE_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-input
          v-model="filters.resourceId"
          placeholder="资源 ID"
          clearable
          @keyup.enter="applyFilters"
        />
        <el-input
          v-model="filters.requestId"
          placeholder="请求 ID"
          clearable
          @keyup.enter="applyFilters"
        />
        <el-date-picker
          v-model="dateRange"
          type="datetimerange"
          start-placeholder="开始时间"
          end-placeholder="结束时间"
          unlink-panels
          class="filter-bar__range"
          data-test="audit-time-filter"
        />
        <div class="filter-bar__actions">
          <el-button type="primary" data-test="audit-query" @click="applyFilters">
            查询
          </el-button>
          <el-button @click="resetFilters">重置</el-button>
        </div>
      </div>

      <ForbiddenState v-if="forbidden" />
      <ErrorState v-else-if="error" :error="error" @retry="reload" />
      <LoadingState v-else-if="loading && logs === null" />
      <template v-else>
        <EmptyState v-if="!logs || logs.length === 0" description="该条件下暂无日志" />
        <AuditLogTable v-else :logs="logs" :loading="loading" @detail="showDetail" />
        <PaginationBar
          :page="page"
          :page-size="pageSize"
          :total="total"
          @update:page="onPageChange"
          @update:page-size="onPageSizeChange"
        />
      </template>
    </el-card>

    <el-drawer v-model="detailVisible" title="日志详情" size="min(560px, 92vw)" destroy-on-close>
      <template v-if="selected">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="时间">
            {{ formatDateTime(selected.created_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="操作人">
            {{ selected.actor?.display_name || selected.actor?.username || '—' }}
            <span v-if="selected.actor?.username" class="detail-muted">
              @{{ selected.actor.username }}
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="角色">
            {{ ROLE_LABELS[selected.actor_role] }}
          </el-descriptions-item>
          <el-descriptions-item label="动作">
            {{ AUDIT_ACTION_LABELS[selected.action] }}
            <span class="detail-code">{{ selected.action }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="资源类型">
            {{ RESOURCE_TYPE_LABELS[selected.resource_type] }}
          </el-descriptions-item>
          <el-descriptions-item label="资源 ID">
            {{ selected.resource_id || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="摘要">
            {{ selected.summary || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="IP">
            {{ selected.ip || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="请求 ID">
            <CopyText v-if="selected.request_id" :text="selected.request_id" />
            <span v-else>—</span>
          </el-descriptions-item>
        </el-descriptions>

        <h4 class="detail-title">详情</h4>
        <pre class="detail-json">{{ prettyDetail }}</pre>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import AuditLogTable from '@/components/AuditLogTable.vue'
import CopyText from '@/components/CopyText.vue'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { ApiError } from '@/api/client'
import { listAuditLogs } from '@/api/audit'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePagination } from '@/composables/usePagination'
import { usePermission } from '@/composables/usePermission'
import {
  AUDIT_ACTION_LABELS,
  AUDIT_ACTION_OPTIONS,
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPE_OPTIONS,
  ROLE_LABELS,
} from '@/constants/enums'
import { formatDateTime, toIsoWithOffset } from '@/utils/time'
import type { AuditAction, AuditLog, AuditLogListQuery, ResourceType } from '@/types'

const { can } = usePermission()
const allowed = computed(() => can('audit.view'))

const { page, pageSize, total, setPage, setPageSize, reset } = usePagination()

const filters = reactive<{
  q: string
  actorId: string
  action: AuditAction | ''
  resourceType: ResourceType | ''
  resourceId: string
  requestId: string
}>({
  q: '',
  actorId: '',
  action: '',
  resourceType: '',
  resourceId: '',
  requestId: '',
})

const dateRange = ref<[Date, Date] | null>(defaultDateRange())

function defaultDateRange(): [Date, Date] {
  const end = new Date()
  const start = new Date(end.getTime() - 7 * 24 * 60 * 60 * 1000)
  return [start, end]
}

function buildQuery(): AuditLogListQuery {
  const query: AuditLogListQuery = { sort: '-created_at' }
  const q = filters.q.trim()
  const actorId = filters.actorId.trim()
  const resourceId = filters.resourceId.trim()
  const requestId = filters.requestId.trim()
  if (q) query.q = q
  if (actorId) query.actor_id = actorId
  if (filters.action) query.action = filters.action
  if (filters.resourceType) query.resource_type = filters.resourceType
  if (resourceId) query.resource_id = resourceId
  if (requestId) query.request_id = requestId
  if (dateRange.value) {
    query.created_from = toIsoWithOffset(dateRange.value[0])
    query.created_to = toIsoWithOffset(dateRange.value[1])
  }
  return query
}

async function fetchLogs(): Promise<AuditLog[]> {
  if (!allowed.value) throw new ApiError(403, 'FORBIDDEN', '没有权限查看操作日志')
  const response = await listAuditLogs({
    ...buildQuery(),
    page: page.value,
    page_size: pageSize.value,
  })
  total.value = response.meta.total
  return response.data
}

const {
  data: logs,
  loading,
  error,
  forbidden,
  reload,
} = useAsyncState(fetchLogs, {
  immediate: allowed.value,
})

function applyFilters(): void {
  reset()
  void reload()
}

function resetFilters(): void {
  filters.q = ''
  filters.actorId = ''
  filters.action = ''
  filters.resourceType = ''
  filters.resourceId = ''
  filters.requestId = ''
  dateRange.value = defaultDateRange()
  reset()
  void reload()
}

function onPageChange(value: number): void {
  setPage(value)
  void reload()
}

function onPageSizeChange(value: number): void {
  setPageSize(value)
  void reload()
}

const selected = ref<AuditLog | null>(null)
const detailVisible = ref(false)

function showDetail(log: AuditLog): void {
  selected.value = log
  detailVisible.value = true
}

const prettyDetail = computed(() => {
  if (!selected.value?.detail) return '—'
  try {
    return JSON.stringify(selected.value.detail, null, 2)
  } catch {
    return '—'
  }
})
</script>

<style scoped>
.filter-bar {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

/*
 * 日期范围独占一行，操作按钮另起一行：Element Plus 的 datetimerange
 * 默认宽度 400px 且带 min-content，若与按钮同排会把按钮挤出网格列，
 * 导致按钮中心被日期控件拦截（D-QA-01）。独占行 + min-width:0 可
 * 保证 1440/768/375 三档宽度下都不重叠。
 */
/* Element Plus 不会把父组件的 scope id 透传到日期控件根节点，
 * 因此必须用 :deep() 命中 `.filter-bar__range` 本身。 */
.filter-bar :deep(.filter-bar__range) {
  grid-column: 1 / -1;
  width: 100%;
  min-width: 0;
}

.filter-bar :deep(.filter-bar__range .el-range-input) {
  min-width: 0;
}

.filter-bar__actions {
  grid-column: 1 / -1;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.detail-muted,
.detail-code {
  margin-left: 6px;
  color: #909399;
  font-size: 12px;
}

.detail-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.detail-title {
  margin: 20px 0 8px;
  color: #303133;
  font-size: 14px;
}

.detail-json {
  margin: 0;
  padding: 12px;
  overflow-x: auto;
  background: #f5f7fa;
  border-radius: 6px;
  color: #303133;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}

@media (max-width: 1279px) {
  .filter-bar {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 767px) {
  .filter-bar {
    grid-template-columns: 1fr;
  }

  .filter-bar__actions {
    justify-content: flex-end;
  }

  .filter-bar__actions :deep(.el-button) {
    flex: 1;
  }
}
</style>
