/** 通用响应与分页结构（03 §2.1、§6.12）。 */

export interface PageMeta {
  page: number
  page_size: number
  total: number
  total_pages: number
}

/** 列表响应：`{ data: T[], meta }`。 */
export interface Paginated<T> {
  data: T[]
  meta: PageMeta
}

/** 详情/动作响应：`{ data: T }`。 */
export interface ApiEnvelope<T> {
  data: T
}

export interface PageQuery {
  page?: number
  page_size?: number
  sort?: string
}

/** 外键在响应中的最小对象形式（03 §6.12）。 */
export interface UserSummary {
  id: string
  username: string
  display_name: string
}

export interface FieldError {
  field: string
  message: string
}

export interface ValidationDetails {
  fields?: FieldError[]
  [key: string]: unknown
}

/** 后端标准错误包（03 §2.2）。 */
export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details?: Record<string, unknown>
    request_id: string
  }
}

/** 前端归一后的错误形状（05 §5.2）。 */
export interface ApiErrorShape {
  status: number
  code: string
  message: string
  details: unknown
  requestId: string | null
  retryAfter?: number | null
}
