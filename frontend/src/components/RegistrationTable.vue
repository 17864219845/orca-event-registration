<template>
  <el-table
    v-loading="loading"
    :data="items"
    row-key="id"
    stripe
    class="registration-table"
    data-test="registration-table"
  >
    <el-table-column label="序号" width="70">
      <template #default="{ $index }">{{ startIndex + $index + 1 }}</template>
    </el-table-column>
    <el-table-column prop="user.username" label="用户名" min-width="120" />
    <el-table-column prop="user.display_name" label="显示名" min-width="120" />
    <el-table-column label="报名状态" width="110">
      <template #default="{ row }">
        <StatusTag kind="registration" :status="row.status" />
      </template>
    </el-table-column>
    <el-table-column label="报名时间" min-width="150">
      <template #default="{ row }">{{ formatDateTime(row.registered_at) }}</template>
    </el-table-column>
    <el-table-column label="签到时间" min-width="150">
      <template #default="{ row }">{{ formatDateTime(row.checked_in_at) }}</template>
    </el-table-column>
    <el-table-column label="签到人" min-width="120">
      <template #default="{ row }">{{ row.checked_in_by?.display_name ?? '—' }}</template>
    </el-table-column>
    <el-table-column label="操作" width="170" fixed="right">
      <template #default="{ row }">
        <CheckInButton
          v-if="canCheckIn(row)"
          :loading="checkingIds.includes(row.id)"
          @click="emit('check-in', row)"
        />
        <el-button
          v-if="canCancel(row)"
          link
          type="danger"
          :loading="cancellingIds.includes(row.id)"
          @click="emit('cancel', row)"
        >
          取消报名
        </el-button>
        <span v-if="!canCheckIn(row) && !canCancel(row)" class="table-empty-op">—</span>
      </template>
    </el-table-column>
  </el-table>
</template>

<script setup lang="ts">
import CheckInButton from '@/components/CheckInButton.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  canCancelRegistration,
  canCheckInRegistration,
} from '@/utils/registration'
import { formatDateTime } from '@/utils/time'
import type { EventStatus, RegistrationSummary } from '@/types'

const props = withDefaults(
  defineProps<{
    items: RegistrationSummary[]
    eventStatus: EventStatus
    startAt: string
    startIndex?: number
    isAdmin?: boolean
    loading?: boolean
    checkingIds?: string[]
    cancellingIds?: string[]
  }>(),
  {
    startIndex: 0,
    isAdmin: false,
    loading: false,
    checkingIds: () => [],
    cancellingIds: () => [],
  },
)

const emit = defineEmits<{
  'check-in': [row: RegistrationSummary]
  cancel: [row: RegistrationSummary]
}>()

function canCheckIn(row: RegistrationSummary): boolean {
  return canCheckInRegistration(props.eventStatus, row.status)
}

function canCancel(row: RegistrationSummary): boolean {
  return canCancelRegistration(
    props.eventStatus,
    props.startAt,
    row.status,
    props.isAdmin,
  )
}
</script>

<style scoped>
.table-empty-op {
  color: #c0c4cc;
}
</style>
