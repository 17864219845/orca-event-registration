<template>
  <div class="registration-manage">
    <PageHeader title="名单与签到" :description="headerDescription">
      <template #actions>
        <ExportButton
          :total="eventTotal"
          :loading="exporting"
          :disabled="!event"
          @export="onExport"
        />
      </template>
    </PageHeader>

    <ForbiddenState v-if="forbidden" />
    <ErrorState v-else-if="eventError" :error="eventError" @retry="reloadEvent" />
    <LoadingState v-else-if="eventLoading && !event" />
    <template v-else-if="event">
      <el-alert
        v-if="readOnly"
        :title="readOnlyTitle"
        type="warning"
        :closable="false"
        show-icon
        class="readonly-alert"
      />

      <div class="stats-section">
        <RegistrationStatsCards
          v-if="!statsError"
          :stats="stats"
          :loading="statsLoading"
          :event-cancelled="event.status === 'cancelled'"
        />
        <el-alert
          v-else
          :title="`统计加载失败：${resolveErrorMessage(statsError)}`"
          type="error"
          :closable="false"
          show-icon
        >
          <el-button link type="primary" @click="reloadStats">重试</el-button>
        </el-alert>
      </div>

      <el-card shadow="never">
        <div class="filter-bar">
          <el-select
            v-model="filters.status"
            placeholder="报名状态"
            class="filter-bar__select"
            data-test="registration-status-filter"
            @change="onStatusChange"
          >
            <el-option
              v-for="item in REGISTRATION_FILTER_OPTIONS"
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
            data-test="registration-keyword-filter"
            @keyup.enter="applyFilters"
          />
          <el-button type="primary" @click="applyFilters">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </div>

        <p class="export-scope">
          导出范围：{{ statusFilterLabel }}
          <template v-if="appliedKeyword"> · 关键词「{{ appliedKeyword }}」</template>
          · 共 {{ eventTotal }} 条
        </p>

        <ForbiddenState v-if="listForbidden" />
        <ErrorState v-else-if="listError" :error="listError" @retry="reloadList" />
        <LoadingState v-else-if="listLoading && rows === null" />
        <template v-else>
          <EmptyState
            v-if="!rows || rows.length === 0"
            :description="emptyDescription"
            data-test="registration-empty"
          />
          <template v-else>
            <div class="registration-table-wrap">
              <RegistrationTable
                :items="rows"
                :event-status="event.status"
                :start-at="event.start_at"
                :start-index="(eventPage - 1) * eventPageSize"
                :is-admin="isAdmin"
                :loading="listLoading"
                :checking-ids="checkingIds"
                :cancelling-ids="cancellingIds"
                @check-in="onCheckIn"
                @cancel="onCancelRegistration"
              />
            </div>
            <div class="registration-cards-wrap">
              <RegistrationCards
                :items="rows"
                :event-status="event.status"
                :start-at="event.start_at"
                :start-index="(eventPage - 1) * eventPageSize"
                :is-admin="isAdmin"
                :checking-ids="checkingIds"
                :cancelling-ids="cancellingIds"
                @check-in="onCheckIn"
                @cancel="onCancelRegistration"
              />
            </div>
          </template>

          <PaginationBar
            :page="eventPage"
            :page-size="eventPageSize"
            :total="eventTotal"
            @update:page="onPageChange"
            @update:page-size="onPageSizeChange"
          />
        </template>
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { storeToRefs } from 'pinia'
import { ElMessage, ElMessageBox } from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import ExportButton from '@/components/ExportButton.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import RegistrationCards from '@/components/RegistrationCards.vue'
import RegistrationStatsCards from '@/components/RegistrationStatsCards.vue'
import RegistrationTable from '@/components/RegistrationTable.vue'
import { toApiError } from '@/api/client'
import { getEvent } from '@/api/events'
import {
  cancelRegistration,
  checkInRegistration,
  exportEventRegistrations,
} from '@/api/registrations'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePermission } from '@/composables/usePermission'
import { resolveErrorMessage } from '@/constants/errors'
import { REGISTRATION_FILTER_OPTIONS } from '@/constants/enums'
import { useAuthStore } from '@/stores/auth'
import { useRegistrationStore } from '@/stores/registration'
import { buildRegistrationExportFilename, downloadCsvResponse } from '@/utils/csv'
import { canCancelRegistration } from '@/utils/registration'
import type { RegistrationStatusFilter, RegistrationSummary } from '@/types'

const route = useRoute()
const auth = useAuthStore()
const { hasRole } = usePermission()
const registrationStore = useRegistrationStore()

const eventId = computed(() => String(route.params.id ?? ''))
registrationStore.startEventSession(eventId.value)

const { eventPage, eventPageSize, eventTotal } = storeToRefs(registrationStore)

const filters = reactive<{ status: RegistrationStatusFilter; q: string }>({
  status: (registrationStore.eventQuery.status ?? 'active') as RegistrationStatusFilter,
  q: registrationStore.eventQuery.q ?? '',
})

const isAdmin = computed(() => hasRole('admin'))

const eventState = useAsyncState(() => getEvent(eventId.value))
const {
  data: event,
  loading: eventLoading,
  error: eventError,
  forbidden: eventForbidden,
  reload: reloadEvent,
} = eventState

const listState = useAsyncState(async () => {
  const response = await registrationStore.fetchEventRegistrations(eventId.value)
  return response.data
})
const {
  data: rows,
  loading: listLoading,
  error: listError,
  forbidden: listForbidden,
  reload: reloadList,
} = listState

const statsState = useAsyncState(() => registrationStore.fetchEventStats(eventId.value))
const {
  data: stats,
  loading: statsLoading,
  error: statsError,
  forbidden: statsForbidden,
  reload: reloadStats,
} = statsState

const forbidden = computed(
  () => eventForbidden.value || listForbidden.value || statsForbidden.value,
)

const readOnly = computed(
  () => event.value?.status === 'cancelled' || event.value?.status === 'finished',
)

const readOnlyTitle = computed(() => {
  if (event.value?.status === 'cancelled') return '活动已取消，数据仅供查看'
  if (event.value?.status === 'finished') return '活动已结束，数据仅供查看'
  return ''
})

const headerDescription = computed(() => {
  if (!event.value) return '查看报名名单、统计与签到，支持按当前筛选导出 CSV'
  return `${event.value.title} · 容量 ${event.value.capacity}`
})

const statusFilterLabel = computed(
  () =>
    REGISTRATION_FILTER_OPTIONS.find(
      (item) => item.value === (registrationStore.eventQuery.status ?? 'active'),
    )?.label ?? '有效报名',
)

const appliedKeyword = computed(() => registrationStore.eventQuery.q ?? '')

const emptyDescription = computed(() => {
  const current = stats.value
  if (current && current.active_count + current.cancelled_count > 0) {
    return '该筛选下暂无报名记录'
  }
  return '活动暂无报名记录，可分享活动邀请参与'
})

const checkingIds = ref<string[]>([])
const cancellingIds = ref<string[]>([])
const exporting = ref(false)

let debounceTimer: ReturnType<typeof setTimeout> | null = null

function clearDebounce(): void {
  if (debounceTimer) {
    clearTimeout(debounceTimer)
    debounceTimer = null
  }
}

async function applyFilters(): Promise<void> {
  clearDebounce()
  registrationStore.eventQuery = {
    status: filters.status,
    q: filters.q.trim() || undefined,
  }
  registrationStore.eventPage = 1
  await reloadList()
}

function resetFilters(): void {
  clearDebounce()
  filters.status = 'active'
  filters.q = ''
  registrationStore.eventQuery = { status: 'active' }
  registrationStore.eventPage = 1
  void reloadList()
}

function onStatusChange(): void {
  void applyFilters()
}

watch(
  () => filters.q,
  (value) => {
    clearDebounce()
    const next = value.trim()
    if (next === (registrationStore.eventQuery.q ?? '')) return
    debounceTimer = setTimeout(() => {
      void applyFilters()
    }, 300)
  },
)

function onPageChange(value: number): void {
  registrationStore.eventPage = value
  void reloadList()
}

function onPageSizeChange(value: number): void {
  registrationStore.eventPageSize = value
  registrationStore.eventPage = 1
  void reloadList()
}

function setRowLoading(target: Ref<string[]>, id: string, active: boolean): void {
  target.value = active ? [...target.value, id] : target.value.filter((item) => item !== id)
}

function setRowAt(index: number, row: RegistrationSummary): void {
  const next = [...(rows.value ?? [])]
  next[index] = row
  rows.value = next
}

function findRowIndex(id: string): number {
  return (rows.value ?? []).findIndex((item) => item.id === id)
}

async function onCheckIn(row: RegistrationSummary): Promise<void> {
  if (checkingIds.value.includes(row.id)) return
  if (event.value?.status !== 'published' || row.status !== 'registered') return

  const index = findRowIndex(row.id)
  if (index < 0) return
  const snapshot = rows.value?.[index]
  if (!snapshot) return

  setRowLoading(checkingIds, row.id, true)
  setRowAt(index, {
    ...snapshot,
    status: 'checked_in',
    checked_in_at: new Date().toISOString(),
    checked_in_by: auth.user
      ? {
          id: auth.user.id,
          username: auth.user.username,
          display_name: auth.user.display_name,
        }
      : snapshot.checked_in_by,
  })

  try {
    const updated = await checkInRegistration(row.id)
    const currentIndex = findRowIndex(row.id)
    if (currentIndex >= 0) setRowAt(currentIndex, updated)
    registrationStore.invalidateEventStats(eventId.value)
    void reloadStats()
    if (registrationStore.eventQuery.status === 'registered') void reloadList()
    ElMessage.success('签到成功')
  } catch (caught) {
    const currentIndex = findRowIndex(row.id)
    if (currentIndex >= 0) setRowAt(currentIndex, snapshot)
    const apiError = toApiError(caught)
    const conflict = [
      'REGISTRATION_STATUS_INVALID',
      'EVENT_NOT_PUBLISHED',
      'EVENT_STATUS_INVALID',
    ].includes(apiError.code)
    ElMessage.error(
      conflict ? `${resolveErrorMessage(apiError)}，已刷新名单` : resolveErrorMessage(apiError),
    )
    if (conflict) {
      registrationStore.invalidateEventStats(eventId.value)
      void reloadList()
      void reloadStats()
    }
  } finally {
    setRowLoading(checkingIds, row.id, false)
  }
}

function canAdminCancel(row: RegistrationSummary): boolean {
  return canCancelRegistration(
    event.value?.status,
    event.value?.start_at,
    row.status,
    isAdmin.value,
  )
}

async function onCancelRegistration(row: RegistrationSummary): Promise<void> {
  if (cancellingIds.value.includes(row.id) || !canAdminCancel(row)) return

  try {
    await ElMessageBox.confirm(
      `确定取消「${row.user.display_name || row.user.username}」的报名吗？此操作将记录审计日志。`,
      '取消报名',
      {
        type: 'warning',
        confirmButtonText: '取消报名',
        cancelButtonText: '返回',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  setRowLoading(cancellingIds, row.id, true)
  try {
    await cancelRegistration(row.id)
    ElMessage.success('已取消该报名')
    registrationStore.invalidateEventStats(eventId.value)
    await Promise.all([reloadList(), reloadStats()])
  } catch (caught) {
    const apiError = toApiError(caught)
    ElMessage.error(resolveErrorMessage(apiError))
    if (
      [
        'REGISTRATION_STATUS_INVALID',
        'REGISTRATION_CANCEL_CLOSED',
        'EVENT_NOT_PUBLISHED',
        'EVENT_STATUS_INVALID',
      ].includes(apiError.code)
    ) {
      registrationStore.invalidateEventStats(eventId.value)
      void reloadList()
      void reloadStats()
    }
  } finally {
    setRowLoading(cancellingIds, row.id, false)
  }
}

async function onExport(): Promise<void> {
  if (exporting.value || !event.value) return
  exporting.value = true
  try {
    const nextQ = filters.q.trim()
    const changed =
      filters.status !== (registrationStore.eventQuery.status ?? 'active') ||
      nextQ !== (registrationStore.eventQuery.q ?? '')
    if (changed) {
      registrationStore.eventQuery = {
        status: filters.status,
        q: nextQ || undefined,
      }
      registrationStore.eventPage = 1
      await reloadList()
    }
    const status = (registrationStore.eventQuery.status ??
      'active') as RegistrationStatusFilter
    const response = await exportEventRegistrations(eventId.value, {
      status,
      q: registrationStore.eventQuery.q || undefined,
    })
    downloadCsvResponse(
      response,
      buildRegistrationExportFilename({
        eventId: event.value.id,
        title: event.value.title,
        status,
        startAt: event.value.start_at,
      }),
    )
    ElMessage.success('导出已开始')
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
  } finally {
    exporting.value = false
  }
}

watch(eventId, (next, previous) => {
  if (!next || next === previous) return
  clearDebounce()
  registrationStore.startEventSession(next)
  filters.status = (registrationStore.eventQuery.status ?? 'active') as RegistrationStatusFilter
  filters.q = registrationStore.eventQuery.q ?? ''
  void Promise.all([reloadEvent(), reloadList(), reloadStats()])
})

onBeforeUnmount(clearDebounce)
</script>

<style scoped>
.readonly-alert {
  margin-bottom: 16px;
}

.stats-section {
  margin-bottom: 16px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 8px;
}

.filter-bar__select {
  width: 150px;
}

.filter-bar__search {
  width: 240px;
}

.export-scope {
  margin: 0 0 16px;
  color: #909399;
  font-size: 12px;
  line-height: 1.5;
}

.registration-cards-wrap {
  display: none;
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

  .registration-table-wrap {
    display: none;
  }

  .registration-cards-wrap {
    display: block;
  }
}
</style>
