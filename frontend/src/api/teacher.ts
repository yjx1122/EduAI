import http, { getData } from './http'

import type {
  AssignmentStatistics,
  ChapterEditorItem,
  CourseGradeStatistics,
  CourseGrades,
  StudentProgressItem,
  Submission,
  TeacherAssignment,
  TeacherCourseAnalytics,
  TeacherCourseList,
  TeacherDashboard,
  TeacherGradeItem,
} from '@/types'

interface CourseManageResult {
  id: number
  title: string
  status: string
  status_label: string
  message: string
}

interface PageData<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export function fetchTeacherDashboard() {
  return getData<TeacherDashboard>(http.get('/teacher/dashboard'))
}

export function fetchTeacherCourses(params: {
  page?: number
  page_size?: number
  keyword?: string
  status?: string
  category_id?: number
}) {
  return getData<TeacherCourseList>(http.get('/teacher/courses', { params }))
}

export function createCourse(payload: Record<string, unknown>) {
  return getData<CourseManageResult>(http.post('/teacher/courses', payload))
}

export function updateCourse(courseId: number, payload: Record<string, unknown>) {
  return getData<CourseManageResult>(http.patch(`/teacher/courses/${courseId}`, payload))
}

export function publishCourse(courseId: number) {
  return getData<CourseManageResult>(http.post(`/teacher/courses/${courseId}/publish`))
}

export function archiveCourse(courseId: number) {
  return getData<CourseManageResult>(http.post(`/teacher/courses/${courseId}/archive`))
}

export function deleteCourse(courseId: number) {
  return getData<{ course_id: number; deleted: boolean }>(http.delete(`/teacher/courses/${courseId}`))
}

export function fetchCourseStudents(courseId: number, params: { keyword?: string; status?: string; sort?: string }) {
  return getData<StudentProgressItem[]>(http.get(`/teacher/courses/${courseId}/students`, { params }))
}

export function fetchCourseAnalytics(courseId: number) {
  return getData<TeacherCourseAnalytics>(http.get(`/teacher/courses/${courseId}/analytics`))
}

export function fetchChapters(courseId: number) {
  return getData<ChapterEditorItem[]>(http.get(`/teacher/courses/${courseId}/chapters`))
}

export function createChapter(courseId: number, payload: { title: string; content?: string; estimated_minutes?: number }) {
  return getData<ChapterEditorItem>(http.post(`/teacher/courses/${courseId}/chapters`, payload))
}

export function updateChapter(chapterId: number, payload: { title?: string; content?: string; estimated_minutes?: number }) {
  return getData<ChapterEditorItem>(http.patch(`/teacher/chapters/${chapterId}`, payload))
}

export function deleteChapter(chapterId: number) {
  return getData<{ chapter_id: number; deleted: boolean }>(http.delete(`/teacher/chapters/${chapterId}`))
}

export function reorderChapters(courseId: number, chapterIds: number[]) {
  return getData<{ course_id: number; order: number[] }>(
    http.put(`/teacher/courses/${courseId}/chapters/order`, { chapter_ids: chapterIds }),
  )
}

// ---------------- 作业 ----------------
export function fetchTeacherAssignments(params: { course_id?: number; status?: string }) {
  return getData<TeacherAssignment[]>(http.get('/teacher/assignments', { params }))
}

export function createAssignment(payload: {
  course_id: number
  title: string
  description?: string
  total_score?: number
  deadline: string
}) {
  return getData<TeacherAssignment>(http.post('/teacher/assignments', payload))
}

export function updateAssignment(assignmentId: number, payload: Record<string, unknown>) {
  return getData<TeacherAssignment>(http.patch(`/teacher/assignments/${assignmentId}`, payload))
}

export function publishAssignment(assignmentId: number) {
  return getData<TeacherAssignment>(http.post(`/teacher/assignments/${assignmentId}/publish`))
}

export function closeAssignment(assignmentId: number) {
  return getData<TeacherAssignment>(http.post(`/teacher/assignments/${assignmentId}/close`))
}

export function fetchAssignmentStatistics(assignmentId: number) {
  return getData<AssignmentStatistics>(http.get(`/teacher/assignments/${assignmentId}/statistics`))
}

export function fetchSubmissions(assignmentId: number) {
  return getData<Submission[]>(http.get(`/teacher/assignments/${assignmentId}/submissions`))
}

export function gradeSubmission(submissionId: number, score: number, feedback?: string) {
  return getData<Submission>(http.post(`/teacher/submissions/${submissionId}/grade`, { score, feedback }))
}

// ---------------- 成绩 ----------------
export function fetchCourseGrades(courseId: number) {
  return getData<CourseGrades>(http.get(`/teacher/courses/${courseId}/grades`))
}

export function fetchCourseGradeStatistics(courseId: number) {
  return getData<CourseGradeStatistics>(http.get(`/teacher/courses/${courseId}/grades/statistics`))
}

export function saveGrade(payload: { student_id: number; course_id: number; usual_score?: number | null; final_score?: number | null }) {
  return getData<TeacherGradeItem>(http.put('/teacher/grades', payload))
}

export function publishGrade(payload: { student_id: number; course_id: number }) {
  return getData<TeacherGradeItem>(http.post('/teacher/grades/publish', payload))
}

export type { PageData }
