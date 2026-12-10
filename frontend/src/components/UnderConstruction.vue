<template>
  <div>
    <PageHeader :title="title" :description="description" />
    <el-card shadow="never">
      <el-result icon="info" title="待实现" :sub-title="hint">
        <template #extra>
          <el-tag type="info">占位视图</el-tag>
        </template>
      </el-result>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import PageHeader from '@/components/PageHeader.vue'

withDefaults(
  defineProps<{
    title: string
    description?: string
    hint?: string
  }>(),
  {
    description: '',
    hint: '该页面由后续里程碑 worker 实现，当前仅保证路由与构建可用。',
  },
)
</script>
