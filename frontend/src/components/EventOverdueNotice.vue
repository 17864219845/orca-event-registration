<template>
  <el-alert
    v-if="overdue"
    data-test="event-overdue-notice"
    type="warning"
    :closable="false"
    show-icon
    title="已过结束时间仍未结束"
    description="该活动已超过结束时间但仍处于「已发布」状态，请组织者及时结束活动。"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import dayjs from 'dayjs'
import type { EventStatus } from '@/types'

/**
 * `status=published && now > end_at` 的统一提示（05 §3.2/§3.3/§3.5）。
 * 响应无服务端时间字段，按浏览器时间兜底计算；状态仍以服务端返回为准。
 */
const props = defineProps<{
  status: EventStatus
  endAt: string
}>()

const overdue = computed(() => {
  if (props.status !== 'published') return false
  const end = dayjs(props.endAt)
  return end.isValid() && dayjs().isAfter(end)
})
</script>
