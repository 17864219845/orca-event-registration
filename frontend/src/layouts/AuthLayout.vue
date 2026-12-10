<template>
  <div class="auth-layout">
    <main class="auth-layout__card">
      <header class="auth-layout__header">
        <h1 class="auth-layout__title">活动报名系统</h1>
        <p class="auth-layout__subtitle">登录后管理活动与报名</p>
      </header>
      <slot />
    </main>
    <footer class="auth-layout__footer">活动报名系统 · v{{ version }}</footer>
  </div>
</template>

<script setup lang="ts">
const version = import.meta.env.VITE_APP_VERSION || '0.1.0'
</script>

<style scoped>
.auth-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
  background: linear-gradient(160deg, #f5f7fa 0%, #e8eef7 100%);
}

.auth-layout__card {
  width: 100%;
  max-width: 400px;
  padding: 32px;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 12px 32px rgba(31, 45, 61, 0.12);
}

.auth-layout__header {
  margin-bottom: 24px;
  text-align: center;
}

.auth-layout__title {
  margin: 0;
  font-size: 24px;
  color: #303133;
}

.auth-layout__subtitle {
  margin: 8px 0 0;
  color: #909399;
  font-size: 13px;
}

.auth-layout__footer {
  margin-top: 24px;
  color: #a8abb2;
  font-size: 12px;
}

@media (max-width: 767px) {
  .auth-layout__card {
    padding: 24px 20px;
  }
}
</style>
