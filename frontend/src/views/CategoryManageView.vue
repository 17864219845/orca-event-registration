<template>
  <div class="category-manage">
    <PageHeader title="分类管理" description="维护活动分类、排序与启停状态">
      <template #actions>
        <el-button v-if="can('category.manage')" type="primary" @click="openCreate">
          新建分类
        </el-button>
      </template>
    </PageHeader>

    <el-card shadow="never">
      <div class="filter-bar">
        <el-input
          v-model="filters.q"
          placeholder="分类名称"
          clearable
          class="filter-bar__search"
          @keyup.enter="onSearch"
        />
        <el-button type="primary" @click="onSearch">查询</el-button>
        <el-button @click="onReset">重置</el-button>
      </div>

      <ForbiddenState v-if="forbidden" />
      <ErrorState v-else-if="error" :error="error" @retry="reload" />
      <LoadingState v-else-if="loading && !categories" />
      <template v-else>
        <el-table
          v-loading="loading"
          :data="categories ?? []"
          row-key="id"
          stripe
          @sort-change="onSortChange"
        >
          <el-table-column prop="name" label="名称" min-width="140" sortable="custom" />
          <el-table-column label="说明" min-width="200">
            <template #default="{ row }">{{ row.description || '—' }}</template>
          </el-table-column>
          <el-table-column prop="sort_order" label="排序值" width="110" sortable="custom" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-switch
                v-model="row.is_active"
                :loading="toggleLoadingId === row.id"
                :disabled="!can('category.manage')"
                @change="onToggleActive(row, $event)"
              />
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" min-width="160" sortable="custom">
            <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column v-if="can('category.manage')" label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" @click="onDelete(row)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState description="暂无分类" action-text="新建分类" @action="openCreate" />
          </template>
        </el-table>
      </template>
    </el-card>

    <el-drawer
      v-model="drawerVisible"
      :title="isEdit ? '编辑分类' : '新建分类'"
      size="min(420px, 92vw)"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="88px" @submit.prevent>
        <el-form-item label="名称" prop="name" :error="nameError">
          <el-input v-model="form.name" maxlength="50" @input="nameError = ''" />
        </el-form-item>
        <el-form-item label="说明" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="排序值" prop="sort_order">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
          <div class="form-tip">数值越小越靠前</div>
        </el-form-item>
        <el-form-item label="启用" prop="is_active">
          <el-switch v-model="form.is_active" />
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
  type FormRules,
} from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { toApiError } from '@/api/client'
import { createCategory, listCategories, removeCategory, updateCategory } from '@/api/categories'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePermission } from '@/composables/usePermission'
import { resolveErrorMessage } from '@/constants/errors'
import { useCategoryStore } from '@/stores/category'
import { formatDateTime } from '@/utils/time'
import type { Category, CategorySortField, SortParam } from '@/types'

const { can } = usePermission()
const categoryStore = useCategoryStore()

const filters = reactive({ q: '' })
const sort = ref<SortParam<CategorySortField>>('sort_order')
const toggleLoadingId = ref<string | null>(null)

async function fetchCategories(): Promise<Category[]> {
  const response = await listCategories({
    include_inactive: true,
    q: filters.q.trim() || undefined,
    page_size: 200,
    sort: sort.value,
  })
  return response.data
}

const { data: categories, loading, error, forbidden, reload } = useAsyncState(fetchCategories)

function onSearch(): void {
  void reload()
}

function onReset(): void {
  filters.q = ''
  sort.value = 'sort_order'
  void reload()
}

function onSortChange(payload: { prop: string; order: string | null }): void {
  if (!payload.prop || !payload.order) {
    sort.value = 'sort_order'
  } else {
    const field = payload.prop as CategorySortField
    sort.value = (payload.order === 'descending' ? `-${field}` : field) as SortParam<CategorySortField>
  }
  void reload()
}

async function onToggleActive(row: Category, value: string | number | boolean): Promise<void> {
  const next = Boolean(value)
  toggleLoadingId.value = row.id
  try {
    await updateCategory(row.id, { is_active: next })
    categoryStore.invalidate()
    ElMessage.success(next ? '分类已启用' : '分类已停用')
    await reload()
  } catch (caught) {
    row.is_active = !next
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  } finally {
    toggleLoadingId.value = null
  }
}

/* ---------- 表单抽屉 ---------- */

interface CategoryForm {
  name: string
  description: string
  sort_order: number
  is_active: boolean
}

const drawerVisible = ref(false)
const submitting = ref(false)
const editingId = ref<string | null>(null)
const formError = ref('')
const nameError = ref('')
const formRef = ref<FormInstance>()

const form = reactive<CategoryForm>({
  name: '',
  description: '',
  sort_order: 0,
  is_active: true,
})

const isEdit = computed(() => editingId.value !== null)

const rules = computed<FormRules>(() => ({
  name: [
    { required: true, message: '请输入分类名称', trigger: 'blur' },
    { max: 50, message: '分类名称最多 50 个字符', trigger: 'blur' },
  ],
  description: [{ max: 200, message: '说明最多 200 个字符', trigger: 'blur' }],
  sort_order: [
    { type: 'number', min: 0, message: '排序值不能小于 0', trigger: 'change' },
  ],
}))

function resetForm(): void {
  editingId.value = null
  form.name = ''
  form.description = ''
  form.sort_order = 0
  form.is_active = true
  formError.value = ''
  nameError.value = ''
  formRef.value?.clearValidate()
}

function openCreate(): void {
  resetForm()
  drawerVisible.value = true
}

function openEdit(row: Category): void {
  resetForm()
  editingId.value = row.id
  form.name = row.name
  form.description = row.description ?? ''
  form.sort_order = row.sort_order
  form.is_active = row.is_active
  drawerVisible.value = true
}

async function submitForm(): Promise<void> {
  if (submitting.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  formError.value = ''
  nameError.value = ''
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      sort_order: form.sort_order,
      is_active: form.is_active,
    }
    if (isEdit.value && editingId.value) {
      await updateCategory(editingId.value, payload)
      ElMessage.success('分类已更新')
    } else {
      await createCategory(payload)
      ElMessage.success('分类已创建')
    }
    categoryStore.invalidate()
    drawerVisible.value = false
    await reload()
  } catch (caught) {
    const apiError = toApiError(caught)
    if (apiError.code === 'CATEGORY_NAME_TAKEN') {
      nameError.value = '分类名称已存在'
    }
    formError.value = resolveErrorMessage(apiError)
  } finally {
    submitting.value = false
  }
}

async function onDelete(row: Category): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除分类「${row.name}」吗？删除后不可恢复。`,
      '删除分类',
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
    await removeCategory(row.id)
    categoryStore.invalidate()
    ElMessage.success('分类已删除')
    await reload()
  } catch (caught) {
    const apiError = toApiError(caught)
    if (apiError.code === 'CATEGORY_IN_USE') {
      ElMessage.error('该分类下存在活动，无法删除')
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
}

@media (max-width: 767px) {
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-bar__search {
    width: 100%;
  }
}
</style>
