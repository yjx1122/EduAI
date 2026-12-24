import axios from 'axios'

// 生产环境与 Vite 开发代理共用 /api 前缀，不写死后端主机。
const http = axios.create({ baseURL: '/api/v1', timeout: 15000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('eduai_token') || sessionStorage.getItem('eduai_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('eduai_token')
      localStorage.removeItem('eduai_user')
    }
    return Promise.reject(error)
  },
)

export interface ApiResponse<T> {
  code: number
  message: string
  data: T
}

export interface RecommendationItem {
  course_id: number
  title: string
  subtitle: string | null
  cover: string | null
  difficulty: string
  category_id: number
  category_name: string
  teacher_name: string
  estimated_hours: number
  score: number
  reason: string
}

export interface RecommendationData {
  items: RecommendationItem[]
  strategy: 'neumf' | 'popularity'
  degraded: boolean
  degrade_reason: string | null
  model_version: string | null
  generated_at: string
  candidate_count: number
}

export interface PredictionData {
  course_id: number
  course_title: string
  level: number | null
  level_label: string | null
  confidence: number | null
  probabilities: Record<string, number> | null
  features: Record<string, number | null> | null
  advice: string[]
  model_version: string | null
  generated_at: string
  degraded: boolean
  reason: string | null
}

export interface MyCourseItem {
  course_id: number
  title: string
  progress_percent: number
  learning_status: string
}

export function fetchRecommendations(topK = 10) {
  return http.get<ApiResponse<RecommendationData>>('/recommendations', { params: { top_k: topK } })
}

export function fetchScorePrediction(courseId: number) {
  return http.get<ApiResponse<PredictionData>>('/predictions/score', { params: { course_id: courseId } })
}

export function fetchMyCourses() {
  return http.get<ApiResponse<{ items: MyCourseItem[] }>>('/student/courses')
}

export function login(username: string, password: string) {
  return http.post<ApiResponse<{ access_token: string; user: { id: number; username: string; real_name: string; role: string } }>>(
    '/auth/login',
    { username, password },
  )
}

export default http
