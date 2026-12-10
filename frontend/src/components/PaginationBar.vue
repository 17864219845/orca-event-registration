<template>
  <div v-if="total > 0" class="pagination-bar">
    <el-pagination
      background
      layout="total, sizes, prev, pager, next"
      :total="total"
      :current-page="page"
      :page-size="pageSize"
      :page-sizes="pageSizeOptions"
      @current-change="onPageChange"
      @size-change="onSizeChange"
    />
  </div>
</template>

<script setup lang="ts">
import { PAGE_SIZES } from '@/composables/usePagination'

withDefaults(
  defineProps<{
    page: number
    pageSize: number
    total: number
    pageSizeOptions?: readonly number[]
  }>(),
  { pageSizeOptions: () => [...PAGE_SIZES] },
)

const emit = defineEmits<{
  'update:page': [value: number]
  'update:pageSize': [value: number]
}>()

function onPageChange(value: number): void {
  emit('update:page', value)
}

function onSizeChange(value: number): void {
  emit('update:pageSize', value)
}
</script>

<style scoped>
.pagination-bar {
  display: flex;
  justify-content: flex-end;
  padding: 16px 0 0;
  overflow-x: auto;
}
</style>
