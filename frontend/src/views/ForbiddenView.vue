<template>
  <div class="page-state">
    <ForbiddenState />
  </div>
</template>

<script setup lang="ts">
import ForbiddenState from '@/components/ForbiddenState.vue'
</script>

<style scoped>
.page-state {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
