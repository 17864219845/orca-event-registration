<template>
  <el-button
    type="primary"
    size="small"
    :loading="loading"
    :disabled="disabled"
    data-test="check-in-button"
    @click="emit('click')"
  >
    {{ loading ? '签到中' : '签到' }}
  </el-button>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ loading?: boolean; disabled?: boolean }>(), {
  loading: false,
  disabled: false,
})

const emit = defineEmits<{ click: [] }>()
</script>
