<template>
  <AuthLayout>
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
      @submit.prevent="onSubmit"
    >
      <el-form-item label="用户名" prop="username">
        <el-input
          v-model="form.username"
          placeholder="请输入用户名"
          autocomplete="username"
          maxlength="50"
          :disabled="loading"
        />
      </el-form-item>

      <el-form-item label="密码" prop="password">
        <el-input
          ref="passwordInput"
          v-model="form.password"
          type="password"
          show-password
          placeholder="请输入密码"
          autocomplete="current-password"
          :disabled="loading"
          @keyup.enter="onSubmit"
        />
      </el-form-item>

      <el-alert
        v-if="errorMessage"
        class="login-error"
        :title="errorMessage"
        type="error"
        :closable="false"
        show-icon
      />

      <el-button
        class="login-submit"
        type="primary"
        native-type="submit"
        :loading="loading"
        :disabled="loading"
      >
        登录
      </el-button>
    </el-form>
  </AuthLayout>
</template>

<script setup lang="ts">
import { nextTick, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { FormInstance, FormRules, InputInstance } from 'element-plus'
import AuthLayout from '@/layouts/AuthLayout.vue'
import { toApiError } from '@/api/client'
import { resolveErrorMessage } from '@/constants/errors'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const formRef = ref<FormInstance>()
const passwordInput = ref<InputInstance>()
const loading = ref(false)
const errorMessage = ref('')

const form = reactive({
  username: '',
  password: '',
})

const rules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

/** 只接受站内绝对路径，避免开放重定向。 */
function safeRedirect(value: unknown): string {
  if (typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')) {
    return value
  }
  return '/events'
}

async function onSubmit(): Promise<void> {
  if (loading.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  errorMessage.value = ''
  try {
    await auth.login(form.username.trim(), form.password)
    await router.replace(safeRedirect(route.query.redirect))
  } catch (caught) {
    const error = toApiError(caught)
    errorMessage.value =
      error.code === 'RATE_LIMITED'
        ? `操作过于频繁，请 ${error.retryAfter ?? 60} 秒后重试`
        : resolveErrorMessage(error)
    form.password = ''
    await nextTick()
    passwordInput.value?.focus()
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-error {
  margin-bottom: 16px;
}

.login-submit {
  width: 100%;
}
</style>
