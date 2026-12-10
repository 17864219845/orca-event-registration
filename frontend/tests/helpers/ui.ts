import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import ElementPlus from 'element-plus'
import { defineComponent, nextTick, type Component } from 'vue'
import { useAuthStore } from '@/stores/auth'
import type { AuthUser, UserRole } from '@/types'

/** jsdom 缺少的浏览器 API，Element Plus 渲染时可能用到。 */
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}

if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
}

if (typeof window !== 'undefined' && !window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
}

const BlankView = defineComponent({ name: 'BlankView', template: '<div />' })

/** 视图会按名称跳转，测试路由只需覆盖用到的 name。 */
export const testRoutes = [
  { path: '/', redirect: { name: 'event-list' } },
  { path: '/events', name: 'event-list', component: BlankView },
  { path: '/events/:id', name: 'event-detail', component: BlankView },
  { path: '/my/registrations', name: 'my-registrations', component: BlankView },
  { path: '/manage/events', name: 'event-manage', component: BlankView },
  { path: '/manage/events/new', name: 'event-create', component: BlankView },
  { path: '/manage/events/:id/edit', name: 'event-edit', component: BlankView },
  {
    path: '/manage/events/:id/registrations',
    name: 'event-registrations',
    component: BlankView,
  },
]

export function makeUser(role: UserRole, overrides: Partial<AuthUser> = {}): AuthUser {
  if (role === 'organizer') {
    return {
      id: 'o1',
      username: 'organizer01',
      display_name: '张组织',
      role,
      status: 'active',
      ...overrides,
    }
  }
  if (role === 'admin') {
    return {
      id: 'a1',
      username: 'admin01',
      display_name: '管理员',
      role,
      status: 'active',
      ...overrides,
    }
  }
  return {
    id: 'u1',
    username: 'li01',
    display_name: '李参与',
    role,
    status: 'active',
    ...overrides,
  }
}

export interface MountViewOptions {
  path?: string
  user?: AuthUser | null
}

export interface MountedView {
  wrapper: ReturnType<typeof mount>
  pinia: Pinia
  router: Router
}

/**
 * 以真实 Pinia/Router/Element Plus 挂载视图；MSW 负责拦截请求。
 * 挂载前写入 auth 用户，保证首次渲染即按角色计算按钮权限。
 */
export async function mountView(
  component: Component,
  options: MountViewOptions = {},
): Promise<MountedView> {
  const pinia = createPinia()
  setActivePinia(pinia)

  if (options.user) {
    const auth = useAuthStore(pinia)
    auth.accessToken = 'test-token'
    auth.user = options.user
    auth.status = 'authenticated'
  }

  const router = createRouter({ history: createMemoryHistory(), routes: testRoutes })
  await router.push(options.path ?? '/')
  await router.isReady()

  const wrapper = mount(component, {
    global: { plugins: [pinia, router, ElementPlus] },
  })
  await flushAll()
  return { wrapper, pinia, router }
}

/** 等待 MSW 响应与 Vue 渲染链完成。 */
export async function flushAll(times = 4): Promise<void> {
  for (let index = 0; index < times; index += 1) {
    await flushPromises()
    await nextTick()
  }
}
