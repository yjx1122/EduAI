import axios, { AxiosError } from 'axios'

import type { ApiResponse } from '@/types'

// 开发环境走 Vite 代理，生产环境与后端同源部署，统一使用 /api 前缀。
export const TOKEN_KEY = 'eduai_token'
export const USER_KEY = 'eduai_user'

const http = axios.create({ baseURL: '/api/v1', timeout: 20000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

type UnauthorizedHandler = () => void
let unauthorizedHandler: UnauthorizedHandler | null = null

export function onUnauthorized(handler: UnauthorizedHandler) {
  unauthorizedHandler = handler
}

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiResponse<unknown>>) => {
    const status = error.response?.status
    if (status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      unauthorizedHandler?.()
    }
    return Promise.reject(error)
  },
)

/** 统一提取后端返回的业务错误信息（{code,message,data} 结构）。 */
export function errorMessage(error: unknown, fallback = '操作失败，请稍后重试'): string {
  const err = error as AxiosError<ApiResponse<unknown>>
  const message = err?.response?.data?.message
  if (typeof message === 'string' && message) return message
  if (err?.response?.status === 403) return '权限不足，无法访问该功能'
  if (err?.code === 'ECONNABORTED') return '请求超时，请检查网络后重试'
  if (!err?.response) return '无法连接服务器，请确认后端已启动'
  return fallback
}

export async function getData<T>(request: Promise<{ data: ApiResponse<T> }>): Promise<T> {
  const response = await request
  return response.data.data
}

export default http
