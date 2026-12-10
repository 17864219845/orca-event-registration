<template>
  <div class="registration-cards" data-test="registration-cards">
    <article v-for="(row, index) in items" :key="row.id" class="registration-card">
      <div class="registration-card__head">
        <div>
          <span class="registration-card__seq">#{{ startIndex + index + 1 }}</span>
          <span class="registration-card__name">{{
            row.user.display_name || row.user.username
          }}</span>
        </div>
        <StatusTag kind="registration" :status="row.status" />
      </div>
      <dl class="registration-card__fields">
        <div>
          <dt>用户名</dt>
          <dd>{{ row.user.username }}</dd>
        </div>
        <div>
          <dt>报名时间</dt>
          <dd>{{ formatDateTime(row.registered_at) }}</dd>
        </div>
        <div>
          <dt>签到时间</dt>
          <dd>{{ formatDateTime(row.checked_in_at) }}</dd>
        </div>
        <div>
          <dt>签到人</dt>
          <dd>{{ row.checked_in_by?.display_name ?? '—' }}</dd>
        </div>
      </dl>
      <div v-if="canCheckIn(row) || canCancel(row)" class="registration-card__actions">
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
      </div>
    </article>
  </div>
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
    checkingIds?: string[]
    cancellingIds?: string[]
  }>(),
  {
    startIndex: 0,
    isAdmin: false,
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
.registration-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.registration-card {
  padding: 14px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
}

.registration-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.registration-card__seq {
  margin-right: 6px;
  color: #909399;
  font-size: 12px;
}

.registration-card__name {
  color: #303133;
  font-weight: 600;
}

.registration-card__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 12px;
  margin: 0;
}

.registration-card__fields dt {
  color: #909399;
  font-size: 12px;
}

.registration-card__fields dd {
  margin: 2px 0 0;
  color: #606266;
  font-size: 13px;
  word-break: break-all;
}

.registration-card__actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
}

@media (max-width: 374px) {
  .registration-card__fields {
    grid-template-columns: 1fr;
  }
}
</style>
