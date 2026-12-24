/** 格式化工具：所有数值来自后端真实数据，不在前端重新计算业务规则。 */

export function formatHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return '-'
  return `${hours} 小时`
}

export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '-'
  if (minutes < 60) return `${Math.round(minutes)} 分钟`
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  return m ? `${h} 小时 ${m} 分钟` : `${h} 小时`
}

export function formatSeconds(seconds: number | null | undefined): string {
  if (!seconds) return '0 分钟'
  return formatMinutes(seconds / 60)
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return '-'
  return `${(value * 100).toFixed(digits)}%`
}

export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return '-'
  return Number(value).toFixed(2).replace(/\.00$/, '')
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '-'
  return value.replace('T', ' ').slice(0, 16)
}

export const DIFFICULTY_LABELS: Record<string, string> = {
  beginner: '入门',
  intermediate: '进阶',
  advanced: '高级',
}

export const ROLE_LABELS: Record<string, string> = {
  student: '学生',
  teacher: '教师',
  admin: '管理员',
}

export const LEARNING_STATUS_LABELS: Record<string, string> = {
  available: '可加入',
  not_started: '未开始',
  in_progress: '学习中',
  completed: '已完成',
  archived: '已归档',
}

export const GRADE_LEVEL_LABELS: Record<string, string> = {
  excellent: '优秀',
  good: '良好',
  medium: '中等',
  poor: '较差',
}

export const LEVEL_TEXT: Record<number, string> = {
  0: '较差',
  1: '中等',
  2: '良好',
  3: '优秀',
}

export function gradeLevelTagType(level: string | null | undefined): 'success' | 'warning' | 'danger' | 'info' {
  if (level === 'excellent') return 'success'
  if (level === 'good') return 'info'
  if (level === 'medium') return 'warning'
  if (level === 'poor') return 'danger'
  return 'info'
}

export function courseStatusTagType(status: string | null | undefined): 'success' | 'warning' | 'info' | 'danger' {
  if (status === 'published') return 'success'
  if (status === 'draft') return 'warning'
  if (status === 'archived') return 'info'
  if (status === 'closed') return 'danger'
  return 'info'
}
