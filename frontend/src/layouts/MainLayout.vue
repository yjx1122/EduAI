<template>
  <div class="shell">
    <aside class="sidebar" :class="{ collapsed }">
      <div class="brand" @click="router.push(auth.homePath())">
        <div class="logo">E</div>
        <span v-if="!collapsed" class="brand-text">EduAI</span>
      </div>
      <nav class="menu">
        <template v-for="group in menus" :key="group.title">
          <p v-if="!collapsed && group.title" class="menu-group">{{ group.title }}</p>
          <router-link
            v-for="item in group.items"
            :key="item.path"
            :to="item.path"
            class="menu-item"
            :class="{ active: isActive(item.path) }"
          >
            <el-icon><component :is="iconMap[item.icon]" /></el-icon>
            <span v-if="!collapsed">{{ item.label }}</span>
          </router-link>
        </template>
      </nav>
    </aside>

    <div class="main">
      <header class="topbar">
        <el-button text circle @click="collapsed = !collapsed">
          <el-icon><component :is="collapsed ? PanelLeftOpen : PanelLeftClose" /></el-icon>
        </el-button>
        <el-breadcrumb separator="/">
          <el-breadcrumb-item>{{ roleLabel }}</el-breadcrumb-item>
          <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
        </el-breadcrumb>
        <div class="spacer" />
        <el-dropdown trigger="click" @command="onCommand">
          <div class="user-chip">
            <el-avatar :size="30" :src="auth.user?.avatar || undefined">{{ auth.displayName.slice(0, 1) }}</el-avatar>
            <div class="user-meta">
              <strong>{{ auth.displayName }}</strong>
              <span>{{ roleLabel }}</span>
            </div>
            <el-icon><ArrowDown /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">
                <el-icon><LogOut /></el-icon>退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </header>

      <main class="content">
        <router-view v-slot="{ Component }">
          <transition name="ea-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowDown,
  BookOpen,
  Brain,
  ChartColumn,
  ChartLine,
  ClipboardList,
  GraduationCap,
  House,
  LibraryBig,
  ListChecks,
  LogOut,
  MonitorCog,
  NotebookPen,
  PanelLeftClose,
  PanelLeftOpen,
  Settings2,
  Tags,
  UserRoundCog,
  UsersRound,
} from 'lucide-vue-next'

import { useAuthStore } from '@/stores/auth'

interface MenuItem {
  label: string
  path: string
  icon: string
}
interface MenuGroup {
  title: string
  items: MenuItem[]
}

const iconMap: Record<string, unknown> = {
  home: House,
  library: LibraryBig,
  sparkles: Brain,
  chart: ChartLine,
  plan: ListChecks,
  assignment: ClipboardList,
  grade: GraduationCap,
  course: BookOpen,
  students: UsersRound,
  users: UserRoundCog,
  categories: Tags,
  system: MonitorCog,
  settings: Settings2,
  analytics: ChartColumn,
  edit: NotebookPen,
}

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const collapsed = ref(false)

const menus = computed<MenuGroup[]>(() => {
  if (auth.isTeacher) {
    return [
      {
        title: '教学',
        items: [
          { label: '教师工作台', path: '/teacher/dashboard', icon: 'home' },
          { label: '课程管理', path: '/teacher/courses', icon: 'course' },
          { label: '作业管理', path: '/teacher/assignments', icon: 'assignment' },
          { label: '成绩管理', path: '/teacher/grades', icon: 'grade' },
          { label: '课程中心', path: '/courses', icon: 'library' },
        ],
      },
    ]
  }
  if (auth.isAdmin) {
    return [
      {
        title: '平台管理',
        items: [
          { label: '管理工作台', path: '/admin/dashboard', icon: 'home' },
          { label: '用户管理', path: '/admin/users', icon: 'users' },
          { label: '课程管理', path: '/admin/courses', icon: 'course' },
          { label: '分类管理', path: '/admin/categories', icon: 'categories' },
          { label: '系统状态', path: '/admin/system', icon: 'system' },
          { label: '课程中心', path: '/courses', icon: 'library' },
        ],
      },
    ]
  }
  return [
    {
      title: '学习',
      items: [
        { label: '学习首页', path: '/student/home', icon: 'home' },
        { label: '课程中心', path: '/courses', icon: 'library' },
        { label: '我的课程', path: '/student/courses', icon: 'course' },
      ],
    },
    {
      title: '智能助手',
      items: [
        { label: '智能推荐', path: '/student/recommendations', icon: 'sparkles' },
        { label: '成绩预测', path: '/student/prediction', icon: 'chart' },
        { label: '学习分析', path: '/student/analytics', icon: 'analytics' },
        { label: '学习计划', path: '/student/plan', icon: 'plan' },
      ],
    },
    {
      title: '任务与成绩',
      items: [
        { label: '我的作业', path: '/student/assignments', icon: 'assignment' },
        { label: '我的成绩', path: '/student/grades', icon: 'grade' },
      ],
    },
  ]
})

const roleLabel = computed(() => (auth.isTeacher ? '教师' : auth.isAdmin ? '管理员' : '学生'))

const currentTitle = computed(() => {
  const match = [...menus.value.flatMap((g) => g.items)].find((item) => route.path.startsWith(item.path))
  return match?.label ?? (route.name === 'course-detail' ? '课程详情' : String(route.name ?? ''))
})

function isActive(path: string): boolean {
  if (path === '/courses') return route.path === '/courses' || route.path.startsWith('/courses/')
  return route.path === path || route.path.startsWith(path + '/')
}

function onCommand(command: string) {
  if (command === 'logout') {
    auth.logout()
    router.replace({ name: 'login' })
  }
}
</script>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
}
.sidebar {
  width: 220px;
  background: var(--eduai-sidebar);
  color: #cbd5e1;
  padding: 18px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: width 0.15s ease;
  flex-shrink: 0;
}
.sidebar.collapsed {
  width: 72px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 8px 16px;
  cursor: pointer;
}
.logo {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--eduai-primary);
  color: #fff;
  display: grid;
  place-items: center;
  font-weight: 800;
  font-size: 18px;
}
.brand-text {
  font-size: 18px;
  font-weight: 700;
  color: #fff;
  letter-spacing: 0.5px;
}
.menu {
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow-y: auto;
}
.menu-group {
  margin: 14px 10px 6px;
  font-size: 11px;
  letter-spacing: 1px;
  color: #64748b;
}
.menu-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  color: #cbd5e1;
  font-size: 14px;
  transition: background 0.15s;
  white-space: nowrap;
}
.menu-item:hover {
  background: #1f2937;
  color: #fff;
}
.menu-item.active {
  background: var(--eduai-primary);
  color: #fff;
}
.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.topbar {
  height: 60px;
  background: var(--eduai-card);
  border-bottom: 1px solid var(--eduai-border);
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 20px;
  position: sticky;
  top: 0;
  z-index: 10;
}
.spacer {
  flex: 1;
}
.user-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 8px;
}
.user-chip:hover {
  background: #f1f5f9;
}
.user-meta {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}
.user-meta strong {
  font-size: 13px;
}
.user-meta span {
  font-size: 11px;
  color: var(--eduai-muted);
}
.content {
  flex: 1;
  min-width: 0;
}
</style>
