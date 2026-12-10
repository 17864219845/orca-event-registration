<template>
  <div class="event-manage">
    <PageHeader title="活动管理" description="按状态管理本人负责或全部活动">
      <template #actions>
        <el-button v-if="can('event.create')" type="primary" @click="goCreate">
          新建活动
        </el-button>
      </template>
    </PageHeader>

    <el-card shadow="never">
      <div class="toolbar">
        <el-radio-group v-model="activeStatus" @change="onFilterChange">
          <el-radio-button
            v-for="tab in STATUS_TABS"
            :key="tab.value"
            :value="tab.value"
            :data-test="`status-tab-${tab.value || 'all'}`"
          >
            {{ tab.label }}
          </el-radio-button>
        </el-radio-group>

        <div class="toolbar__right">
          <el-switch
            v-if="isAdmin"
            v-model="mineOnly"
            active-text="我负责的"
            class="toolbar__mine"
            @change="onFilterChange"
          />
          <el-input
            v-model="q"
            placeholder="搜索活动标题"
            clearable
            class="toolbar__search"
            @keyup.enter="onSearch"
          />
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </div>
      </div>

      <ForbiddenState v-if="forbidden" />
      <ErrorState v-else-if="error" :error="error" @retry="reload" />
      <LoadingState v-else-if="loading && !events" />
      <template v-else>
        <el-table
          v-loading="loading"
          :data="events ?? []"
          row-key="id"
          stripe
          data-test="event-manage-table"
        >
          <el-table-column label="活动" min-width="220">
            <template #default="{ row }">
              <div class="event-title">
                <span>{{ row.title }}</span>
                <el-tag v-if="isOverdue(row)" type="warning" size="small">
                  已过结束时间
                </el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="分类" width="110">
            <template #default="{ row }">{{ row.category.name }}</template>
          </el-table-column>
          <el-table-column label="开始时间" width="160">
            <template #default="{ row }">{{ formatDateTime(row.start_at) }}</template>
          </el-table-column>
          <el-table-column label="名额" width="110">
            <template #default="{ row }">
              {{ row.active_count }} / {{ row.capacity }}
            </template>
          </el-table-column>
          <el-table-column label="状态" width="96">
            <template #default="{ row }">
              <StatusTag kind="event" :status="row.status" />
            </template>
          </el-table-column>
          <el-table-column label="操作" min-width="280">
            <template #default="{ row }">
              <EventStatusActions
                :event="row"
                :can-manage="canManage"
                :can-transfer="canTransfer"
                @view="goDetail(row)"
                @edit="goEdit(row)"
                @publish="onPublish(row)"
                @remove="onDelete(row)"
                @registrations="goRegistrations(row)"
                @cancel="onCancel(row)"
                @finish="onFinish(row)"
                @transfer="openTransfer(row)"
              />
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState description="暂无活动" action-text="新建活动" @action="goCreate" />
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

    <el-dialog
      v-model="transferVisible"
      title="转移活动组织者"
      width="min(460px, 92vw)"
      destroy-on-close
    >
      <div v-loading="transferLoading" class="transfer-dialog">
        <p v-if="transferEvent" class="transfer-dialog__event">
          活动：{{ transferEvent.title }}
        </p>
        <p class="transfer-dialog__current">
          当前组织者：{{ transferCurrentOrganizerName || '—' }}
        </p>
        <el-select
          v-model="transferTargetId"
          placeholder="选择目标组织者"
          class="transfer-dialog__select"
          filterable
        >
          <el-option
            v-for="organizer in organizerOptions"
            :key="organizer.id"
            :label="`${organizer.display_name}（${organizer.username}）`"
            :value="organizer.id"
          />
        </el-select>
        <el-alert
          v-if="transferError"
          class="transfer-dialog__error"
          type="error"
          :closable="false"
          show-icon
          :title="transferError"
        />
      </div>
      <template #footer>
        <el-button @click="transferVisible = false">取消</el-button>
        <el-button
          type="primary"
          :disabled="!transferTargetId"
          :loading="transferSubmitting"
          @click="submitTransfer"
        >
          确认转移
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import EventStatusActions from '@/components/EventStatusActions.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import StatusTag from '@/components/StatusTag.vue'
import { toApiError } from '@/api/client'
import {
  cancelEvent,
  finishEvent,
  publishEvent,
  removeEvent,
  transferEventOrganizer,
} from '@/api/events'
import { listUsers } from '@/api/users'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePagination } from '@/composables/usePagination'
import { usePermission } from '@/composables/usePermission'
import { resolveErrorMessage } from '@/constants/errors'
import { EVENT_STATUS_LABELS } from '@/constants/enums'
import { useEventStore } from '@/stores/event'
import { formatDateTime } from '@/utils/time'
import dayjs from 'dayjs'
import type { EventStatus, EventSummary, UserDetail } from '@/types'

const STATUS_TABS: Array<{ value: EventStatus | ''; label: string }> = [
  { value: '', label: '全部' },
  ...(Object.keys(EVENT_STATUS_LABELS) as EventStatus[]).map((value) => ({
    value,
    label: EVENT_STATUS_LABELS[value],
  })),
]

const router = useRouter()
const eventStore = useEventStore()
const { can, hasRole } = usePermission()

const isAdmin = computed(() => hasRole('admin'))
const canManage = computed(() => can('event.manage'))
const canTransfer = computed(() => can('event.transfer'))

const activeStatus = ref<EventStatus | ''>('')
const q = ref('')
const mineOnly = ref(false)

const { page, pageSize, total, setPage, setPageSize, reset } = usePagination()

async function fetchEvents(): Promise<EventSummary[]> {
  const response = await eventStore.fetchList({
    status: activeStatus.value || undefined,
    q: q.value.trim() || undefined,
    // organizer 固定只看当前归属；admin 默认全部，勾选后 mine=true。
    mine: isAdmin.value ? mineOnly.value || undefined : true,
    sort: 'start_at',
    page: page.value,
    page_size: pageSize.value,
  })
  total.value = response.meta.total
  return response.data
}

const { data: events, loading, error, forbidden, reload } = useAsyncState(fetchEvents)

function isOverdue(event: EventSummary): boolean {
  if (event.status !== 'published') return false
  const end = dayjs(event.end_at)
  return end.isValid() && dayjs().isAfter(end)
}

function onFilterChange(): void {
  reset()
  void reload()
}

function onSearch(): void {
  reset()
  void reload()
}

function onReset(): void {
  activeStatus.value = ''
  q.value = ''
  mineOnly.value = false
  onSearch()
}

function onPageChange(value: number): void {
  setPage(value)
  void reload()
}

function onPageSizeChange(value: number): void {
  setPageSize(value)
  void reload()
}

function goCreate(): void {
  void router.push({ name: 'event-create' })
}

function goDetail(event: EventSummary): void {
  void router.push({ name: 'event-detail', params: { id: event.id } })
}

function goEdit(event: EventSummary): void {
  void router.push({ name: 'event-edit', params: { id: event.id } })
}

function goRegistrations(event: EventSummary): void {
  void router.push({ name: 'event-registrations', params: { id: event.id } })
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

async function refreshAfter(eventId: string): Promise<void> {
  eventStore.invalidateDetail(eventId)
  await reload()
}

async function onPublish(event: EventSummary): Promise<void> {
  const confirmed = await confirmAction(
    `确认发布「${event.title}」吗？发布后开始/结束时间、地点与报名截止将锁定。`,
    '发布活动',
    '确认发布',
  )
  if (!confirmed) return
  try {
    await publishEvent(event.id)
    ElMessage.success('活动已发布')
    await refreshAfter(event.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  }
}

async function onCancel(event: EventSummary): Promise<void> {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('请输入取消原因（1–500 字）', '取消活动', {
      confirmButtonText: '确认取消',
      cancelButtonText: '返回',
      inputType: 'textarea',
      inputPlaceholder: '例如：场地临时检修',
      inputValidator: (value: string) => {
        const text = (value ?? '').trim()
        if (!text) return '请输入取消原因'
        if (text.length > 500) return '取消原因最多 500 字'
        return true
      },
    })
    reason = (result.value ?? '').trim()
  } catch {
    return
  }

  try {
    await cancelEvent(event.id, { cancel_reason: reason })
    ElMessage.success('活动已取消')
    await refreshAfter(event.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  }
}

async function onFinish(event: EventSummary): Promise<void> {
  const confirmed = await confirmAction(
    `确认结束「${event.title}」吗？结束后不可再签到。`,
    '结束活动',
    '确认结束',
  )
  if (!confirmed) return
  try {
    await finishEvent(event.id)
    ElMessage.success('活动已结束')
    await refreshAfter(event.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  }
}

async function onDelete(event: EventSummary): Promise<void> {
  const confirmed = await confirmAction(
    `确定删除草稿活动「${event.title}」吗？删除后不可恢复。`,
    '删除活动',
    '删除',
  )
  if (!confirmed) return
  try {
    await removeEvent(event.id)
    ElMessage.success('活动已删除')
    await refreshAfter(event.id)
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  }
}

/* ---------- 转移组织者（admin） ---------- */

const transferVisible = ref(false)
const transferEvent = ref<EventSummary | null>(null)
const transferCurrentOrganizerName = ref('')
const transferTargetId = ref('')
const organizerOptions = ref<UserDetail[]>([])
const transferLoading = ref(false)
const transferSubmitting = ref(false)
const transferError = ref('')

async function openTransfer(event: EventSummary): Promise<void> {
  transferEvent.value = event
  transferTargetId.value = ''
  transferCurrentOrganizerName.value = ''
  organizerOptions.value = []
  transferError.value = ''
  transferVisible.value = true
  transferLoading.value = true
  try {
    const [detail, users] = await Promise.all([
      eventStore.fetchDetail(event.id, true),
      listUsers({ role: 'organizer', status: 'active', page_size: 200, sort: 'username' }),
    ])
    if (transferEvent.value?.id !== event.id) return
    transferCurrentOrganizerName.value = detail.organizer.display_name
    organizerOptions.value = users.data.filter((user) => user.id !== detail.organizer.id)
  } catch (caught) {
    transferError.value = resolveErrorMessage(toApiError(caught))
  } finally {
    transferLoading.value = false
  }
}

async function submitTransfer(): Promise<void> {
  const event = transferEvent.value
  if (!event || !transferTargetId.value || transferSubmitting.value) return
  transferSubmitting.value = true
  transferError.value = ''
  try {
    await transferEventOrganizer(event.id, { organizer_id: transferTargetId.value })
    ElMessage.success('组织者已转移')
    transferVisible.value = false
    eventStore.invalidateDetail(event.id)
    await reload()
  } catch (caught) {
    transferError.value = resolveErrorMessage(toApiError(caught))
  } finally {
    transferSubmitting.value = false
  }
}
</script>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.toolbar__right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.toolbar__search {
  width: 200px;
}

.event-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.transfer-dialog__event {
  margin: 0 0 8px;
  font-weight: 600;
  color: #303133;
}

.transfer-dialog__current {
  margin: 0 0 12px;
  color: #606266;
}

.transfer-dialog__select {
  width: 100%;
}

.transfer-dialog__error {
  margin-top: 12px;
}

@media (max-width: 767px) {
  .toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .toolbar__right {
    flex-direction: column;
    align-items: stretch;
  }

  .toolbar__search {
    width: 100%;
  }
}
</style>
