<template>
  <div class="eduai-page">
    <el-page-header content="作业提交与批改" @back="router.push('/teacher/assignments')" style="margin-bottom: 16px" />

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <template v-if="assignment">
      <div class="eduai-card">
        <div class="head">
          <div>
            <h3 style="margin: 0">{{ assignment.title }}</h3>
            <p class="eduai-muted" style="margin: 4px 0 0">
              {{ assignment.course_title }} · 满分 {{ assignment.total_score }} · 截止 {{ assignment.deadline }}
              <el-tag size="small" :type="courseStatusTagType(assignment.status)" style="margin-left: 6px">{{ assignment.status_label }}</el-tag>
            </p>
          </div>
          <el-button :loading="loading" @click="load">刷新</el-button>
        </div>
      </div>

      <div v-if="statistics" class="stats">
        <div class="eduai-stat"><span class="label">选课人数</span><span class="value">{{ statistics.enrolled_count }}</span></div>
        <div class="eduai-stat"><span class="label">已提交</span><span class="value">{{ statistics.submitted_count }}</span></div>
        <div class="eduai-stat"><span class="label">提交率</span><span class="value">{{ Math.round(statistics.submission_rate * 100) }}%</span></div>
        <div class="eduai-stat"><span class="label">平均分</span><span class="value">{{ statistics.average_score ?? '-' }}</span></div>
      </div>
      <div v-if="statistics?.not_submitted.length" class="eduai-card not-submitted">
        <strong>未提交学生：</strong>
        <el-tag v-for="name in statistics.not_submitted" :key="name" size="small" type="info" style="margin-right: 6px">{{ name }}</el-tag>
      </div>

      <div class="eduai-card" v-loading="loading">
        <div class="eduai-section-title"><span>学生提交（{{ submissions.length }}）</span></div>
        <el-empty v-if="!submissions.length" description="暂无学生提交" />
        <div v-for="item in submissions" :key="item.id" class="submission">
          <div class="sub-head">
            <strong>{{ item.student_name }}</strong>
            <el-tag size="small" :type="item.status === 'graded' ? 'success' : item.status === 'late' ? 'warning' : 'info'">
              {{ item.status_label }}
            </el-tag>
            <span class="eduai-muted small">提交于 {{ item.submitted_at }}</span>
            <span v-if="item.score !== null" class="score">得分 {{ item.score }}</span>
          </div>
          <pre class="content">{{ item.content }}</pre>
          <div v-if="item.status === 'graded'" class="graded">
            <el-tag type="success" size="small" effect="plain">已批改 {{ item.score }} 分</el-tag>
            <span class="eduai-muted">评语：{{ item.feedback || '无' }}</span>
            <span class="eduai-muted small">{{ item.graded_at }}</span>
          </div>
          <div v-else class="grade-form">
            <el-input-number v-model="gradeForms[item.id].score" :min="0" :max="assignment.total_score" :precision="1" placeholder="分数" />
            <el-input v-model="gradeForms[item.id].feedback" placeholder="评语（可选）" maxlength="1000" style="flex: 1" />
            <el-button type="primary" :loading="gradingId === item.id" @click="grade(item)">提交批改</el-button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errorMessage } from '@/api/http'
import {
  fetchAssignmentStatistics,
  fetchSubmissions,
  fetchTeacherAssignments,
  gradeSubmission,
} from '@/api/teacher'
import type { AssignmentStatistics, Submission, TeacherAssignment } from '@/types'
import { courseStatusTagType } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const assignmentId = Number(route.params.id)
const assignment = ref<TeacherAssignment | null>(null)
const statistics = ref<AssignmentStatistics | null>(null)
const submissions = ref<Submission[]>([])
const loading = ref(false)
const error = ref('')
const gradingId = ref<number | null>(null)
const gradeForms = reactive<Record<number, { score: number | undefined; feedback: string }>>({})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [list, stats, subs] = await Promise.all([
      fetchTeacherAssignments({}),
      fetchAssignmentStatistics(assignmentId),
      fetchSubmissions(assignmentId),
    ])
    assignment.value = list.find((a) => a.id === assignmentId) ?? null
    statistics.value = stats
    submissions.value = subs
    for (const sub of subs) {
      if (!gradeForms[sub.id]) {
        gradeForms[sub.id] = { score: sub.score ?? undefined, feedback: sub.feedback ?? '' }
      }
    }
  } catch (err) {
    error.value = errorMessage(err, '提交记录加载失败')
  } finally {
    loading.value = false
  }
}

async function grade(item: Submission) {
  const form = gradeForms[item.id]
  if (form.score === undefined || form.score === null) {
    ElMessage.warning('请填写分数')
    return
  }
  gradingId.value = item.id
  try {
    await gradeSubmission(item.id, form.score, form.feedback.trim() || undefined)
    ElMessage.success('批改完成')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '批改失败'))
  } finally {
    gradingId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.small {
  font-size: 12px;
}
.not-submitted {
  font-size: 13px;
}
.submission {
  border: 1px solid var(--eduai-border);
  border-radius: 10px;
  padding: 14px;
  margin-bottom: 12px;
}
.sub-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.score {
  margin-left: auto;
  font-weight: 700;
  color: var(--eduai-primary);
}
.content {
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px 12px;
  margin: 0 0 10px;
  white-space: pre-wrap;
  font-family: inherit;
  font-size: 13px;
}
.graded {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  font-size: 13px;
}
.grade-form {
  display: flex;
  gap: 10px;
  align-items: center;
}
@media (max-width: 900px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
