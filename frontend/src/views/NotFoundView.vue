<template>
  <div class="page-state">
    <el-result icon="warning" title="404" sub-title="页面不存在或已被移除">
      <template #extra>
        <el-button type="primary" @click="goHome">返回活动列表</el-button>
      </template>
    </el-result>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()

function goHome(): void {
  void router.push({ name: 'event-list' })
}
</script>

<style scoped>
.page-state {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
