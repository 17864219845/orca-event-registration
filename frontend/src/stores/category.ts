import { defineStore } from 'pinia'
import {
  createCategory,
  listCategories,
  removeCategory,
  updateCategory,
} from '@/api/categories'
import { toApiError, type ApiError } from '@/api/client'
import type { Category, CreateCategoryRequest, UpdateCategoryRequest } from '@/types'

/** 分类列表缓存有效期（用于筛选/表单下拉复用）。 */
export const CATEGORY_CACHE_TTL = 5 * 60 * 1000

interface CategoryState {
  items: Category[]
  loading: boolean
  loadedAt: number | null
  error: ApiError | null
}

export const useCategoryStore = defineStore('category', {
  state: (): CategoryState => ({
    items: [],
    loading: false,
    loadedAt: null,
    error: null,
  }),

  getters: {
    activeItems(state): Category[] {
      return state.items.filter((item) => item.is_active)
    },
    isStale(state): boolean {
      return !state.loadedAt || Date.now() - state.loadedAt > CATEGORY_CACHE_TTL
    },
  },

  actions: {
    async fetchAll(includeInactive = false): Promise<Category[]> {
      this.loading = true
      this.error = null
      try {
        const response = await listCategories({
          include_inactive: includeInactive || undefined,
          page_size: 200,
          sort: 'sort_order',
        })
        this.items = response.data
        this.loadedAt = Date.now()
        return response.data
      } catch (error) {
        this.error = toApiError(error)
        throw this.error
      } finally {
        this.loading = false
      }
    },

    /** 下拉场景：有缓存且未过期时直接复用。 */
    async ensureLoaded(): Promise<Category[]> {
      if (this.items.length > 0 && !this.isStale) return this.items
      return this.fetchAll(false)
    },

    async create(payload: CreateCategoryRequest): Promise<Category> {
      const category = await createCategory(payload)
      this.invalidate()
      return category
    },

    async update(id: string, payload: UpdateCategoryRequest): Promise<Category> {
      const category = await updateCategory(id, payload)
      this.invalidate()
      return category
    },

    async remove(id: string): Promise<void> {
      await removeCategory(id)
      this.invalidate()
    },

    invalidate(): void {
      this.loadedAt = null
    },
  },
})
