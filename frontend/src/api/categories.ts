import { http } from './client'
import type {
  ApiEnvelope,
  Category,
  CategoryListQuery,
  CreateCategoryRequest,
  Paginated,
  UpdateCategoryRequest,
} from '@/types'

/** #9 分类列表；下拉场景使用 `page_size=200` 一次取全。 */
export function listCategories(params?: CategoryListQuery): Promise<Paginated<Category>> {
  return http.get<Paginated<Category>>('/categories', { params })
}

/** #10 创建分类（admin）。 */
export async function createCategory(payload: CreateCategoryRequest): Promise<Category> {
  const response = await http.post<ApiEnvelope<Category>>('/categories', payload)
  return response.data
}

/** #11 编辑分类（admin）。 */
export async function updateCategory(
  id: string,
  payload: UpdateCategoryRequest,
): Promise<Category> {
  const response = await http.patch<ApiEnvelope<Category>>(`/categories/${id}`, payload)
  return response.data
}

/** #12 软删除分类（admin）；204 无返回体。 */
export function removeCategory(id: string): Promise<void> {
  return http.delete<void>(`/categories/${id}`)
}
