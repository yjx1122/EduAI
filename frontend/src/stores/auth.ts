import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { fetchMe, login as loginApi } from '@/api/auth'
import { TOKEN_KEY, USER_KEY } from '@/api/http'
import type { AuthUser, Role } from '@/types'

function readUser(): AuthUser | null {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null') as AuthUser | null
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref<AuthUser | null>(readUser())

  const isLoggedIn = computed(() => Boolean(token.value))
  const role = computed<Role | ''>(() => user.value?.role ?? '')
  const isStudent = computed(() => role.value === 'student')
  const isTeacher = computed(() => role.value === 'teacher')
  const isAdmin = computed(() => role.value === 'admin')
  const displayName = computed(() => user.value?.real_name || user.value?.username || '')

  function persist() {
    if (token.value) localStorage.setItem(TOKEN_KEY, token.value)
    else localStorage.removeItem(TOKEN_KEY)
    if (user.value) localStorage.setItem(USER_KEY, JSON.stringify(user.value))
    else localStorage.removeItem(USER_KEY)
  }

  async function login(username: string, password: string) {
    const data = await loginApi(username, password)
    token.value = data.access_token
    user.value = data.user
    persist()
    return data.user
  }

  function logout() {
    token.value = ''
    user.value = null
    persist()
  }

  /** 刷新页面后校验令牌是否仍然有效（账号被禁用/密码重置会使令牌失效）。 */
  async function restore() {
    if (!token.value) return
    try {
      user.value = await fetchMe()
      persist()
    } catch {
      // 401 拦截器已经清理本地存储；其它错误保留现有会话，由页面自行提示。
    }
  }

  function homePath(): string {
    if (isAdmin.value) return '/admin/dashboard'
    if (isTeacher.value) return '/teacher/dashboard'
    return '/student/home'
  }

  return {
    token,
    user,
    isLoggedIn,
    role,
    isStudent,
    isTeacher,
    isAdmin,
    displayName,
    login,
    logout,
    restore,
    homePath,
  }
})
