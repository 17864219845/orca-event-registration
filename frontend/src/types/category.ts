import type { CategorySortField, SortParam } from './enums'
import type { PageQuery } from './common'

/** 分类（03 §6.12 Category）。 */
export interface Category {
  id: string
  name: string
  description: string | null
  sort_order: number
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface CategoryListQuery extends PageQuery {
  include_inactive?: boolean
  q?: string
  sort?: SortParam<CategorySortField>
}

export interface CreateCategoryRequest {
  name: string
  description?: string | null
  sort_order?: number
  is_active?: boolean
}

export type UpdateCategoryRequest = Partial<CreateCategoryRequest>
