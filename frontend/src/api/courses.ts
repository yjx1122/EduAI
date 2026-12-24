import http, { getData } from './http'

import type {
  Category,
  ChapterContent,
  CompleteResult,
  CourseDetail,
  CourseListData,
  EnrollResult,
  LearningEventResult,
} from '@/types'

export function fetchCategories() {
  return getData<Category[]>(http.get('/categories'))
}

export function fetchCourses(params: {
  page?: number
  page_size?: number
  keyword?: string
  category_id?: number
  difficulty?: string
  sort?: string
}) {
  return getData<CourseListData>(http.get('/courses', { params }))
}

export function fetchCourseDetail(courseId: number) {
  return getData<CourseDetail>(http.get(`/courses/${courseId}`))
}

export function enrollCourse(courseId: number) {
  return getData<EnrollResult>(http.post(`/courses/${courseId}/enroll`))
}

export function dropCourse(courseId: number) {
  return getData<{ course_id: number; status: string; history_kept: boolean }>(
    http.delete(`/courses/${courseId}/enrollment`),
  )
}

export function fetchChapterContent(courseId: number, chapterId: number) {
  return getData<ChapterContent>(http.get(`/learning/courses/${courseId}/chapters/${chapterId}`))
}

export function completeChapter(chapterId: number) {
  return getData<CompleteResult>(http.post(`/learning/chapters/${chapterId}/complete`))
}

export function reportLearningEvent(payload: {
  event_id: string
  course_id: number
  chapter_id: number
  duration_seconds: number
  started_at?: string
  ended_at?: string
}) {
  return getData<LearningEventResult>(http.post('/learning/events', payload))
}
