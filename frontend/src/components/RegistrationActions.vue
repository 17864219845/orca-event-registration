<template>
  <div class="registration-actions" data-test="registration-actions">
    <template v-if="event.status === 'published'">
      <el-tooltip :content="registerDisabledReason" :disabled="!registerDisabledReason">
        <span>
          <el-button
            data-test="register-button"
            type="primary"
            :loading="busy && canRegister"
            :disabled="!canRegister || busy"
            @click="emit('register')"
          >
            {{ event.is_registered ? '已报名' : '报名' }}
          </el-button>
        </span>
      </el-tooltip>
      <el-button
        v-if="canCancel"
        data-test="cancel-button"
        type="danger"
        plain
        :loading="busy"
        :disabled="busy"
        @click="emit('cancel')"
      >
        取消报名
      </el-button>
    </template>
    <el-tag v-else-if="event.status === 'cancelled'" type="danger">活动已取消</el-tag>
    <el-tag v-else-if="event.status === 'finished'" type="warning">活动已结束</el-tag>
    <el-tag v-else type="info">活动未发布</el-tag>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  EVENT_STATUS_LABELS,
  REGISTRATION_CLOSED_REASON_LABELS,
} from '@/constants/enums'
import { isFuture } from '@/utils/time'
import type { EventDetail } from '@/types'

const props = defineProps<{
  event: EventDetail
  busy?: boolean
}>()

const emit = defineEmits<{
  register: []
  cancel: []
}>()

/** 05 §3.3：已发布 + 服务端判定开放 + 当前无有效报名。 */
const canRegister = computed(
  () =>
    props.event.status === 'published' &&
    props.event.registration_open &&
    !props.event.is_registered,
)

/**
 * 决策 W3-S1-01：本人存在 `registered` 报名且活动未取消/未结束、报名开始时间未到。
 * 对 `my_registration` 做空值保护，不依赖 `registration_open`。
 */
const canCancel = computed(() => {
  const registration = props.event.my_registration
  if (!registration) return false
  return (
    props.event.status === 'published' &&
    registration.status === 'registered' &&
    isFuture(props.event.start_at)
  )
})

const registerDisabledReason = computed(() => {
  const event = props.event
  if (event.is_registered) return '你已报名该活动'
  if (event.status !== 'published') return EVENT_STATUS_LABELS[event.status]
  if (event.registration_open) return ''
  const reason = event.registration_closed_reason
  return reason ? REGISTRATION_CLOSED_REASON_LABELS[reason] : '报名已关闭'
})
</script>

<style scoped>
.registration-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
