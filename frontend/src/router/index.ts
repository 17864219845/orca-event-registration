import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import AdminLayout from '@/layouts/AdminLayout.vue'
import { setupGuards } from './guards'

/** 全部页面路由（05 §2.2）；页面组件懒加载。 */
export const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: AdminLayout,
    children: [
      {
        path: '',
        redirect: { name: 'event-list' },
      },
      {
        path: 'events',
        name: 'event-list',
        component: () => import('@/views/EventListView.vue'),
        meta: { title: '活动列表', roles: ['admin', 'organizer', 'participant'] },
      },
      {
        path: 'events/:id',
        name: 'event-detail',
        component: () => import('@/views/EventDetailView.vue'),
        meta: { title: '活动详情', roles: ['admin', 'organizer', 'participant'] },
      },
      {
        path: 'my/registrations',
        name: 'my-registrations',
        component: () => import('@/views/MyRegistrationsView.vue'),
        meta: { title: '我的报名', roles: ['admin', 'organizer', 'participant'] },
      },
      {
        path: 'manage/events',
        name: 'event-manage',
        component: () => import('@/views/EventManageView.vue'),
        meta: { title: '活动管理', roles: ['organizer', 'admin'] },
      },
      {
        path: 'manage/events/new',
        name: 'event-create',
        component: () => import('@/views/EventEditView.vue'),
        meta: { title: '新建活动', roles: ['organizer', 'admin'] },
      },
      {
        path: 'manage/events/:id/edit',
        name: 'event-edit',
        component: () => import('@/views/EventEditView.vue'),
        meta: { title: '编辑活动', roles: ['organizer', 'admin'] },
      },
      {
        path: 'manage/events/:id/registrations',
        name: 'event-registrations',
        component: () => import('@/views/RegistrationManageView.vue'),
        meta: { title: '名单与签到', roles: ['organizer', 'admin'] },
      },
      {
        path: 'manage/categories',
        name: 'category-manage',
        component: () => import('@/views/CategoryManageView.vue'),
        meta: { title: '分类管理', roles: ['admin'] },
      },
      {
        path: 'manage/users',
        name: 'user-manage',
        component: () => import('@/views/UserManageView.vue'),
        meta: { title: '用户管理', roles: ['admin'] },
      },
      {
        path: 'manage/audit-logs',
        name: 'audit-logs',
        component: () => import('@/views/AuditLogView.vue'),
        meta: { title: '操作日志', roles: ['admin'] },
      },
    ],
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/ForbiddenView.vue'),
    meta: { public: true, title: '无权限' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { public: true, title: '页面不存在' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

setupGuards(router)

export default router
