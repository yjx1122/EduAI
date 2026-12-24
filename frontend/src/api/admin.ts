import http, { getData } from './http'

import type {
  AdminCategoryItem,
  AdminCourseList,
  AdminDashboard,
  AdminUserItem,
  AdminUserList,
  HealthData,
} from '@/types'

export function fetchAdminDashboard() {
  return getData<AdminDashboard>(http.get('/admin/dashboard'))
}

export function fetchAdminUsers(params: { page?: number; page_size?: number; keyword?: string; role?: string; status?: string }) {
  return getData<AdminUserList>(http.get('/admin/users', { params }))
}

export function createUser(payload: { username: string; password: string; real_name: string; role: string; email?: string }) {
  return getData<AdminUserItem>(http.post('/admin/users', payload))
}

export function updateUser(userId: number, payload: Record<string, unknown>) {
  return getData<AdminUserItem>(http.patch(`/admin/users/${userId}`, payload))
}

export function updateUserStatus(userId: number, status: string) {
  return getData<AdminUserItem>(http.patch(`/admin/users/${userId}/status`, { status }))
}

export function resetUserPassword(userId: number, newPassword: string) {
  return getData<AdminUserItem>(http.post(`/admin/users/${userId}/reset-password`, { new_password: newPassword }))
}

export function fetchAdminCourses(params: { page?: number; page_size?: number; keyword?: string; status?: string; category_id?: number }) {
  return getData<AdminCourseList>(http.get('/admin/courses', { params }))
}

export function adminArchiveCourse(courseId: number) {
  return getData<{ course_id: number; status: string }>(http.post(`/admin/courses/${courseId}/archive`))
}

export function adminPublishCourse(courseId: number) {
  return getData<{ course_id: number; status: string }>(http.post(`/admin/courses/${courseId}/publish`))
}

export function fetchAdminCategories() {
  return getData<AdminCategoryItem[]>(http.get('/admin/categories'))
}

export function createCategory(payload: { name: string; description?: string; icon?: string; sort_order?: number }) {
  return getData<AdminCategoryItem>(http.post('/admin/categories', payload))
}

export function updateCategory(categoryId: number, payload: Record<string, unknown>) {
  return getData<AdminCategoryItem>(http.patch(`/admin/categories/${categoryId}`, payload))
}

export function deleteCategory(categoryId: number) {
  return getData<{ category_id: number; deleted: boolean }>(http.delete(`/admin/categories/${categoryId}`))
}

export function fetchHealth() {
  return getData<HealthData>(http.get('/health'))
}
