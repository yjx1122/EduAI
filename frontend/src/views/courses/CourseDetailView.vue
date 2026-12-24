<template>
  <div class="eduai-page">
    <el-page-header content="课程详情" @back="router.back()" style="margin-bottom: 16px" />
    <el-skeleton v-if="loading" :rows="8" animated />
    <el-result v-else-if="error" icon="error" title="无法打开课程" :sub-title="error">
      <template #extra><el-button @click="router.push('/courses')">返回课程中心</el-button></template>
    </el-result>
    <template v-else-if="course">
      <div class="eduai-card hero">
        <div class="cover">
          <img v-if="course.cover" :src="course.cover" :alt="course.title" />
          <div v-else class="fallback">{{ course.title.slice(0, 1) }}</div>
        </div>
        <div class="hero-main">
          <div class="title-row">
            <h2>{{ course.title }}</h2>
            <el-tag :type="course.status === 'published' ? 'success' : 'info'">{{ statusLabel }}</el-tag>
            <el-tag type="info" effect="plain">{{ course.difficulty_label }}</el-tag>
          </div>
          <p class="eduai-muted">{{ course.subtitle || '暂无副标题' }}</p>
          <p class="desc">{{ course.description || '暂无课程简介' }}</p>
          <div class="facts">
            <span><el-icon><BookOpen /></el-icon>{{ course.category_name }}</span>
            <span><el-icon><UserRound /></el-icon>{{ course.teacher_name }}</span>
            <span><el-icon><Layers /></el-icon>{{ course.chapter_count }} 个章节</span>
            <span><el-icon><UsersRound /></el-icon>{{ course.student_count }} 人已选课</span>
            <span><el-icon><Clock /></el-icon>预计 {{ course.estimated_hours }} 小时</span>
          </div>
          <div v-if="course.is_enrolled" class="progress-line">
            <span class="eduai-muted">学习进度</span>
            <el-progress :percentage="course.progress_percent" :stroke-width="8" style="flex: 1" />
            <span class="eduai-muted">{{ course.completed_chapter_count }}/{{ course.chapter_count }} 章</span>
          </div>
          <div class="hero-actions">
            <template v-if="auth.isStudent">
              <el-button v-if="course.can_enroll" type="primary" :loading="acting" @click="enroll">立即选课</el-button>
              <template v-else-if="course.is_enrolled">
                <el-button type="primary" @click="startLearning">开始学习</el-button>
                <el-popconfirm title="确定要退课吗？已有成绩或作业时可能被拒绝。" @confirm="drop">
                  <template #reference><el-button :loading="acting">退课</el-button></template>
                </el-popconfirm>
              </template>
              <el-alert v-else-if="!course.is_enrolled" type="info" :closable="false" title="该课程暂不可选（未发布、已归档或暂无章节）" />
            </template>
            <el-button v-if="auth.isTeacher || auth.isAdmin" @click="router.push('/courses')">浏览其他课程</el-button>
          </div>
        </div>
      </div>

      <div class="eduai-card">
        <div class="eduai-section-title"><span>章节目录</span></div>
        <el-empty v-if="!course.chapters.length" description="课程暂无章节" :image-size="70" />
        <div v-for="(chapter, index) in course.chapters" :key="chapter.id" class="chapter-row">
          <span class="index">{{ index + 1 }}</span>
          <div class="chapter-main">
            <strong>{{ chapter.title }}</strong>
            <span class="eduai-muted">预计 {{ chapter.estimated_minutes }} 分钟</span>
          </div>
          <el-button v-if="course.can_learn" size="small" @click="router.push(`/student/learn/${course.id}/${chapter.id}`)">
            学习本章
          </el-button>
          <el-tag v-else size="small" type="info" effect="plain">选课后可学习</el-tag>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { BookOpen, Clock, Layers, UserRound, UsersRound } from 'lucide-vue-next'

import { dropCourse, enrollCourse, fetchCourseDetail } from '@/api/courses'
import { errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import type { CourseDetail } from '@/types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const course = ref<CourseDetail | null>(null)
const loading = ref(true)
const acting = ref(false)
const error = ref('')

const statusLabel = computed(() =>
  course.value?.status === 'published' ? '已发布' : course.value?.status === 'archived' ? '已归档' : '草稿',
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    course.value = await fetchCourseDetail(Number(route.params.id))
  } catch (err) {
    error.value = errorMessage(err, '课程加载失败')
  } finally {
    loading.value = false
  }
}

async function enroll() {
  if (!course.value) return
  acting.value = true
  try {
    const result = await enrollCourse(course.value.id)
    ElMessage.success(result.message)
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '选课失败'))
  } finally {
    acting.value = false
  }
}

async function drop() {
  if (!course.value) return
  acting.value = true
  try {
    await dropCourse(course.value.id)
    ElMessage.success('已退课，历史学习记录已保留')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '退课失败'))
  } finally {
    acting.value = false
  }
}

function startLearning() {
  if (!course.value) return
  const chapterId = course.value.last_chapter_id || course.value.chapters[0]?.id
  if (chapterId) router.push(`/student/learn/${course.value.id}/${chapterId}`)
}

onMounted(load)
</script>

<style scoped>
.hero {
  display: flex;
  gap: 24px;
}
.cover {
  width: 220px;
  height: 150px;
  border-radius: 10px;
  overflow: hidden;
  flex-shrink: 0;
  background: #eef2ff;
}
.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.fallback {
  height: 100%;
  display: grid;
  place-items: center;
  font-size: 48px;
  color: var(--eduai-primary);
}
.hero-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.title-row h2 {
  margin: 0;
}
.desc {
  margin: 0;
  color: #374151;
}
.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  font-size: 13px;
  color: var(--eduai-muted);
}
.facts span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.progress-line {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  margin-top: 4px;
}
.hero-actions {
  display: flex;
  gap: 10px;
  margin-top: 8px;
  align-items: center;
}
.chapter-row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 4px;
  border-bottom: 1px solid var(--eduai-border);
}
.chapter-row:last-child {
  border-bottom: none;
}
.index {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--eduai-primary-soft);
  color: var(--eduai-primary);
  display: grid;
  place-items: center;
  font-size: 12px;
  flex-shrink: 0;
}
.chapter-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}
@media (max-width: 900px) {
  .hero {
    flex-direction: column;
  }
  .cover {
    width: 100%;
  }
}
</style>
