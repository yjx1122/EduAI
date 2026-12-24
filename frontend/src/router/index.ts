import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import type { Role } from '@/types'

const MainLayout = () => import('@/layouts/MainLayout.vue')
const LearningLayout = () => import('@/layouts/LearningLayout.vue')

function roleGuard(roles: Role[]): Record<string, unknown> {
  return { requiresAuth: true, roles }
}

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/login' },
  { path: '/login', name: 'login', component: () => import('@/views/auth/LoginView.vue'), meta: { guestOnly: true } },

  // ---------------- 学生 ----------------
  {
    path: '/student',
    component: MainLayout,
    meta: roleGuard(['student']),
    children: [
      { path: '', redirect: '/student/home' },
      { path: 'home', name: 'student-home', component: () => import('@/views/student/StudentHomeView.vue') },
      { path: 'courses', name: 'student-courses', component: () => import('@/views/student/MyCoursesView.vue') },
      { path: 'recommendations', name: 'student-recommendations', component: () => import('@/views/student/RecommendationView.vue') },
      { path: 'prediction', name: 'student-prediction', component: () => import('@/views/student/ScorePredictionView.vue') },
      { path: 'analytics', name: 'student-analytics', component: () => import('@/views/student/AnalyticsView.vue') },
      { path: 'plan', name: 'student-plan', component: () => import('@/views/student/StudyPlanView.vue') },
      { path: 'assignments', name: 'student-assignments', component: () => import('@/views/student/AssignmentsView.vue') },
      { path: 'grades', name: 'student-grades', component: () => import('@/views/student/GradesView.vue') },
    ],
  },
  {
    path: '/student/learn/:courseId/:chapterId?',
    component: LearningLayout,
    meta: roleGuard(['student']),
    children: [{ path: '', name: 'student-learn', component: () => import('@/views/student/LearningView.vue') }],
  },
  {
    path: '/courses',
    component: MainLayout,
    meta: { requiresAuth: true, roles: ['student', 'teacher', 'admin'] },
    children: [
      { path: '', name: 'course-center', component: () => import('@/views/courses/CourseCenterView.vue') },
      { path: ':id', name: 'course-detail', component: () => import('@/views/courses/CourseDetailView.vue') },
    ],
  },

  // ---------------- 教师 ----------------
  {
    path: '/teacher',
    component: MainLayout,
    meta: roleGuard(['teacher']),
    children: [
      { path: '', redirect: '/teacher/dashboard' },
      { path: 'dashboard', name: 'teacher-dashboard', component: () => import('@/views/teacher/TeacherDashboardView.vue') },
      { path: 'courses', name: 'teacher-courses', component: () => import('@/views/teacher/TeacherCoursesView.vue') },
      { path: 'courses/:id/chapters', name: 'teacher-chapters', component: () => import('@/views/teacher/ChapterEditorView.vue') },
      { path: 'courses/:id/students', name: 'teacher-students', component: () => import('@/views/teacher/TeacherStudentsView.vue') },
      { path: 'assignments', name: 'teacher-assignments', component: () => import('@/views/teacher/TeacherAssignmentsView.vue') },
      { path: 'assignments/:id', name: 'teacher-assignment-detail', component: () => import('@/views/teacher/AssignmentGradingView.vue') },
      { path: 'grades', name: 'teacher-grades', component: () => import('@/views/teacher/TeacherGradesView.vue') },
    ],
  },

  // ---------------- 管理员 ----------------
  {
    path: '/admin',
    component: MainLayout,
    meta: roleGuard(['admin']),
    children: [
      { path: '', redirect: '/admin/dashboard' },
      { path: 'dashboard', name: 'admin-dashboard', component: () => import('@/views/admin/AdminDashboardView.vue') },
      { path: 'users', name: 'admin-users', component: () => import('@/views/admin/AdminUsersView.vue') },
      { path: 'courses', name: 'admin-courses', component: () => import('@/views/admin/AdminCoursesView.vue') },
      { path: 'categories', name: 'admin-categories', component: () => import('@/views/admin/AdminCategoriesView.vue') },
      { path: 'system', name: 'admin-system', component: () => import('@/views/admin/SystemStatusView.vue') },
    ],
  },

  { path: '/403', name: 'forbidden', component: () => import('@/views/error/ForbiddenView.vue') },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/error/NotFoundView.vue') },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.guestOnly && auth.isLoggedIn) {
    return auth.homePath()
  }
  const roles = to.matched.flatMap((record) => (record.meta.roles as Role[] | undefined) ?? [])
  if (to.meta.requiresAuth || roles.length) {
    if (!auth.isLoggedIn) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }
    if (roles.length && !roles.includes(auth.role as Role)) {
      return { name: 'forbidden' }
    }
  }
  return true
})

export default router
