// 与后端 Pydantic 响应结构一一对应的前端类型定义。
// 字段命名完全沿用后端序列化结果，前端不自行发明字段。

export type Role = 'student' | 'teacher' | 'admin'

export interface ApiResponse<T> {
  code: number
  message: string
  data: T
}

export interface AuthUser {
  id: number
  username: string
  real_name: string
  email?: string | null
  avatar?: string | null
  role: Role
  status: string
}

export interface LoginData {
  access_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}

// ---------------- 课程 ----------------
export interface Category {
  id: number
  name: string
  icon?: string | null
}

export interface CourseCard {
  id: number
  title: string
  subtitle?: string | null
  cover?: string | null
  difficulty: string
  difficulty_label: string
  estimated_hours: number
  category_id: number
  category_name: string
  teacher_name: string
  status: string
  chapter_count: number
  student_count: number
  is_enrolled: boolean
  enrollment_status?: string | null
  learning_status: string
  progress_percent: number
}

export interface CourseListData {
  items: CourseCard[]
  total: number
  page: number
  page_size: number
}

export interface ChapterDetail {
  id: number
  title: string
  sort_order: number
  estimated_minutes: number
  content?: string | null
}

export interface CourseDetail {
  id: number
  title: string
  subtitle?: string | null
  description?: string | null
  cover?: string | null
  difficulty: string
  difficulty_label: string
  estimated_hours: number
  status: string
  category_id: number
  category_name: string
  teacher_name: string
  is_enrolled: boolean
  enrollment_status?: string | null
  can_enroll: boolean
  can_learn: boolean
  chapter_count: number
  student_count: number
  completed_chapter_count: number
  progress_percent: number
  last_chapter_id?: number | null
  chapters: ChapterDetail[]
}

export interface EnrollResult {
  course_id: number
  enrollment_id: number
  status: string
  message: string
  progress_percent: number
  next_chapter_id?: number | null
}

export interface MyCourseItem {
  course_id: number
  title: string
  cover?: string | null
  category_name: string
  teacher_name: string
  difficulty_label: string
  estimated_hours: number
  course_status: string
  enrollment_status: string
  learning_status: string
  completed_chapters: number
  total_chapters: number
  progress_percent: number
  study_hours: number
  last_studied_at?: string | null
  next_chapter_id?: number | null
  next_chapter_title?: string | null
  can_drop: boolean
  drop_block_reason?: string | null
}

export interface MyCoursesData {
  summary: { total: number; learning: number; completed: number; history: number; total_study_hours: number }
  items: MyCourseItem[]
}

// ---------------- 学生首页 ----------------
export interface StudentDashboard {
  user: { id: number; real_name: string; avatar?: string | null; username: string; role: string }
  greeting: string
  summary: {
    active_course_count: number
    completed_course_count: number
    total_study_hours: number
    pending_assignment_count: number
  }
  weekly_activity: { date: string; label: string; minutes: number }[]
  continue_learning: {
    course_id: number
    course_title: string
    cover?: string | null
    progress_percent: number
    next_chapter_id?: number | null
    next_chapter_title?: string | null
    last_studied_at?: string | null
  }[]
  my_courses: { course_id: number; title: string; cover?: string | null; category_name: string; teacher_name: string; progress_percent: number; status: string }[]
  pending_assignments: { id: number; title: string; course_id: number; course_title: string; deadline: string; days_left?: number | null; is_overdue: boolean }[]
  featured_courses: { id: number; title: string; cover?: string | null; category_name: string; teacher_name: string; estimated_hours: number; difficulty: string; difficulty_label: string }[]
}

// ---------------- 在线学习 ----------------
export interface LearningChapterItem {
  id: number
  title: string
  sort_order: number
  estimated_minutes: number
  is_completed: boolean
  progress_percent: number
}

export interface ChapterContent {
  course: {
    id: number
    title: string
    teacher_name: string
    category_name: string
    status: string
    chapter_count: number
    completed_chapters: number
    progress_percent: number
    total_study_seconds: number
  }
  chapter: ChapterDetail
  chapters: LearningChapterItem[]
  prev_chapter_id?: number | null
  next_chapter_id?: number | null
  is_completed: boolean
  is_course_completed: boolean
}

export interface CompleteResult {
  chapter_id: number
  already_completed: boolean
  completed_chapters: number
  chapter_count: number
  progress_percent: number
  is_course_completed: boolean
  next_chapter_id?: number | null
  next_chapter_title?: string | null
}

export interface LearningEventResult {
  event_id: string
  accepted_seconds: number
  duplicate: boolean
  chapter_study_seconds: number
  total_study_seconds: number
}

// ---------------- AI ----------------
export interface RecommendationItem {
  course_id: number
  title: string
  subtitle?: string | null
  cover?: string | null
  difficulty: string
  category_id: number
  category_name: string
  teacher_name: string
  estimated_hours: number
  score: number | null
  reason: string
}

export interface RecommendationData {
  items: RecommendationItem[]
  strategy: 'neumf' | 'popularity'
  degraded: boolean
  degrade_reason?: string | null
  model_version?: string | null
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
  model_version?: string | null
  generated_at: string
  degraded: boolean
  reason?: string | null
}

// ---------------- 分析 / 计划 ----------------
export interface AnalyticsCourse {
  course_id: number
  course_title: string
  total_study_minutes: number
  recent_7d_minutes: number
  active_days: number
  chapter_count: number
  completed_chapters: number
  chapter_completion_rate: number
  assignment_count: number
  submitted_assignments: number
  assignment_submission_rate: number | null
  graded_assignment_average: number | null
  last_studied_at?: string | null
  reminders: string[]
}

export interface StudentAnalytics {
  student_id: number
  student_name: string
  course_count: number
  total_study_minutes: number
  recent_7d_minutes: number
  last_30d_trend: { date: string; minutes: number }[]
  courses: AnalyticsCourse[]
}

export interface StudyPlanTask {
  sequence: number
  date: string
  course_id: number
  course_title: string
  chapter_id: number
  chapter_title: string
  planned_minutes: number
  reason: string
  part: number
  split: boolean
}

export interface StudyPlan {
  student_id: number
  daily_minutes: number
  start_date: string
  expected_finish_date?: string | null
  total_tasks: number
  total_minutes: number
  empty: boolean
  empty_reason?: string | null
  schedule: StudyPlanTask[]
  suggestions: { course_id: number; title: string; reason: string }[]
  course_risk: Record<string, { level: number | null; confidence: number | null; reason: string | null } | null>
  model_available: boolean
}

// ---------------- 作业 ----------------
export interface Submission {
  id: number
  assignment_id: number
  assignment_title: string
  student_id: number
  student_name?: string
  content: string
  submitted_at: string
  status: string
  status_label: string
  is_late: boolean
  score: number | null
  feedback: string | null
  graded_at?: string | null
}

export interface StudentAssignment {
  id: number
  title: string
  description?: string | null
  total_score: number
  deadline: string
  status: string
  status_label: string
  is_overdue: boolean
  my_submission: Submission | null
}

export interface TeacherAssignment {
  id: number
  course_id: number
  course_title: string
  title: string
  description?: string | null
  total_score: number
  deadline: string
  status: string
  status_label: string
  created_at: string
  updated_at: string
  submission_count: number
  enrolled_count: number
  graded_count: number
}

export interface AssignmentStatistics {
  assignment_id: number
  enrolled_count: number
  submitted_count: number
  not_submitted: string[]
  submission_rate: number
  average_score: number | null
  highest_score: number | null
  lowest_score: number | null
  graded_count: number
}

// ---------------- 成绩 ----------------
export interface TeacherGradeItem {
  id: number
  student_id: number
  student_name: string
  course_id: number
  course_title: string
  usual_score: number | null
  final_score: number | null
  total_score: number | null
  grade_level: string | null
  grade_level_label: string | null
  published: boolean
  published_at?: string | null
  assignment_average: number | null
}

export interface CourseGradeStatistics {
  course_id: number
  course_title: string
  student_count: number
  published_count: number
  average: number | null
  highest: number | null
  lowest: number | null
  pass_rate: number | null
  distribution: Record<string, number>
}

export interface CourseGrades {
  items: TeacherGradeItem[]
  statistics: CourseGradeStatistics
}

export interface MyGrade {
  course_id: number
  course_title: string
  usual_score: number | null
  final_score: number | null
  total_score: number | null
  grade_level: string | null
  grade_level_label: string | null
  published_at?: string | null
}

// ---------------- 教师端 ----------------
export interface TeacherDashboard {
  user: { id: number; real_name: string; avatar?: string | null; username: string; role: string }
  greeting: string
  course_count: number
  student_count: number
  pending_grading_count: number
  graded_count: number
  courses: { id: number; title: string; cover?: string | null; category_name: string; difficulty: string; status: string; chapter_count: number; student_count: number }[]
  recent_submissions: { id: number; student_name: string; assignment_title: string; course_title: string; submitted_at: string; status: string; score: number | null }[]
}

export interface TeacherCourseCard {
  id: number
  title: string
  subtitle?: string | null
  cover?: string | null
  category_id: number
  category_name: string
  teacher_name: string
  difficulty: string
  difficulty_label: string
  status: string
  status_label: string
  chapter_count: number
  student_count: number
  estimated_hours: number
  updated_at: string
}

export interface TeacherCourseList {
  items: TeacherCourseCard[]
  total: number
  page: number
  page_size: number
  draft_count: number
  published_count: number
  archived_count: number
}

export interface ChapterEditorItem {
  id: number
  title: string
  sort_order: number
  estimated_minutes: number
  content: string
  has_learning_records: boolean
  updated_at: string
}

export interface StudentProgressItem {
  student_id: number
  real_name: string
  username: string
  avatar?: string | null
  enrolled_at: string
  completed_chapters: number
  total_chapters: number
  progress_percent: number
  study_hours: number
  last_studied_at?: string | null
  learning_status: string
  learning_status_label: string
  completed_chapter_titles: string[]
  reminder?: string | null
}

export interface TeacherCourseAnalytics {
  course_id: number
  course_title: string
  student_count: number
  students: {
    student_id: number
    student_name: string
    total_study_minutes: number
    recent_7d_minutes: number
    active_days: number
    chapter_completion_rate: number
    assignment_submission_rate: number | null
    graded_assignment_average: number | null
    last_studied_at?: string | null
    reminders: string[]
  }[]
}

// ---------------- 管理员 ----------------
export interface AdminDashboard {
  stats: {
    user_total: number
    student_count: number
    teacher_count: number
    admin_count: number
    course_total: number
    published_course_count: number
    enrollment_count: number
    assignment_count: number
    learning_log_count: number
  }
  role_distribution: { role: string; label: string; count: number }[]
  category_distribution: { name: string; count: number }[]
  recent_users: { id: number; username: string; real_name: string; role: string; status: string; created_at: string }[]
  system_status: Record<string, string>
}

export interface AdminUserItem {
  id: number
  username: string
  real_name: string
  email?: string | null
  avatar?: string | null
  role: string
  role_label: string
  status: string
  status_label: string
  last_login_at?: string | null
  created_at: string
}

export interface AdminUserList {
  items: AdminUserItem[]
  total: number
  page: number
  page_size: number
  role_counts: Record<string, number>
}

export interface AdminCourseItem {
  id: number
  title: string
  cover?: string | null
  category_name: string
  teacher_name: string
  status: string
  status_label: string
  chapter_count: number
  student_count: number
  updated_at: string
}

export interface AdminCourseList {
  items: AdminCourseItem[]
  total: number
  page: number
  page_size: number
  status_counts: Record<string, number>
}

export interface AdminCategoryItem {
  id: number
  name: string
  description?: string | null
  icon?: string | null
  sort_order: number
  course_count: number
}

export interface HealthData {
  status: string
  database: { status: string; type: string }
  version: string
  demo_data: boolean
  models: {
    ncf_recommendation: string
    mlp_grade_prediction: string
    inference_device: string
    ncf_version?: string | null
    mlp_version?: string | null
  }
  server_time: string
}
