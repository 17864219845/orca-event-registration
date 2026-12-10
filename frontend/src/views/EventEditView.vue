<template>
  <div class="event-edit">
    <PageHeader
      :title="isEdit ? '编辑活动' : '新建活动'"
      :description="isEdit ? '已发布活动仅可修改标题、描述、分类与容量' : '创建后为草稿，发布前可修改全部字段'"
    />

    <ForbiddenState v-if="forbidden" />
    <ErrorState v-else-if="error" :error="error" @retry="reload" />
    <LoadingState v-else-if="loading" :rows="8" />

    <el-card v-else shadow="never">
      <el-alert
        v-if="isLocked"
        class="event-edit__notice"
        type="info"
        :closable="false"
        show-icon
        title="活动已发布"
        description="开始时间、结束时间、地点与报名截止时间已锁定；如需调整，请先取消活动后重新创建。"
      />
      <el-alert
        v-if="isTerminal"
        class="event-edit__notice"
        type="warning"
        :closable="false"
        show-icon
        title="当前活动状态不可编辑"
        description="已取消或已结束的活动为只读状态。"
      />

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="110px"
        :disabled="isTerminal"
        @submit.prevent
      >
        <el-row :gutter="16">
          <el-col :xs="24" :md="12">
            <el-form-item label="活动标题" prop="title" :error="fieldErrors.title">
              <el-input
                v-model="form.title"
                maxlength="200"
                show-word-limit
                placeholder="请输入活动标题"
                @input="clearFieldError('title')"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="分类" prop="category_id" :error="fieldErrors.category_id">
              <el-select
                v-model="form.category_id"
                placeholder="请选择分类"
                class="event-edit__full"
                @change="clearFieldError('category_id')"
              >
                <el-option
                  v-for="category in categories"
                  :key="category.id"
                  :value="category.id"
                  :label="categoryLabel(category)"
                  :disabled="!category.is_active"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="活动描述" prop="description" :error="fieldErrors.description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="4"
            maxlength="5000"
            show-word-limit
            placeholder="可选，最多 5000 字"
            @input="clearFieldError('description')"
          />
        </el-form-item>

        <el-row :gutter="16">
          <el-col :xs="24" :md="12">
            <el-form-item label="开始时间" prop="start_at" :error="fieldErrors.start_at">
              <el-date-picker
                v-model="form.start_at"
                type="datetime"
                format="YYYY-MM-DD HH:mm"
                value-format="YYYY-MM-DD HH:mm"
                placeholder="选择开始时间"
                class="event-edit__full"
                :disabled="isLocked"
                @change="clearFieldError('start_at')"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="结束时间" prop="end_at" :error="fieldErrors.end_at">
              <el-date-picker
                v-model="form.end_at"
                type="datetime"
                format="YYYY-MM-DD HH:mm"
                value-format="YYYY-MM-DD HH:mm"
                placeholder="选择结束时间"
                class="event-edit__full"
                :disabled="isLocked"
                @change="clearFieldError('end_at')"
              />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :xs="24" :md="12">
            <el-form-item label="活动地点" prop="location" :error="fieldErrors.location">
              <el-input
                v-model="form.location"
                maxlength="300"
                show-word-limit
                placeholder="请输入活动地点"
                :disabled="isLocked"
                @input="clearFieldError('location')"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-form-item label="报名截止" prop="registration_deadline" :error="fieldErrors.registration_deadline">
              <el-date-picker
                v-model="form.registration_deadline"
                type="datetime"
                format="YYYY-MM-DD HH:mm"
                value-format="YYYY-MM-DD HH:mm"
                placeholder="选择报名截止时间"
                class="event-edit__full"
                :disabled="isLocked"
                @change="clearFieldError('registration_deadline')"
              />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="名额" prop="capacity" :error="fieldErrors.capacity">
          <el-input-number
            v-model="form.capacity"
            :min="1"
            :max="100000"
            :disabled="isTerminal"
            @change="clearFieldError('capacity')"
          />
          <div v-if="isEdit" class="event-edit__hint">
            不得小于当前有效报名数（{{ activeCount }}）
          </div>
        </el-form-item>

        <el-alert
          v-if="formError"
          class="event-edit__notice"
          type="error"
          :closable="false"
          show-icon
          :title="formError"
        />

        <div class="event-edit__actions">
          <el-button @click="goBack">取消</el-button>
          <el-button
            type="primary"
            :loading="submitting"
            :disabled="isTerminal"
            data-test="save-event"
            @click="submit"
          >
            保存
          </el-button>
        </div>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'
import timezone from 'dayjs/plugin/timezone'
import {
  ElMessage,
  type FormInstance,
  type FormItemRule,
  type FormRules,
} from 'element-plus'
import ErrorState from '@/components/ErrorState.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { toApiError, type ApiError } from '@/api/client'
import { createEvent, updateEvent } from '@/api/events'
import { useAsyncState } from '@/composables/useAsyncState'
import { resolveErrorMessage } from '@/constants/errors'
import { useCategoryStore } from '@/stores/category'
import { useEventStore } from '@/stores/event'
import { APP_TIMEZONE } from '@/utils/time'
import type {
  Category,
  CreateEventRequest,
  EventDetail,
  EventStatus,
  UpdateEventRequest,
} from '@/types'

dayjs.extend(utc)
dayjs.extend(timezone)

const route = useRoute()
const router = useRouter()
const categoryStore = useCategoryStore()
const eventStore = useEventStore()

const isEdit = computed(() => route.name === 'event-edit')
const eventId = computed(() => String(route.params.id ?? ''))

interface EventFormState {
  title: string
  description: string
  category_id: string
  start_at: string
  end_at: string
  location: string
  capacity: number
  registration_deadline: string
}

const form = reactive<EventFormState>({
  title: '',
  description: '',
  category_id: '',
  start_at: '',
  end_at: '',
  location: '',
  capacity: 1,
  registration_deadline: '',
})

const formRef = ref<FormInstance>()
const submitting = ref(false)
const formError = ref('')
const fieldErrors = reactive<Record<string, string>>({})
const originalStatus = ref<EventStatus>('draft')
const originalCategoryId = ref('')
const activeCount = ref(0)

const isLocked = computed(
  () => isEdit.value && originalStatus.value === 'published',
)
const isTerminal = computed(
  () =>
    isEdit.value &&
    (originalStatus.value === 'cancelled' || originalStatus.value === 'finished'),
)

const { data, loading, error, forbidden, reload } = useAsyncState(
  async () => {
    const categories = await categoryStore.fetchAll(isEdit.value)
    if (!isEdit.value) return { categories, detail: null as EventDetail | null }
    if (!eventId.value) throw new Error('缺少活动 ID')
    const detail = await eventStore.fetchDetail(eventId.value, true)
    return { categories, detail }
  },
  {
    onSuccess: (result) => {
      if (result.detail) populate(result.detail)
    },
  },
)

const categories = computed<Category[]>(() => data.value?.categories ?? [])

function toInput(value: string | null | undefined): string {
  if (!value) return ''
  const parsed = dayjs(value).tz(APP_TIMEZONE)
  return parsed.isValid() ? parsed.format('YYYY-MM-DD HH:mm') : ''
}

function toApiTime(value: string): string {
  return dayjs.tz(value, APP_TIMEZONE).format('YYYY-MM-DDTHH:mm:ssZ')
}

function parseInput(value: string): dayjs.Dayjs | null {
  if (!value) return null
  const parsed = dayjs.tz(value, APP_TIMEZONE)
  return parsed.isValid() ? parsed : null
}

function populate(detail: EventDetail): void {
  originalStatus.value = detail.status
  originalCategoryId.value = detail.category.id
  activeCount.value = detail.active_count
  Object.assign(form, {
    title: detail.title,
    description: detail.description ?? '',
    category_id: detail.category.id,
    start_at: toInput(detail.start_at),
    end_at: toInput(detail.end_at),
    location: detail.location,
    capacity: detail.capacity,
    registration_deadline: toInput(detail.registration_deadline),
  })
}

function categoryLabel(category: Category): string {
  return category.is_active ? category.name : `${category.name}（已停用）`
}

const validateEndAt: FormItemRule = {
  validator: (_rule, value, callback) => {
    const start = parseInput(form.start_at)
    const end = parseInput(typeof value === 'string' ? value : '')
    if (!start || !end) {
      callback()
      return
    }
    if (!end.isAfter(start)) {
      callback(new Error('结束时间必须晚于开始时间'))
      return
    }
    callback()
  },
  trigger: 'change',
}

const validateDeadline: FormItemRule = {
  validator: (_rule, value, callback) => {
    const start = parseInput(form.start_at)
    const deadline = parseInput(typeof value === 'string' ? value : '')
    if (!start || !deadline) {
      callback()
      return
    }
    if (deadline.isAfter(start)) {
      callback(new Error('报名截止时间不能晚于开始时间'))
      return
    }
    callback()
  },
  trigger: 'change',
}

const validateCapacity: FormItemRule = {
  validator: (_rule, value, callback) => {
    const capacity = Number(value)
    if (!Number.isInteger(capacity) || capacity < 1) {
      callback(new Error('名额必须为不小于 1 的整数'))
      return
    }
    if (capacity < activeCount.value) {
      callback(new Error(`名额不能小于当前有效报名数（${activeCount.value}）`))
      return
    }
    callback()
  },
  trigger: 'change',
}

const rules = computed<FormRules>(() => ({
  title: [
    { required: true, message: '请输入活动标题', trigger: 'blur' },
    { max: 200, message: '活动标题最多 200 个字符', trigger: 'blur' },
  ],
  category_id: [{ required: true, message: '请选择分类', trigger: 'change' }],
  description: [{ max: 5000, message: '活动描述最多 5000 个字符', trigger: 'blur' }],
  start_at: [{ required: true, message: '请选择开始时间', trigger: 'change' }],
  end_at: [
    { required: true, message: '请选择结束时间', trigger: 'change' },
    validateEndAt,
  ],
  location: [
    { required: true, message: '请输入活动地点', trigger: 'blur' },
    { max: 300, message: '活动地点最多 300 个字符', trigger: 'blur' },
  ],
  capacity: [
    { required: true, message: '请输入名额', trigger: 'change' },
    validateCapacity,
  ],
  registration_deadline: [
    { required: true, message: '请选择报名截止时间', trigger: 'change' },
    validateDeadline,
  ],
}))

function clearFieldError(field: string): void {
  if (fieldErrors[field]) delete fieldErrors[field]
}

function clearFieldErrors(): void {
  for (const key of Object.keys(fieldErrors)) delete fieldErrors[key]
}

function applyFieldErrors(apiError: ApiError): void {
  const details = apiError.details as
    | { fields?: Array<{ field?: string; message?: string }> }
    | null
  const fields = details?.fields
  if (!Array.isArray(fields)) return
  for (const item of fields) {
    if (item?.field && item.message) fieldErrors[item.field] = item.message
  }
}

function buildCreatePayload(): CreateEventRequest {
  return {
    title: form.title.trim(),
    description: form.description.trim() || null,
    category_id: form.category_id,
    start_at: toApiTime(form.start_at),
    end_at: toApiTime(form.end_at),
    location: form.location.trim(),
    capacity: form.capacity,
    registration_deadline: toApiTime(form.registration_deadline),
  }
}

/**
 * `published` 仅提交可改字段；锁定字段提交原值也不会报错，但这里不发送，避免歧义。
 * 分类未变化时省略，避免停用分类阻塞其他字段更新。
 */
function buildUpdatePayload(): UpdateEventRequest | null {
  if (originalStatus.value === 'cancelled' || originalStatus.value === 'finished') {
    return null
  }
  const payload: UpdateEventRequest = {
    title: form.title.trim(),
    description: form.description.trim() || null,
    capacity: form.capacity,
  }
  if (form.category_id !== originalCategoryId.value) {
    payload.category_id = form.category_id
  }
  if (originalStatus.value === 'draft') {
    payload.start_at = toApiTime(form.start_at)
    payload.end_at = toApiTime(form.end_at)
    payload.location = form.location.trim()
    payload.registration_deadline = toApiTime(form.registration_deadline)
  }
  return payload
}

/**
 * 时间字段可能在表单控件外被程序化赋值，el-form 的 change 校验不一定会触发；
 * 提交前再做一次跨字段校验，保证非法时间不会提交到后端。
 */
function applyChronologyErrors(): boolean {
  let valid = true
  const start = parseInput(form.start_at)
  const end = parseInput(form.end_at)
  const deadline = parseInput(form.registration_deadline)
  if (start && end && !end.isAfter(start)) {
    fieldErrors.end_at = '结束时间必须晚于开始时间'
    valid = false
  }
  if (start && deadline && deadline.isAfter(start)) {
    fieldErrors.registration_deadline = '报名截止时间不能晚于开始时间'
    valid = false
  }
  return valid
}

async function submit(): Promise<void> {
  if (submitting.value || isTerminal.value) return
  clearFieldErrors()
  formError.value = ''
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid || !applyChronologyErrors()) return

  submitting.value = true
  try {
    if (isEdit.value) {
      const payload = buildUpdatePayload()
      if (!payload) return
      await updateEvent(eventId.value, payload)
      ElMessage.success('活动已更新')
    } else {
      await createEvent(buildCreatePayload())
      ElMessage.success('活动已创建')
    }
    eventStore.invalidateDetail(isEdit.value ? eventId.value : undefined)
    eventStore.invalidateList()
    await router.push({ name: 'event-manage' })
  } catch (caught) {
    const apiError = toApiError(caught)
    applyFieldErrors(apiError)
    formError.value = resolveErrorMessage(apiError)
  } finally {
    submitting.value = false
  }
}

function goBack(): void {
  void router.push({ name: 'event-manage' })
}
</script>

<style scoped>
.event-edit__notice {
  margin-bottom: 16px;
}

.event-edit__full {
  width: 100%;
}

.event-edit__hint {
  color: #909399;
  font-size: 12px;
  line-height: 1.6;
}

.event-edit__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 24px;
}

@media (max-width: 767px) {
  .event-edit__actions {
    flex-direction: column-reverse;
  }

  .event-edit__actions :deep(.el-button) {
    width: 100%;
    margin-left: 0;
  }
}
</style>
