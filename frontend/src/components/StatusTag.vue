<template>
  <el-tag :type="tagType" disable-transitions>{{ label }}</el-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  EVENT_STATUS_LABELS,
  EVENT_STATUS_TAG_TYPES,
  REGISTRATION_STATUS_LABELS,
  REGISTRATION_STATUS_TAG_TYPES,
  USER_STATUS_LABELS,
  USER_STATUS_TAG_TYPES,
  type TagType,
} from '@/constants/enums'
import type { EventStatus, RegistrationStatus, UserStatus } from '@/types'

type StatusKind = 'event' | 'registration' | 'user'
type StatusValue = EventStatus | RegistrationStatus | UserStatus

const props = defineProps<{
  kind: StatusKind
  status: StatusValue
}>()

const label = computed<string>(() => {
  switch (props.kind) {
    case 'event':
      return EVENT_STATUS_LABELS[props.status as EventStatus]
    case 'registration':
      return REGISTRATION_STATUS_LABELS[props.status as RegistrationStatus]
    case 'user':
      return USER_STATUS_LABELS[props.status as UserStatus]
    default:
      return ''
  }
})

const tagType = computed<TagType>(() => {
  switch (props.kind) {
    case 'event':
      return EVENT_STATUS_TAG_TYPES[props.status as EventStatus]
    case 'registration':
      return REGISTRATION_STATUS_TAG_TYPES[props.status as RegistrationStatus]
    case 'user':
      return USER_STATUS_TAG_TYPES[props.status as UserStatus]
    default:
      return 'info'
  }
})
</script>
