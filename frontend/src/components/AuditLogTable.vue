<template>
  <el-table
    v-loading="loading"
    :data="logs"
    row-key="id"
    stripe
    class="audit-table"
    data-test="audit-table"
  >
    <el-table-column label="时间" min-width="150">
      <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
    </el-table-column>
    <el-table-column label="操作人" min-width="140">
      <template #default="{ row }">
        <div class="actor-cell">
          <span>{{ row.actor?.display_name || row.actor?.username || '—' }}</span>
          <span v-if="row.actor?.username" class="actor-cell__username">
            @{{ row.actor.username }}
          </span>
        </div>
      </template>
    </el-table-column>
    <el-table-column label="角色" width="90">
      <template #default="{ row }">{{ roleLabel(row.actor_role) }}</template>
    </el-table-column>
    <el-table-column label="动作" min-width="150">
      <template #default="{ row }">
        <div>{{ actionLabel(row.action) }}</div>
        <div class="cell-code">{{ row.action }}</div>
      </template>
    </el-table-column>
    <el-table-column label="资源" min-width="150">
      <template #default="{ row }">
        <div>{{ resourceLabel(row.resource_type) }}</div>
        <div v-if="row.resource_id" class="cell-code" :title="row.resource_id">
          {{ shortId(row.resource_id) }}
        </div>
      </template>
    </el-table-column>
    <el-table-column label="摘要" min-width="180">
      <template #default="{ row }">{{ row.summary || '—' }}</template>
    </el-table-column>
    <el-table-column label="请求 ID" min-width="190">
      <template #default="{ row }">
        <CopyText v-if="row.request_id" :text="row.request_id" />
        <span v-else>—</span>
      </template>
    </el-table-column>
    <el-table-column label="操作" width="80" fixed="right">
      <template #default="{ row }">
        <el-button link type="primary" @click="emit('detail', row)">详情</el-button>
      </template>
    </el-table-column>
    <template #empty>
      <EmptyState description="该条件下暂无日志" />
    </template>
  </el-table>
</template>

<script setup lang="ts">
import CopyText from '@/components/CopyText.vue'
import EmptyState from '@/components/EmptyState.vue'
import { AUDIT_ACTION_LABELS, RESOURCE_TYPE_LABELS, ROLE_LABELS } from '@/constants/enums'
import { formatDateTime } from '@/utils/time'
import type { AuditAction, AuditLog, ResourceType, UserRole } from '@/types'

withDefaults(defineProps<{ logs: AuditLog[]; loading?: boolean }>(), { loading: false })

const emit = defineEmits<{ detail: [log: AuditLog] }>()

function shortId(value: string): string {
  return value.length > 12 ? `${value.slice(0, 8)}…` : value
}

function roleLabel(role: UserRole): string {
  return ROLE_LABELS[role] ?? role
}

function actionLabel(action: AuditAction): string {
  return AUDIT_ACTION_LABELS[action] ?? action
}

function resourceLabel(resource: ResourceType): string {
  return RESOURCE_TYPE_LABELS[resource] ?? resource
}
</script>

<style scoped>
.actor-cell {
  display: flex;
  flex-direction: column;
  line-height: 1.4;
}

.actor-cell__username,
.cell-code {
  color: #909399;
  font-size: 12px;
}

.cell-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  word-break: break-all;
}

.audit-table :deep(.copy-text__value) {
  display: inline-block;
  max-width: 118px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
