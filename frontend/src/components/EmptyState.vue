<template>
  <div class="empty-state" data-test="empty-state">
    <el-empty :description="description">
      <slot>
        <el-button v-if="actionText" type="primary" @click="emit('action')">
          {{ actionText }}
        </el-button>
      </slot>
    </el-empty>
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    description?: string
    actionText?: string
  }>(),
  { description: '暂无数据', actionText: '' },
)

const emit = defineEmits<{ action: [] }>()
</script>
