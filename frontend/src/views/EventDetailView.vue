<template>
  <div class="event-detail" data-test="event-detail">
    <ForbiddenState v-if="forbidden" description="你没有权限查看该活动" />

    <el-result
      v-else-if="notFound"
      icon="warning"
      title="活动不存在或已删除"
      sub-title="该活动可能已被删除，或链接已失效。"
    >
      <template #extra>
        <el-button type="primary" @click="goList">返回活动列表</el-button>
      </template>
    </el-result>

    <ErrorState v-else-if="error" :error="error" @retry="reload" />
    <LoadingState v-else-if="loading && !event" :rows="6" />

    <template v-else-if="event">
      <PageHeader :title="event.title" :description="event.category.name">
        <template #breadcrumb>
          <el-button link type="primary" class="event-detail__back" @click="goList">
            返回活动列表
          </el-button>
        </template>
        <template #actions>
          <StatusTag kind="event" :status="event.status" />
          <el-button v-if="canManageEvent" @click="goEdit">编辑活动</el-button>
          <el-button v-if="canManageEvent" @click="goRegistrations">名单与签到</el-button>
        </template>
      </PageHeader>

      <EventOverdueNotice :status="event.status" :end-at="event.end_at" />

      <el-alert
        v-if="event.status === 'cancelled'"
        class="event-detail__cancelled"
        type="error"
        :closable="false"
        show-icon
        title="活动已取消"
        :description="event.cancel_reason || '组织者已取消该活动。'"
      />

      <el-card shadow="never" class="event-detail__card">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="活动时间">
            {{ formatDateTime(event.start_at) }} ~ {{ formatDateTime(event.end_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="活动地点">{{ event.location }}</el-descriptions-item>
          <el-descriptions-item label="组织者">
            {{ event.organizer.display_name }}
          </el-descriptions-item>
          <el-descriptions-item label="报名截止">
            {{ formatDateTime(event.registration_deadline) }}
          </el-descriptions-item>
          <el-descriptions-item label="名额" :span="2">
            <CapacityBar :active-count="event.active_count" :capacity="event.capacity" />
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <el-card shadow="never" class="event-detail__card">
        <template #header>活动介绍</template>
        <p v-if="event.description" class="event-detail__description">
          {{ event.description }}
        </p>
        <p v-else class="event-detail__empty-text">—</p>
      </el-card>

      <el-card shadow="never" class="event-detail__card">
        <template #header>我的报名</template>
        <el-descriptions v-if="event.my_registration" :column="2" border>
          <el-descriptions-item label="报名状态">
            <StatusTag kind="registration" :status="event.my_registration.status" />
          </el-descriptions-item>
          <el-descriptions-item label="报名时间">
            {{ formatDateTime(event.my_registration.registered_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="签到时间">
            {{ formatDateTime(event.my_registration.checked_in_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="签到人">
            {{ event.my_registration.checked_in_by?.display_name || '—' }}
          </el-descriptions-item>
          <el-descriptions-item v-if="event.my_registration.cancelled_at" label="取消时间" :span="2">
            {{ formatDateTime(event.my_registration.cancelled_at) }}
          </el-descriptions-item>
        </el-descriptions>
        <p v-else class="event-detail__empty-text">你还没有报名该活动</p>

        <div class="event-detail__actions">
          <RegistrationActions
            :event="event"
            :busy="submitting"
            @register="onRegister"
            @cancel="onCancel"
          />
        </div>
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import CapacityBar from '@/components/CapacityBar.vue'
import ErrorState from '@/components/ErrorState.vue'
import EventOverdueNotice from '@/components/EventOverdueNotice.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import RegistrationActions from '@/components/RegistrationActions.vue'
import StatusTag from '@/components/StatusTag.vue'
import { toApiError } from '@/api/client'
import { cancelRegistration, registerForEvent } from '@/api/registrations'
import { useAsyncState } from '@/composables/useAsyncState'
import { resolveErrorMessage } from '@/constants/errors'
import { useAuthStore } from '@/stores/auth'
import { useEventStore } from '@/stores/event'
import { formatDateTime } from '@/utils/time'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const eventStore = useEventStore()

const eventId = computed(() => String(route.params.id ?? ''))
const submitting = ref(false)

const { data: event, loading, error, forbidden, reload } = useAsyncState(
  () => eventStore.fetchDetail(eventId.value, true),
)

const notFound = computed(() => error.value?.status === 404)

const canManageEvent = computed(() => {
  const detail = event.value
  if (!detail) return false
  if (auth.hasRole('admin')) return true
  return auth.hasRole('organizer') && auth.user?.id === detail.organizer.id
})

function goList(): void {
  void router.push({ name: 'event-list' })
}

function goEdit(): void {
  if (!event.value) return
  void router.push({ name: 'event-edit', params: { id: event.value.id } })
}

function goRegistrations(): void {
  if (!event.value) return
  void router.push({ name: 'event-registrations', params: { id: event.value.id } })
}

async function confirmAction(message: string, title: string, confirmText: string): Promise<boolean> {
  try {
    await ElMessageBox.confirm(message, title, {
      type: 'warning',
      confirmButtonText: confirmText,
      cancelButtonText: '取消',
    })
    return true
  } catch {
    return false
  }
}

async function afterMutation(id: string): Promise<void> {
  eventStore.invalidateDetail(id)
  await reload()
}

async function onRegister(): Promise<void> {
  const detail = event.value
  if (!detail || submitting.value) return
  const confirmed = await confirmAction(
    `确认报名「${detail.title}」吗？`,
    '报名确认',
    '确认报名',
  )
  if (!confirmed) return

  submitting.value = true
  try {
    await registerForEvent(detail.id)
    ElMessage.success('报名成功')
    await afterMutation(detail.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  } finally {
    submitting.value = false
  }
}

async function onCancel(): Promise<void> {
  const detail = event.value
  const registration = detail?.my_registration
  if (!detail || !registration || submitting.value) return
  const confirmed = await confirmAction('确定取消报名吗？取消后可在报名开放时重新报名。', '取消报名', '取消报名')
  if (!confirmed) return

  submitting.value = true
  try {
    await cancelRegistration(registration.id)
    ElMessage.success('已取消报名')
    await afterMutation(detail.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.event-detail__back {
  margin-bottom: 8px;
  padding: 0;
}

.event-detail__card {
  margin-bottom: 16px;
}

.event-detail__cancelled {
  margin-bottom: 16px;
}

.event-detail__description {
  margin: 0;
  white-space: pre-wrap;
  color: #303133;
  line-height: 1.7;
}

.event-detail__empty-text {
  margin: 0;
  color: #909399;
}

.event-detail__actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

@media (max-width: 767px) {
  .event-detail__actions {
    justify-content: stretch;
  }

  .event-detail__actions :deep(.registration-actions) {
    width: 100%;
  }
}
</style>
