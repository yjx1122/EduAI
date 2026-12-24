import http, { getData } from './http'

import type {
  MyCoursesData,
  MyGrade,
  PredictionData,
  RecommendationData,
  StudentAnalytics,
  StudentAssignment,
  StudentDashboard,
  StudyPlan,
  Submission,
} from '@/types'

export function fetchStudentDashboard() {
  return getData<StudentDashboard>(http.get('/student/dashboard'))
}

export function fetchMyCourses() {
  return getData<MyCoursesData>(http.get('/student/courses'))
}

export function fetchMyGrades() {
  return getData<MyGrade[]>(http.get('/student/grades'))
}

export function fetchStudentAnalytics() {
  return getData<StudentAnalytics>(http.get('/student/analytics'))
}

export function fetchStudyPlan(dailyMinutes = 60) {
  return getData<StudyPlan>(http.get('/student/study-plan', { params: { daily_minutes: dailyMinutes } }))
}

export function fetchRecommendations(topK = 10) {
  return getData<RecommendationData>(http.get('/recommendations', { params: { top_k: topK } }))
}

export function fetchScorePrediction(courseId: number) {
  return getData<PredictionData>(http.get('/predictions/score', { params: { course_id: courseId } }))
}

export function fetchCourseAssignments(courseId: number) {
  return getData<StudentAssignment[]>(http.get(`/student/courses/${courseId}/assignments`))
}

export function submitAssignment(assignmentId: number, content: string) {
  return getData<Submission>(http.post(`/student/assignments/${assignmentId}/submissions`, { content }))
}

export function fetchMySubmission(assignmentId: number) {
  return getData<Submission>(http.get(`/student/assignments/${assignmentId}/submission`))
}

export function fetchMySubmissions(courseId?: number) {
  return getData<Submission[]>(http.get('/student/submissions', { params: { course_id: courseId } }))
}
