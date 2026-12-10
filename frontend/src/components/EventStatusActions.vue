<template>
  <div class="event-status-actions" data-test="event-status-actions">
    <template v-if="event.status === 'draft' && canManage">
      <el-button link type="primary" @click="emit('edit')">编辑</el-button>
      <el-button link type="success" @click="emit('publish')">发布</el-button>
      <el-button link type="danger" @click="emit('remove')">删除</el-button>
    </template>

    <template v-else-if="event.status === 'published' && canManage">
      <el-button link type="primary" @click="emit('edit')">编辑</el-button>
      <el-button link type="primary" @click="emit('registrations')">名单</el-button>
      <el-button link type="warning" @click="emit('cancel')">取消</el-button>
      <el-tooltip content="活动尚未结束" :disabled="canFinish">
        <span>
          <el-button
            link
            type="primary"
            :disabled="!canFinish"
            data-test="finish-button"
            @click="emit('finish')"
          >
            结束
          </el-button>
        </span>
      </el-tooltip>
    </template>

    <template v-else>
      <el-button link type="primary" @click="emit('view')">查看</el-button>
      <el-button v-if="canManage" link type="primary" @click="emit('registrations')">
        名单
      </el-button>
    </template>

    <el-button v-if="canTransfer" link type="warning" @click="emit('transfer')">
      转移组织者
    </el-button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import dayjs from 'dayjs'
import type { EventSummary } from '@/types'

const props = defineProps<{
  event: EventSummary
  canManage: boolean
  canTransfer: boolean
}>()

const emit = defineEmits<{
  view: []
  edit: []
  publish: []
  remove: []
  registrations: []
  cancel: []
  finish: []
  transfer: []
}>()

/** 结束按钮仅在 `now >= end_at` 时可用（决策 D6）。 */
const canFinish = computed(() => {
  const end = dayjs(props.event.end_at)
  return end.isValid() && !dayjs().isBefore(end)
})
</script>

<style scoped>
.event-status-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
}
</style>
