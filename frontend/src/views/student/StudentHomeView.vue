<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>{{ greeting }}</h2>
        <p>这里是你的学习概览，数据来自真实学习记录。</p>
      </div>
      <div class="eduai-actions">
        <el-button @click="router.push('/student/recommendations')">
          <el-icon><Brain /></el-icon>智能推荐
        </el-button>
        <el-button type="primary" @click="router.push('/student/prediction')">
          <el-icon><ChartLine /></el-icon>成绩预测
        </el-button>
      </div>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

      <div class="stats">
        <div class="eduai-stat">
          <span class="label">在学课程</span>
          <span class="value">{{ data?.summary.active_course_count ?? 0 }}</span>
          <span class="hint">已完成 {{ data?.summary.completed_course_count ?? 0 }} 门</span>
        </div>
        <div class="eduai-stat">
          <span class="label">累计学习时长</span>
          <span class="value">{{ data?.summary.total_study_hours ?? 0 }}<small> 小时</small></span>
          <span class="hint">来自学习进度记录</span>
        </div>
        <div class="eduai-stat">
          <span class="label">待完成作业</span>
          <span class="value">{{ data?.summary.pending_assignment_count ?? 0 }}</span>
          <span class="hint">截止前未提交</span>
        </div>
        <div class="eduai-stat">
          <span class="label">近 7 天学习</span>
          <span class="value">{{ weekMinutes }}<small> 分钟</small></span>
          <span class="hint">每日有效学习时间</span>
        </div>
      </div>

      <div class="columns">
        <div class="col-main">
          <div class="eduai-card">
            <div class="eduai-section-title">
              <span>继续学习</span>
              <el-button text @click="router.push('/student/courses')">我的课程</el-button>
            </div>
            <el-empty v-if="!data?.continue_learning.length" description="暂无进行中的课程" :image-size="70" />
            <div v-for="item in data?.continue_learning" :key="item.course_id" class="continue-item">
              <div class="continue-main">
                <strong>{{ item.course_title }}</strong>
                <span class="eduai-muted">
                  {{ item.next_chapter_title ? `下一章：${item.next_chapter_title}` : '全部章节已完成' }}
                </span>
                <el-progress :percentage="item.progress_percent" :stroke-width="6" />
              </div>
              <el-button
                type="primary"
                plain
                :disabled="!item.next_chapter_id"
                @click="router.push(`/student/learn/${item.course_id}/${item.next_chapter_id}`)"
              >
                继续学习
              </el-button>
            </div>
          </div>

          <div class="eduai-card">
            <div class="eduai-section-title">
              <span>待完成作业</span>
              <el-button text @click="router.push('/student/assignments')">全部作业</el-button>
            </div>
            <el-empty v-if="!data?.pending_assignments.length" description="没有待完成作业" :image-size="70" />
            <el-table v-else :data="data.pending_assignments" size="small">
              <el-table-column prop="title" label="作业" min-width="150" />
              <el-table-column prop="course_title" label="课程" min-width="120" />
              <el-table-column prop="deadline" label="截止时间" width="150" />
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.is_overdue ? 'danger' : 'info'">
                    {{ row.is_overdue ? '已逾期' : `剩 ${row.days_left ?? 0} 天` }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <div class="col-side">
          <div class="eduai-card">
            <div class="eduai-section-title"><span>学习活跃度</span></div>
            <div class="week-bars">
              <div v-for="point in data?.weekly_activity" :key="point.date" class="bar-col">
                <div class="bar" :style="{ height: barHeight(point.minutes) }" />
                <span>{{ point.label }}</span>
                <small>{{ point.minutes }}m</small>
              </div>
            </div>
          </div>

          <div class="eduai-card">
            <div class="eduai-section-title"><span>推荐课程</span></div>
            <div v-for="course in data?.featured_courses" :key="course.id" class="featured" @click="router.push(`/courses/${course.id}`)">
              <strong>{{ course.title }}</strong>
              <span class="eduai-muted">{{ course.category_name }} · {{ course.teacher_name }}</span>
            </div>
            <el-button text type="primary" style="margin-top: 8px" @click="router.push('/courses')">
              前往课程中心
            </el-button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Brain, ChartLine } from 'lucide-vue-next'

import { fetchStudentDashboard } from '@/api/student'
import { errorMessage } from '@/api/http'
import type { StudentDashboard } from '@/types'

const router = useRouter()
const loading = ref(true)
const error = ref('')
const data = ref<StudentDashboard | null>(null)

const greeting = computed(() => data.value?.greeting ?? '你好')

const weekMinutes = computed(() =>
  (data.value?.weekly_activity ?? []).reduce((sum, point) => sum + point.minutes, 0),
)

const maxMinutes = computed(() =>
  Math.max(30, ...(data.value?.weekly_activity ?? []).map((point) => point.minutes)),
)

function barHeight(minutes: number): string {
  return `${Math.max(6, Math.round((minutes / maxMinutes.value) * 90))}px`
}

onMounted(async () => {
  try {
    data.value = await fetchStudentDashboard()
  } catch (err) {
    error.value = errorMessage(err, '学习首页加载失败')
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
.stats small {
  font-size: 13px;
  font-weight: 500;
  color: var(--eduai-muted);
}
.columns {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  gap: 16px;
}
.continue-item {
  display: flex;
  gap: 16px;
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid var(--eduai-border);
}
.continue-item:last-child {
  border-bottom: none;
}
.continue-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.week-bars {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  height: 140px;
  gap: 6px;
}
.bar-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  flex: 1;
  font-size: 12px;
  color: var(--eduai-muted);
}
.bar {
  width: 100%;
  max-width: 26px;
  background: linear-gradient(180deg, #60a5fa, #2563eb);
  border-radius: 6px 6px 2px 2px;
}
.featured {
  padding: 10px 0;
  border-bottom: 1px dashed var(--eduai-border);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.featured:last-of-type {
  border-bottom: none;
}
.featured:hover strong {
  color: var(--eduai-primary);
}
@media (max-width: 1100px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
  .columns {
    grid-template-columns: 1fr;
  }
}
</style>
