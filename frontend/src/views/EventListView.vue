<template>
  <div class="event-list">
    <PageHeader title="活动列表" description="浏览可见活动，按分类、状态与时间筛选">
      <template #actions>
        <el-button v-if="can('event.create')" type="primary" @click="goCreate">
          新建活动
        </el-button>
      </template>
    </PageHeader>

    <el-card shadow="never" class="event-list__filters">
      <div class="filter-bar">
        <el-input
          v-model="filters.q"
          placeholder="搜索活动标题"
          clearable
          class="filter-bar__search"
          @keyup.enter="onSearch"
        />
        <el-select
          v-model="filters.category_id"
          placeholder="分类"
          clearable
          class="filter-bar__select"
          @change="onSearch"
        >
          <el-option
            v-for="category in categories"
            :key="category.id"
            :label="category.name"
            :value="category.id"
          />
        </el-select>
        <el-select
          v-model="filters.status"
          placeholder="状态"
          clearable
          class="filter-bar__select"
          @change="onStatusChange"
        >
          <el-option
            v-for="item in EVENT_STATUS_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-date-picker
          v-model="dateRange"
          type="datetimerange"
          range-separator="至"
          start-placeholder="开始时间起"
          end-placeholder="开始时间止"
          class="filter-bar__range"
          @change="onDateRangeChange"
        />
        <el-button type="primary" @click="onSearch">查询</el-button>
        <el-button @click="onReset">重置</el-button>
      </div>

      <div class="quick-bar">
        <el-button-group>
          <el-button
            v-for="item in QUICK_FILTERS"
            :key="item.value"
            :type="quick === item.value ? 'primary' : 'default'"
            :data-test="`quick-${item.value}`"
            @click="applyQuick(item.value)"
          >
            {{ item.label }}
          </el-button>
        </el-button-group>
        <el-select v-model="sort" class="quick-bar__sort" @change="onSearch">
          <el-option
            v-for="item in SORT_OPTIONS"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </div>
    </el-card>

    <ForbiddenState v-if="forbidden" />
    <ErrorState v-else-if="error" :error="error" @retry="reload" />
    <LoadingState v-else-if="loading && !events" />
    <EmptyState
      v-else-if="events && events.length === 0"
      description="暂无活动，试试调整筛选"
      action-text="重置筛选"
      @action="onReset"
    />
    <template v-else>
      <div v-loading="loading" class="event-grid" data-test="event-grid">
        <EventCard
          v-for="event in events ?? []"
          :key="event.id"
          :event="event"
          :can-manage="can('event.manage')"
          @open="goDetail(event.id)"
          @manage="goManage"
        />
      </div>
      <PaginationBar
        :page="page"
        :page-size="pageSize"
        :total="total"
        @update:page="onPageChange"
        @update:page-size="onPageSizeChange"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import EmptyState from '@/components/EmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import EventCard from '@/components/EventCard.vue'
import ForbiddenState from '@/components/ForbiddenState.vue'
import LoadingState from '@/components/LoadingState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAsyncState } from '@/composables/useAsyncState'
import { usePagination } from '@/composables/usePagination'
import { usePermission } from '@/composables/usePermission'
import { EVENT_STATUS_OPTIONS } from '@/constants/enums'
import { useCategoryStore } from '@/stores/category'
import { useEventStore } from '@/stores/event'
import { toIsoWithOffset } from '@/utils/time'
import type {
  EventSortField,
  EventStatus,
  EventSummary,
  SortParam,
} from '@/types'

type QuickFilter = 'all' | 'upcoming' | 'finished'

const QUICK_FILTERS: Array<{ value: QuickFilter; label: string }> = [
  { value: 'all', label: '全部' },
  { value: 'upcoming', label: '即将开始' },
  { value: 'finished', label: '已结束' },
]

const SORT_OPTIONS: Array<{ value: SortParam<EventSortField>; label: string }> = [
  { value: 'start_at', label: '开始时间（升序）' },
  { value: '-start_at', label: '开始时间（降序）' },
  { value: 'created_at', label: '创建时间（升序）' },
  { value: '-created_at', label: '创建时间（降序）' },
  { value: 'title', label: '标题' },
]

const router = useRouter()
const eventStore = useEventStore()
const categoryStore = useCategoryStore()
const { can } = usePermission()

const filters = reactive<{
  q: string
  category_id: string
  status: EventStatus | ''
  start_from: string
  start_to: string
}>({
  q: '',
  category_id: '',
  status: '',
  start_from: '',
  start_to: '',
})

const quick = ref<QuickFilter>('all')
const sort = ref<SortParam<EventSortField>>('start_at')
const dateRange = ref<Date[] | null>(null)

const { page, pageSize, total, setPage, setPageSize, reset } = usePagination()

const categories = computed(() => categoryStore.items)

async function fetchEvents(): Promise<EventSummary[]> {
  const response = await eventStore.fetchList({
    q: filters.q.trim() || undefined,
    category_id: filters.category_id || undefined,
    status: filters.status || undefined,
    start_from: filters.start_from || undefined,
    start_to: filters.start_to || undefined,
    sort: sort.value,
    page: page.value,
    page_size: pageSize.value,
  })
  total.value = response.meta.total
  return response.data
}

const { data: events, loading, error, forbidden, reload } = useAsyncState(fetchEvents, {
  onSuccess: () => {
    // 分类下拉与列表并行加载，失败不阻塞列表浏览。
    if (categories.value.length === 0) {
      void categoryStore.ensureLoaded().catch(() => undefined)
    }
  },
})

function onSearch(): void {
  reset()
  void reload()
}

function onStatusChange(): void {
  quick.value = 'all'
  onSearch()
}

function onDateRangeChange(): void {
  if (dateRange.value && dateRange.value.length === 2) {
    filters.start_from = toIsoWithOffset(dateRange.value[0])
    filters.start_to = toIsoWithOffset(dateRange.value[1])
  } else {
    filters.start_from = ''
    filters.start_to = ''
  }
  quick.value = 'all'
  onSearch()
}

function applyQuick(value: QuickFilter): void {
  quick.value = value
  dateRange.value = null
  filters.start_from = ''
  filters.start_to = ''
  if (value === 'upcoming') {
    filters.status = 'published'
    filters.start_from = toIsoWithOffset(new Date())
  } else if (value === 'finished') {
    filters.status = 'finished'
  } else {
    filters.status = ''
  }
  onSearch()
}

function onReset(): void {
  filters.q = ''
  filters.category_id = ''
  filters.status = ''
  filters.start_from = ''
  filters.start_to = ''
  dateRange.value = null
  quick.value = 'all'
  sort.value = 'start_at'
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

function goDetail(id: string): void {
  void router.push({ name: 'event-detail', params: { id } })
}

function goManage(): void {
  void router.push({ name: 'event-manage' })
}

function goCreate(): void {
  void router.push({ name: 'event-create' })
}
</script>

<style scoped>
.event-list__filters {
  margin-bottom: 16px;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}

.filter-bar__search {
  width: 200px;
}

.filter-bar__select {
  width: 140px;
}

.filter-bar__range {
  width: 340px;
}

.quick-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
}

.quick-bar__sort {
  width: 180px;
}

.event-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
  min-height: 120px;
}

@media (max-width: 767px) {
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-bar__search,
  .filter-bar__select,
  .filter-bar__range {
    width: 100%;
  }

  .quick-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .quick-bar__sort {
    width: 100%;
  }

  .event-grid {
    grid-template-columns: 1fr;
  }
}
</style>
