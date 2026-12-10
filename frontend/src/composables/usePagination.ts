import { ref, type Ref } from 'vue'

export const DEFAULT_PAGE_SIZE = 20
export const PAGE_SIZES = [20, 50, 100] as const

export interface Pagination {
  page: Ref<number>
  pageSize: Ref<number>
  total: Ref<number>
  setPage: (value: number) => void
  setPageSize: (value: number) => void
  reset: () => void
}

/** 服务端分页状态；所有列表页禁止前端假分页（05 §1）。 */
export function usePagination(initialPageSize = DEFAULT_PAGE_SIZE): Pagination {
  const page = ref(1)
  const pageSize = ref(initialPageSize)
  const total = ref(0)

  function setPage(value: number): void {
    page.value = value
  }

  function setPageSize(value: number): void {
    pageSize.value = value
    page.value = 1
  }

  function reset(): void {
    page.value = 1
  }

  return { page, pageSize, total, setPage, setPageSize, reset }
}
