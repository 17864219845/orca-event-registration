<template>
  <div class="forbidden-state" data-test="forbidden-state">
    <el-result icon="warning" title="403" :sub-title="description">
      <template #extra>
        <slot>
          <el-button type="primary" @click="goHome">返回活动列表</el-button>
        </slot>
      </template>
    </el-result>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

withDefaults(defineProps<{ description?: string }>(), {
  description: '你没有权限访问该页面或执行该操作',
})

const router = useRouter()

function goHome(): void {
  void router.push({ name: 'event-list' })
}
</script>
