<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>我的作业</h2>
        <p>查看已选课程作业、提交或重新提交，并查看教师批改结果。</p>
      </div>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-select v-model="courseId" placeholder="选择课程" style="width: 280px" filterable @change="load">
          <el-option v-for="course in courses" :key="course.course_id" :label="course.title" :value="course.course_id" />
        </el-select>
        <el-button :loading="loading" :disabled="!courseId" @click="load">刷新</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
    <el-empty v-if="!courseId" description="请先选择课程" />
    <el-skeleton v-else-if="loading" :rows="5" animated />
    <el-empty v-else-if="assignments.length === 0" description="该课程暂无已发布作业" />
    <div v-else class="eduai-card">
      <el-collapse v-model="expanded">
        <el-collapse-item v-for="item in assignments" :key="item.id" :name="item.id">
          <template #title>
            <div class="assignment-title">
              <strong>{{ item.title }}</strong>
              <el-tag size="small" :type="item.status === 'closed' ? 'info' : item.is_overdue ? 'danger' : 'success'">
                {{ item.status === 'closed' ? '已关闭' : item.is_overdue ? '已逾期' : '进行中' }}
              </el-tag>
              <el-tag v-if="item.my_submission" size="small" effect="plain" :type="submissionTag(item.my_submission.status)">
                {{ item.my_submission.status_label }}{{ item.my_submission.score !== null ? ` · ${item.my_submission.score} 分` : '' }}
              </el-tag>
              <el-tag v-else size="small" type="warning" effect="plain">未提交</el-tag>
              <span class="eduai-muted deadline">截止 {{ item.deadline }} · 满分 {{ item.total_score }}</span>
            </div>
          </template>

          <div class="detail">
            <div v-if="item.description" class="description markdown-body" v-html="renderMarkdown(item.description)" />
            <p v-else class="eduai-muted">暂无作业说明。</p>

            <div v-if="item.my_submission" class="existing">
              <h4>我的提交</h4>
              <p class="content-box">{{ item.my_submission.content }}</p>
              <p class="eduai-muted small">
                提交时间：{{ item.my_submission.submitted_at }}
                <template v-if="item.my_submission.is_late">（迟交）</template>
              </p>
              <div v-if="item.my_submission.status === 'graded'" class="graded">
                <el-descriptions :column="2" border size="small">
                  <el-descriptions-item label="得分">{{ item.my_submission.score }} / {{ item.total_score }}</el-descriptions-item>
                  <el-descriptions-item label="批改时间">{{ item.my_submission.graded_at || '-' }}</el-descriptions-item>
                  <el-descriptions-item label="教师评语" :span="2">{{ item.my_submission.feedback || '无' }}</el-descriptions-item>
                </el-descriptions>
              </div>
            </div>

            <div v-if="canSubmit(item)" class="editor">
              <h4>{{ item.my_submission ? '重新提交' : '提交作业' }}</h4>
              <el-input v-model="drafts[item.id]" type="textarea" :rows="5" maxlength="5000" show-word-limit placeholder="请输入作业内容" />
              <div class="editor-actions">
                <el-button
                  type="primary"
                  :loading="submittingId === item.id"
                  :disabled="!(drafts[item.id] || '').trim()"
                  @click="submit(item)"
                >
                  提交
                </el-button>
                <span class="eduai-muted small">截止后提交将标记为迟交；作业关闭后不可提交。</span>
              </div>
            </div>
            <el-alert
              v-else-if="item.my_submission?.status === 'graded'"
              type="info"
              title="作业已批改，不能再次修改提交。"
              :closable="false"
              show-icon
            />
            <el-alert v-else-if="item.status === 'closed'" type="warning" title="作业已关闭，不能提交。" :closable="false" show-icon />
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { errorMessage } from '@/api/http'
import { fetchCourseAssignments, fetchMyCourses, submitAssignment } from '@/api/student'
import type { MyCourseItem, StudentAssignment } from '@/types'
import { renderMarkdown } from '@/utils/markdown'

const courses = ref<MyCourseItem[]>([])
const courseId = ref<number | null>(null)
const assignments = ref<StudentAssignment[]>([])
const loading = ref(false)
const error = ref('')
const submittingId = ref<number | null>(null)
const expanded = ref<number[]>([])
const drafts = reactive<Record<number, string>>({})

function submissionTag(status: string): 'success' | 'warning' | 'info' {
  if (status === 'graded') return 'success'
  if (status === 'late') return 'warning'
  return 'info'
}

function canSubmit(item: StudentAssignment): boolean {
  if (item.status === 'closed') return false
  if (item.my_submission?.status === 'graded') return false
  return true
}

async function load() {
  if (!courseId.value) return
  loading.value = true
  error.value = ''
  try {
    assignments.value = await fetchCourseAssignments(courseId.value)
    for (const item of assignments.value) {
      if (drafts[item.id] === undefined) drafts[item.id] = item.my_submission?.content ?? ''
    }
  } catch (err) {
    error.value = errorMessage(err, '作业列表加载失败')
  } finally {
    loading.value = false
  }
}

async function submit(item: StudentAssignment) {
  submittingId.value = item.id
  try {
    const result = await submitAssignment(item.id, drafts[item.id])
    ElMessage.success(result.is_late ? '已提交（迟交）' : '提交成功')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '提交失败'))
  } finally {
    submittingId.value = null
  }
}

onMounted(async () => {
  try {
    const data = await fetchMyCourses()
    courses.value = data.items.filter((item) => item.enrollment_status !== 'dropped')
    if (courses.value.length) {
      courseId.value = courses.value[0].course_id
      await load()
    }
  } catch (err) {
    error.value = errorMessage(err, '课程列表加载失败')
  }
})
</script>

<style scoped>
.assignment-title {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding-right: 16px;
}
.deadline {
  font-size: 12px;
  margin-left: auto;
}
.detail {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.description {
  background: #f8fafc;
  border: 1px solid var(--eduai-border);
  border-radius: 8px;
  padding: 12px 16px;
}
.content-box {
  background: #f8fafc;
  border-radius: 8px;
  padding: 12px;
  white-space: pre-wrap;
}
.small {
  font-size: 12px;
}
.editor h4,
.existing h4 {
  margin: 0 0 8px;
}
.editor-actions {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 10px;
}
</style>
