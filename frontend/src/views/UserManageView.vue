<template>
  <div class="user-manage">
    <PageHeader title="用户管理" description="管理系统账号、角色与状态">
      <template #actions>
        <el-button v-if="can('user.manage')" type="primary" @click="openCreate">新建用户</el-button>
      </template>
    </PageHeader>

    <el-card shadow="never">
      <div class="filter-bar">
        <el-select
          v-model="filters.role"
          placeholder="角色"
          clearable
          class="filter-bar__select"
        >
          <el-option
            v-for="item in ROLE_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-select
          v-model="filters.status"
          placeholder="状态"
          clearable
          class="filter-bar__select"
        >
          <el-option
            v-for="item in USER_STATUS_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-input
          v-model="filters.q"
          placeholder="用户名或显示名"
          clearable
          class="filter-bar__search"
          @keyup.enter="onSearch"
        />
        <el-button type="primary" @click="onSearch">查询</el-button>
        <el-button @click="onReset">重置</el-button>
      </div>

      <ForbiddenState v-if="forbidden" />
      <ErrorState v-else-if="error" :error="error" @retry="reload" />
      <LoadingState v-else-if="loading && !users" />
      <template v-else>
        <el-table v-loading="loading" :data="users ?? []" row-key="id" stripe>
          <el-table-column prop="username" label="用户名" min-width="120" />
          <el-table-column prop="display_name" label="显示名" min-width="120" />
          <el-table-column label="邮箱" min-width="180">
            <template #default="{ row }">{{ row.email || '—' }}</template>
          </el-table-column>
          <el-table-column label="角色" width="100">
            <template #default="{ row }">{{ roleLabel(row) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <StatusTag kind="user" :status="row.status" />
            </template>
          </el-table-column>
          <el-table-column label="最后登录" min-width="150">
            <template #default="{ row }">{{ formatDateTime(row.last_login_at) }}</template>
          </el-table-column>
          <el-table-column v-if="can('user.manage')" label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
              <el-tooltip
                :content="deleteTooltip(row)"
                :disabled="!deleteTooltip(row)"
                placement="top"
              >
                <span>
                  <el-button
                    link
                    type="danger"
                    :disabled="isSelf(row) || inUseIds.has(row.id)"
                    @click="onDelete(row)"
                  >
                    删除
                  </el-button>
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState description="暂无用户" action-text="新建用户" @action="openCreate" />
          </template>
        </el-table>

        <PaginationBar
          :page="page"
          :page-size="pageSize"
          :total="total"
          @update:page="onPageChange"
          @update:page-size="onPageSizeChange"
        />
      </template>
    </el-card>

    <el-drawer
      v-model="drawerVisible"
      :title="isEdit ? '编辑用户' : '新建用户'"
      size="min(420px, 92vw)"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px" @submit.prevent>
        <el-form-item label="用户名" prop="username">
          <el-input v-model="form.username" :disabled="isEdit" maxlength="50" />
        </el-form-item>
        <el-form-item label="显示名" prop="display_name">
          <el-input v-model="form.display_name" maxlength="50" />
        </el-form-item>
        <el-form-item label="邮箱" prop="email">
          <el-input v-model="form.email" maxlength="254" placeholder="可选" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role">
            <el-option
              v-for="item in ROLE_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="isEdit" label="状态" prop="status">
          <el-select v-model="form.status" :disabled="isSelfEditing">
            <el-option
              v-for="item in USER_STATUS_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
          <div v-if="isSelfEditing" class="form-tip">不能停用自己的账号</div>
        </el-form-item>
        <el-form-item :label="isEdit ? '重置密码' : '初始密码'" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="isEdit ? '留空表示不修改' : '至少 8 位'"
          />
        </el-form-item>

        <el-alert
          v-if="formError"
          :title="formError"
          type="error"
          :closable="false"
          show-icon
        />

        <div class="drawer-actions">
          <el-button @click="drawerVisible = false">取消</el-button>
          <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
        </div>
      </el-form>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import {
  ElMessage,
  ElMessageBox,
  type FormInstance,
  type FormItemRule,
  type FormRules,
} from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import StatusTag from '@/components/StatusTag.vue'
import { toApiError } from '@/api/client'
import { createUser, getUser, listUsers, removeUser, updateUser } from '@/api/users'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePagination } from '@/composables/usePagination'
import { usePermission } from '@/composables/usePermission'
import { resolveErrorMessage } from '@/constants/errors'
import {
  ROLE_LABELS,
  ROLE_OPTIONS,
  USER_STATUS_OPTIONS,
} from '@/constants/enums'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/time'
import type {
  CreateUserRequest,
  UpdateUserRequest,
  UserDetail,
  UserRole,
  UserStatus,
} from '@/types'

const auth = useAuthStore()
const { can } = usePermission()

interface Filters {
  role: UserRole | ''
  status: UserStatus | ''
  q: string
}

const filters = reactive<Filters>({ role: '', status: '', q: '' })
const { page, pageSize, total, setPage, setPageSize, reset } = usePagination()

const inUseIds = reactive(new Set<string>())

async function fetchUsers(): Promise<UserDetail[]> {
  const response = await listUsers({
    role: filters.role || undefined,
    status: filters.status || undefined,
    q: filters.q.trim() || undefined,
    page: page.value,
    page_size: pageSize.value,
    sort: 'username',
  })
  total.value = response.meta.total
  return response.data
}

const { data: users, loading, error, forbidden, reload } = useAsyncState(fetchUsers)

function onSearch(): void {
  reset()
  void reload()
}

function onReset(): void {
  filters.role = ''
  filters.status = ''
  filters.q = ''
  reset()
  void reload()
}

function onPageChange(value: number): void {
  setPage(value)
  void reload()
}

function onPageSizeChange(value: number): void {
  setPageSize(value)
  void reload()
}

function roleLabel(row: UserDetail): string {
  return ROLE_LABELS[row.role]
}

function isSelf(row: UserDetail): boolean {
  return auth.user?.id === row.id
}

function deleteTooltip(row: UserDetail): string {
  if (isSelf(row)) return '不能删除自己'
  if (inUseIds.has(row.id)) return '该用户仍有未删除活动或有效报名，可改用停用'
  return ''
}

/* ---------- 表单抽屉 ---------- */

interface UserForm {
  username: string
  display_name: string
  email: string
  role: UserRole
  status: UserStatus
  password: string
}

const drawerVisible = ref(false)
const submitting = ref(false)
const editingId = ref<string | null>(null)
const formError = ref('')
const formRef = ref<FormInstance>()

const form = reactive<UserForm>({
  username: '',
  display_name: '',
  email: '',
  role: 'participant',
  status: 'active',
  password: '',
})

const isEdit = computed(() => editingId.value !== null)
const isSelfEditing = computed(() => editingId.value !== null && editingId.value === auth.user?.id)

const passwordRule: FormItemRule = {
  validator: (_rule, value, callback) => {
    const text = typeof value === 'string' ? value : ''
    if (!isEdit.value && text.length === 0) {
      callback(new Error('请输入初始密码'))
      return
    }
    if (text.length > 0 && text.length < 8) {
      callback(new Error('密码至少 8 位'))
      return
    }
    callback()
  },
  trigger: 'blur',
}

const rules = computed<FormRules>(() => ({
  username: isEdit.value
    ? []
    : [
        { required: true, message: '请输入用户名', trigger: 'blur' },
        {
          pattern: /^[a-zA-Z0-9._-]{3,50}$/,
          message: '3–50 位字母、数字、点、下划线或连字符',
          trigger: 'blur',
        },
      ],
  display_name: [
    { required: true, message: '请输入显示名', trigger: 'blur' },
    { max: 50, message: '显示名最多 50 个字符', trigger: 'blur' },
  ],
  email: [
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
    { max: 254, message: '邮箱最多 254 个字符', trigger: 'blur' },
  ],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
  password: [passwordRule],
}))

function resetForm(): void {
  editingId.value = null
  form.username = ''
  form.display_name = ''
  form.email = ''
  form.role = 'participant'
  form.status = 'active'
  form.password = ''
  formError.value = ''
  formRef.value?.clearValidate()
}

async function openCreate(): Promise<void> {
  resetForm()
  drawerVisible.value = true
}

async function openEdit(row: UserDetail): Promise<void> {
  resetForm()
  editingId.value = row.id
  Object.assign(form, {
    username: row.username,
    display_name: row.display_name,
    email: row.email ?? '',
    role: row.role,
    status: row.status,
    password: '',
  })
  drawerVisible.value = true

  try {
    const fresh = await getUser(row.id)
    if (editingId.value !== row.id) return
    Object.assign(form, {
      username: fresh.username,
      display_name: fresh.display_name,
      email: fresh.email ?? '',
      role: fresh.role,
      status: fresh.status,
    })
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  }
}

async function submitForm(): Promise<void> {
  if (submitting.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  formError.value = ''
  try {
    const email = form.email.trim() || null
    if (isEdit.value && editingId.value) {
      const payload: UpdateUserRequest = {
        display_name: form.display_name.trim(),
        email,
        role: form.role,
        status: form.status,
      }
      if (form.password) payload.password = form.password
      await updateUser(editingId.value, payload)
      ElMessage.success('用户已更新')
    } else {
      const payload: CreateUserRequest = {
        username: form.username.trim(),
        display_name: form.display_name.trim(),
        email,
        role: form.role,
        password: form.password,
      }
      await createUser(payload)
      ElMessage.success('用户已创建')
    }
    drawerVisible.value = false
    await reload()
  } catch (caught) {
    formError.value = resolveErrorMessage(toApiError(caught))
  } finally {
    submitting.value = false
  }
}

async function onDelete(row: UserDetail): Promise<void> {
  if (isSelf(row) || inUseIds.has(row.id)) return
  try {
    await ElMessageBox.confirm(
      `确定删除用户「${row.display_name || row.username}」吗？删除后不可恢复。`,
      '删除用户',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  try {
    await removeUser(row.id)
    ElMessage.success('用户已删除')
    await reload()
  } catch (caught) {
    const apiError = toApiError(caught)
    if (apiError.code === 'USER_IN_USE') {
      inUseIds.add(row.id)
      ElMessage.error('该用户仍有未删除活动或有效报名；本期不提供删除路径，可改用停用')
      return
    }
    ElMessage.error(resolveErrorMessage(apiError))
  }
}
</script>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}

.filter-bar__select {
  width: 140px;
}

.filter-bar__search {
  width: 220px;
}

.drawer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 24px;
}

.form-tip {
  color: #909399;
  font-size: 12px;
  line-height: 1.6;
}

@media (max-width: 767px) {
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-bar__select,
  .filter-bar__search {
    width: 100%;
  }
}
</style>
