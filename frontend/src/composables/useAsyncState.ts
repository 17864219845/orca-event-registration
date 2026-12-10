import { onMounted, ref, shallowRef, type Ref, type ShallowRef } from 'vue'
import { ApiError, toApiError } from '@/api/client'

export interface AsyncStateOptions<T> {
  /** 默认 true：组件挂载后立即加载。 */
  immediate?: boolean
  onSuccess?: (data: T) => void
}

export interface AsyncState<T> {
  data: ShallowRef<T | null>
  loading: Ref<boolean>
  error: Ref<ApiError | null>
  forbidden: Ref<boolean>
  reload: () => Promise<T | null>
}

/**
 * 统一四态：加载 / 数据 / 错误（含 request_id） / 无权限（403）。
 * 所有列表页与详情页共用，避免各页自行拼装 try/catch/finally（05 §7）。
 */
export function useAsyncState<T>(
  fetcher: () => Promise<T>,
  options: AsyncStateOptions<T> = {},
): AsyncState<T> {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const error = ref<ApiError | null>(null)
  const forbidden = ref(false)

  // 防止快速切换筛选时旧请求覆盖新结果。
  let sequence = 0

  async function reload(): Promise<T | null> {
    const current = ++sequence
    loading.value = true
    error.value = null
    forbidden.value = false
    try {
      const result = await fetcher()
      if (current !== sequence) return data.value
      data.value = result
      options.onSuccess?.(result)
      return result
    } catch (caught) {
      if (current !== sequence) return data.value
      const apiError = caught instanceof ApiError ? caught : toApiError(caught)
      error.value = apiError
      forbidden.value = apiError.status === 403
      return null
    } finally {
      if (current === sequence) loading.value = false
    }
  }

  if (options.immediate !== false) {
    onMounted(() => {
      void reload()
    })
  }

  return { data, loading, error, forbidden, reload }
}
