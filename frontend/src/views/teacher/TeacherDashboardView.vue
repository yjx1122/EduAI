<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>{{ data?.greeting || '教师工作台' }}</h2>
        <p>你负责的课程、学生与作业批改情况。</p>
      </div>
      <el-button type="primary" @click="router.push('/teacher/courses')">课程管理</el-button>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
      <template v-if="data">
        <div class="stats">
          <div class="eduai-stat"><span class="label">负责课程</span><span class="value">{{ data.course_count }}</span></div>
          <div class="eduai-stat"><span class="label">选课学生</span><span class="value">{{ data.student_count }}</span></div>
          <div class="eduai-stat">
            <span class="label">待批改提交</span>
            <span class="value warn">{{ data.pending_grading_count }}</span>
            <span class="hint">已提交或迟交、尚未批改</span>
          </div>
          <div class="eduai-stat"><span class="label">已批改</span><span class="value">{{ data.graded_count }}</span></div>
        </div>

        <div class="columns">
          <div class="eduai-card">
            <div class="eduai-section-title">
              <span>我的课程</span>
              <el-button text @click="router.push('/teacher/courses')">全部课程</el-button>
            </div>
            <el-empty v-if="!data.courses.length" description="暂无课程" :image-size="70" />
            <div v-for="course in data.courses.slice(0, 5)" :key="course.id" class="course-row" @click="router.push(`/teacher/courses/${course.id}/chapters`)">
              <div>
                <strong>{{ course.title }}</strong>
                <p class="eduai-muted">{{ course.category_name }} · {{ course.chapter_count }} 章 · {{ course.student_count }} 人</p>
              </div>
              <el-tag size="small" :type="course.status === 'published' ? 'success' : course.status === 'draft' ? 'warning' : 'info'">
                {{ course.status === 'published' ? '已发布' : course.status === 'draft' ? '草稿' : '已归档' }}
              </el-tag>
            </div>
          </div>

          <div class="eduai-card">
            <div class="eduai-section-title"><span>最近提交</span></div>
            <el-empty v-if="!data.recent_submissions.length" description="暂无提交记录" :image-size="70" />
            <div v-for="item in data.recent_submissions" :key="item.id" class="submission-row">
              <div>
                <strong>{{ item.student_name }}</strong>
                <span class="eduai-muted"> · {{ item.assignment_title }}</span>
                <p class="eduai-muted small">{{ item.course_title }} · {{ item.submitted_at }}</p>
              </div>
              <el-tag size="small" :type="item.status === 'graded' ? 'success' : item.status === 'late' ? 'warning' : 'info'">
                {{ item.status === 'graded' ? `已批改 ${item.score ?? ''}` : item.status === 'late' ? '迟交' : '待批改' }}
              </el-tag>
            </div>
            <el-button text type="primary" @click="router.push('/teacher/assignments')">前往作业管理</el-button>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchTeacherDashboard } from '@/api/teacher'
import { errorMessage } from '@/api/http'
import type { TeacherDashboard } from '@/types'

const router = useRouter()
const data = ref<TeacherDashboard | null>(null)
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    data.value = await fetchTeacherDashboard()
  } catch (err) {
    error.value = errorMessage(err, '教师工作台加载失败')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.value.warn {
  color: var(--eduai-warning);
}
.columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.course-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  border-bottom: 1px solid var(--eduai-border);
  cursor: pointer;
}
.course-row:hover strong {
  color: var(--eduai-primary);
}
.course-row p {
  margin: 2px 0 0;
  font-size: 12px;
}
.submission-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px dashed var(--eduai-border);
}
.small {
  font-size: 12px;
}
@media (max-width: 1000px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
  .columns {
    grid-template-columns: 1fr;
  }
}
</style>
