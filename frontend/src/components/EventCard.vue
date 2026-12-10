<template>
  <el-card
    class="event-card"
    shadow="hover"
    data-test="event-card"
    tabindex="0"
    role="button"
    @click="emit('open')"
    @keydown.enter="emit('open')"
  >
    <div class="event-card__header">
      <h3 class="event-card__title">{{ event.title }}</h3>
      <StatusTag kind="event" :status="event.status" />
    </div>

    <div class="event-card__meta">
      <span class="event-card__category">{{ event.category.name }}</span>
      <span>{{ formatDateTime(event.start_at) }} ~ {{ formatDateTime(event.end_at) }}</span>
      <span>{{ event.location }}</span>
      <span>报名截止：{{ formatDateTime(event.registration_deadline) }}</span>
    </div>

    <CapacityBar :active-count="event.active_count" :capacity="event.capacity" />

    <EventOverdueNotice :status="event.status" :end-at="event.end_at" />

    <div class="event-card__actions" @click.stop>
      <el-button type="primary" link @click="emit('open')">查看详情</el-button>
      <el-button v-if="canManage" type="primary" link @click="emit('manage')">管理</el-button>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import CapacityBar from '@/components/CapacityBar.vue'
import EventOverdueNotice from '@/components/EventOverdueNotice.vue'
import StatusTag from '@/components/StatusTag.vue'
import { formatDateTime } from '@/utils/time'
import type { EventSummary } from '@/types'

defineProps<{
  event: EventSummary
  canManage: boolean
}>()

const emit = defineEmits<{
  open: []
  manage: []
}>()
</script>

<style scoped>
.event-card {
  cursor: pointer;
  height: 100%;
}

.event-card__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.event-card__title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
  word-break: break-word;
}

.event-card__meta {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 12px;
  color: #606266;
  font-size: 13px;
}

.event-card__category {
  color: #409eff;
}

.event-card :deep(.capacity-bar) {
  margin-bottom: 12px;
}

.event-card :deep(.el-alert) {
  margin-bottom: 12px;
}

.event-card__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  border-top: 1px solid #ebeef5;
  padding-top: 12px;
}
</style>
