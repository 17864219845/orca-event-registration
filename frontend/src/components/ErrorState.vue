<template>
  <div class="error-state" data-test="error-state">
    <el-result icon="error" title="加载失败" :sub-title="message">
      <template #extra>
        <div class="error-state__meta">
          <span class="error-state__label">请求 ID：</span>
          <CopyText v-if="error?.requestId" :text="error.requestId" />
          <span v-else>—</span>
        </div>
        <el-button type="primary" @click="emit('retry')">重试</el-button>
      </template>
    </el-result>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import CopyText from '@/components/CopyText.vue'
import { resolveErrorMessage } from '@/constants/errors'
import { isApiError, type ApiError } from '@/api/client'

const props = defineProps<{ error: ApiError | null }>()

const emit = defineEmits<{ retry: [] }>()

const message = computed(() => {
  const error = props.error
  if (!error) return '加载失败，请稍后重试'
  const text = resolveErrorMessage(error)
  if (!isApiError(error)) return text
  if (error.status === 0) return text
  return `${text}（HTTP ${error.status}）`
})
</script>

<style scoped>
.error-state__meta {
  margin-bottom: 12px;
  color: #606266;
  font-size: 13px;
}

.error-state__label {
  color: #909399;
}
</style>
