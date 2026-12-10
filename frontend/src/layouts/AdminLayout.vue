<template>
  <el-container class="admin-layout">
    <el-aside class="admin-layout__aside" width="208px">
      <div class="admin-layout__brand">活动报名系统</div>
      <el-menu :default-active="activeMenu" router class="admin-layout__menu">
        <el-menu-item v-for="item in visibleMenuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container class="admin-layout__body">
      <el-header class="admin-layout__header" height="56px">
        <el-button
          class="admin-layout__menu-button"
          text
          aria-label="打开菜单"
          @click="drawerOpen = true"
        >
          <el-icon><Menu /></el-icon>
        </el-button>
        <span class="admin-layout__page-title">{{ route.meta.title ?? '' }}</span>
        <div class="admin-layout__spacer" />
        <template v-if="auth.user">
          <span class="admin-layout__user">{{ auth.user.display_name || auth.user.username }}</span>
          <el-tag size="small" type="info">{{ ROLE_LABELS[auth.user.role] }}</el-tag>
        </template>
        <el-button text @click="onLogout">退出</el-button>
      </el-header>

      <el-main class="admin-layout__main">
        <router-view />
      </el-main>
    </el-container>

    <el-drawer v-model="drawerOpen" direction="ltr" size="232px" :with-header="false">
      <div class="admin-layout__brand">活动报名系统</div>
      <el-menu
        :default-active="activeMenu"
        router
        class="admin-layout__menu"
        @select="drawerOpen = false"
      >
        <el-menu-item v-for="item in visibleMenuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
    </el-drawer>
  </el-container>
</template>

<script setup lang="ts">
import { computed, ref, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Calendar,
  Document,
  FolderOpened,
  Management,
  Menu,
  Tickets,
  User,
} from '@element-plus/icons-vue'
import { ROLE_LABELS } from '@/constants/enums'
import { useAuthStore } from '@/stores/auth'
import { resetSession } from '@/stores/session'
import type { UserRole } from '@/types'

interface MenuEntry {
  path: string
  label: string
  icon: Component
  roles: readonly UserRole[]
}

const ALL_ROLES: readonly UserRole[] = ['admin', 'organizer', 'participant']

const menuEntries: MenuEntry[] = [
  { path: '/events', label: '活动列表', icon: Calendar, roles: ALL_ROLES },
  { path: '/my/registrations', label: '我的报名', icon: Tickets, roles: ALL_ROLES },
  { path: '/manage/events', label: '活动管理', icon: Management, roles: ['organizer', 'admin'] },
  { path: '/manage/categories', label: '分类管理', icon: FolderOpened, roles: ['admin'] },
  { path: '/manage/users', label: '用户管理', icon: User, roles: ['admin'] },
  { path: '/manage/audit-logs', label: '操作日志', icon: Document, roles: ['admin'] },
]

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const drawerOpen = ref(false)

const visibleMenuItems = computed(() =>
  menuEntries.filter((item) => auth.hasRole(item.roles)),
)

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/manage/events')) return '/manage/events'
  if (path.startsWith('/events')) return '/events'
  return path
})

function onLogout(): void {
  resetSession()
  void router.replace({ name: 'login' })
}
</script>

<style scoped>
.admin-layout {
  min-height: 100vh;
}

.admin-layout__aside {
  background: #fff;
  border-right: 1px solid #ebeef5;
}

.admin-layout__brand {
  height: 56px;
  display: flex;
  align-items: center;
  padding: 0 20px;
  font-weight: 600;
  color: #303133;
  border-bottom: 1px solid #ebeef5;
}

.admin-layout__menu {
  border-right: none;
}

.admin-layout__body {
  background: #f5f7fa;
}

.admin-layout__header {
  display: flex;
  align-items: center;
  gap: 12px;
  background: #fff;
  border-bottom: 1px solid #ebeef5;
}

.admin-layout__menu-button {
  display: none;
}

.admin-layout__page-title {
  font-weight: 600;
  color: #303133;
}

.admin-layout__spacer {
  flex: 1;
}

.admin-layout__user {
  color: #606266;
}

.admin-layout__main {
  padding: 20px;
}

@media (max-width: 767px) {
  .admin-layout__aside {
    display: none;
  }

  .admin-layout__menu-button {
    display: inline-flex;
  }

  .admin-layout__main {
    padding: 12px;
  }
}
</style>
