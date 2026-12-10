<template>
  <el-tooltip :content="tooltip" placement="top">
    <span class="export-button">
      <el-button
        type="primary"
        :loading="loading"
        :disabled="disabled"
        data-test="export-button"
        @click="emit('export')"
      >
        导出 CSV
      </el-button>
    </span>
  </el-tooltip>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{ total?: number; loading?: boolean; disabled?: boolean }>(),
  {
    total: 0,
    loading: false,
    disabled: false,
  },
)

const emit = defineEmits<{ export: [] }>()

const tooltip = computed(() => `导出当前筛选下的 ${props.total} 条记录`)
</script>

<style scoped>
.export-button {
  display: inline-flex;
}
</style>
