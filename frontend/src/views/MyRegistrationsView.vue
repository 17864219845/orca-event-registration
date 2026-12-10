<template>
  <div class="my-registrations">
    <PageHeader title="我的报名" description="查看本人报名记录，取消未开始的报名" />

    <el-card shadow="never">
      <div class="filter-bar">
        <el-select
          v-model="filters.status"
          placeholder="报名状态"
          clearable
          class="filter-bar__select"
          @change="onSearch"
        >
          <el-option
            v-for="item in REGISTRATION_STATUS_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-select
          v-model="filters.event_status"
          placeholder="活动状态"
          clearable
          class="filter-bar__select"
          @change="onSearch"
        >
          <el-option
            v-for="item in EVENT_STATUS_FILTER_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-button @click="onReset">重置</el-button>
      </div>

      <ForbiddenState v-if="forbidden" />
      <ErrorState v-else-if="error" :error="error" @retry="reload" />
      <LoadingState v-else-if="loading && !registrations" />
      <EmptyState
        v-else-if="registrations && registrations.length === 0"
        description="还没有报名任何活动"
        action-text="去逛活动"
        @action="goEvents"
      />
      <template v-else>
        <el-table
          v-loading="loading"
          :data="registrations ?? []"
          row-key="id"
          stripe
          data-test="my-registrations-table"
          @sort-change="onSortChange"
        >
          <el-table-column label="活动" min-width="220">
            <template #default="{ row }">
              <el-button link type="primary" class="my-registrations__title" @click="goDetail(row)">
                {{ row.event.title }}
              </el-button>
              <div class="my-registrations__meta">
                {{ formatDateTime(row.event.start_at) }} ~ {{ formatDateTime(row.event.end_at) }}
              </div>
            </template>
          </el-table-column>
          <el-table-column label="活动状态" width="140">
            <template #default="{ row }">
              <StatusTag kind="event" :status="row.event.status" />
              <div
                v-if="row.event.status === 'cancelled' && row.event.cancel_reason"
                class="my-registrations__reason"
              >
                原因：{{ row.event.cancel_reason }}
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="registered_at" label="报名时间" width="160" sortable="custom">
            <template #default="{ row }">{{ formatDateTime(row.registered_at) }}</template>
          </el-table-column>
          <el-table-column label="报名状态" width="100">
            <template #default="{ row }">
              <StatusTag kind="registration" :status="row.status" />
            </template>
          </el-table-column>
          <el-table-column label="签到时间" width="160">
            <template #default="{ row }">
              {{ formatDateTime(row.checked_in_at) }}
              <div v-if="row.checked_in_by" class="my-registrations__meta">
                {{ row.checked_in_by.display_name }}
              </div>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button
                v-if="canCancel(row)"
                link
                type="danger"
                data-test="cancel-registration"
                @click="onCancel(row)"
              >
                取消报名
              </el-button>
              <span v-else class="my-registrations__meta">—</span>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState
              description="还没有报名任何活动"
              action-text="去逛活动"
              @action="goEvents"
            />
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
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import StatusTag from '@/components/StatusTag.vue'
import { toApiError } from '@/api/client'
import { cancelRegistration } from '@/api/registrations'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePagination } from '@/composables/usePagination'
import { resolveErrorMessage } from '@/constants/errors'
import {
  EVENT_STATUS_OPTIONS,
  REGISTRATION_STATUS_OPTIONS,
} from '@/constants/enums'
import { useEventStore } from '@/stores/event'
import { useRegistrationStore } from '@/stores/registration'
import { formatDateTime, isFuture } from '@/utils/time'
import type {
  EventStatus,
  MyRegistration,
  RegistrationStatus,
  SortParam,
} from '@/types'

/** `draft` 活动不会出现在我的报名中（03 #27）。 */
const EVENT_STATUS_FILTER_OPTIONS = EVENT_STATUS_OPTIONS.filter(
  (item) => item.value !== 'draft',
)

const router = useRouter()
const registrationStore = useRegistrationStore()
const eventStore = useEventStore()

const filters = reactive<{
  status: RegistrationStatus | ''
  event_status: EventStatus | ''
}>({ status: '', event_status: '' })

const sort = ref<SortParam<'registered_at'>>('-registered_at')

const { page, pageSize, total, setPage, setPageSize, reset } = usePagination()

async function fetchMine(): Promise<MyRegistration[]> {
  const response = await registrationStore.fetchMyRegistrations({
    status: filters.status || undefined,
    event_status: filters.event_status || undefined,
    sort: sort.value,
    page: page.value,
    page_size: pageSize.value,
  })
  total.value = response.meta.total
  return response.data
}

const { data: registrations, loading, error, forbidden, reload } = useAsyncState(fetchMine)

function onSearch(): void {
  reset()
  void reload()
}

function onReset(): void {
  filters.status = ''
  filters.event_status = ''
  sort.value = '-registered_at'
  onSearch()
}

function onSortChange(payload: { prop: string; order: string | null }): void {
  if (payload.prop === 'registered_at' && payload.order) {
    sort.value = payload.order === 'ascending' ? 'registered_at' : '-registered_at'
  } else {
    sort.value = '-registered_at'
  }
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

function goEvents(): void {
  void router.push({ name: 'event-list' })
}

function goDetail(row: MyRegistration): void {
  void router.push({ name: 'event-detail', params: { id: row.event.id } })
}

/** 仅本人 `registered`、活动 `published` 且尚未开始时展示取消入口。 */
function canCancel(row: MyRegistration): boolean {
  return (
    row.status === 'registered' &&
    row.event.status === 'published' &&
    isFuture(row.event.start_at)
  )
}

async function onCancel(row: MyRegistration): Promise<void> {
  if (!canCancel(row)) return
  try {
    await ElMessageBox.confirm(
      `确定取消「${row.event.title}」的报名吗？`,
      '取消报名',
      {
        type: 'warning',
        confirmButtonText: '取消报名',
        cancelButtonText: '返回',
      },
    )
  } catch {
    return
  }

  try {
    await cancelRegistration(row.id)
    ElMessage.success('已取消报名')
    eventStore.invalidateDetail(row.event.id)
    await reload()
  } catch (caught) {
    ElMessage.error(resolveErrorMessage(toApiError(caught)))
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
  width: 160px;
}

.my-registrations__title {
  padding: 0;
  height: auto;
  font-weight: 600;
  white-space: normal;
  text-align: left;
}

.my-registrations__meta {
  color: #909399;
  font-size: 12px;
  line-height: 1.6;
}

.my-registrations__reason {
  margin-top: 4px;
  color: #f56c6c;
  font-size: 12px;
  word-break: break-word;
}

@media (max-width: 767px) {
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-bar__select {
    width: 100%;
  }
}
</style>
