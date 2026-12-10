<template>
  <div class="capacity-bar" :class="{ 'is-full': full }" data-test="capacity-bar">
    <div class="capacity-bar__text">
      <span>{{ activeCount }} / {{ capacity }}</span>
      <span v-if="full" class="capacity-bar__full">已满</span>
    </div>
    <el-progress
      :percentage="percentage"
      :status="full ? 'exception' : undefined"
      :show-text="false"
      :stroke-width="6"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  activeCount: number
  capacity: number
}>()

const percentage = computed(() => {
  if (props.capacity <= 0) return 0
  return Math.min(100, Math.round((props.activeCount / props.capacity) * 100))
})

const full = computed(() => props.capacity > 0 && props.activeCount >= props.capacity)
</script>

<style scoped>
.capacity-bar__text {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  font-size: 13px;
  color: #606266;
}

.capacity-bar__full {
  color: #f56c6c;
  font-weight: 600;
}
</style>
