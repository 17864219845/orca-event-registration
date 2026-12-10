<template>
  <div
    class="stats-grid"
    :class="{ 'stats-grid--loading': loading }"
    data-test="registration-stats"
  >
    <div v-for="card in cards" :key="card.key" class="stat-card">
      <div class="stat-card__label">{{ card.label }}</div>
      <div class="stat-card__value">{{ card.value }}</div>
      <div v-if="card.hint" class="stat-card__hint">{{ card.hint }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { EventStats } from '@/types'

const props = withDefaults(
  defineProps<{ stats: EventStats | null; loading?: boolean; eventCancelled?: boolean }>(),
  { loading: false, eventCancelled: false },
)

const attendanceRate = computed<string>(() => {
  const rate = props.stats?.attendance_rate
  if (rate === null || rate === undefined) return '—'
  return `${(rate * 100).toFixed(1)}%`
})

const attendanceHint = computed<string>(() => {
  if (props.stats?.attendance_rate !== null) return ''
  return props.eventCancelled ? '不适用（活动已取消）' : '不适用'
})

const cards = computed(() => [
  {
    key: 'capacity',
    label: '容量',
    value: props.stats?.capacity ?? '—',
    hint: props.stats ? `剩余 ${props.stats.remaining}` : '',
  },
  {
    key: 'active',
    label: '有效报名',
    value: props.stats?.active_count ?? '—',
    hint: props.stats ? `待签到 ${props.stats.registered_count}` : '',
  },
  {
    key: 'checked-in',
    label: '已签到',
    value: props.stats?.checked_in_count ?? '—',
    hint: '',
  },
  {
    key: 'cancelled',
    label: '已取消',
    value: props.stats?.cancelled_count ?? '—',
    hint: '',
  },
  {
    key: 'attendance',
    label: '签到率',
    value: attendanceRate.value,
    hint: attendanceHint.value,
  },
])
</script>

<style scoped>
.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stats-grid--loading {
  opacity: 0.65;
}

.stat-card {
  padding: 16px;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 6px;
}

.stat-card__label {
  color: #909399;
  font-size: 13px;
}

.stat-card__value {
  margin-top: 6px;
  color: #303133;
  font-size: 24px;
  font-weight: 600;
  line-height: 1.2;
}

.stat-card__hint {
  margin-top: 4px;
  color: #909399;
  font-size: 12px;
  line-height: 1.4;
}
</style>
