<template>
  <div class="eduai-page">
    <el-page-header content="学生学情" @back="router.push('/teacher/courses')" style="margin-bottom: 16px" />
    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-input v-model="filters.keyword" placeholder="搜索学生姓名/账号" clearable style="width: 220px" @keyup.enter="load" @clear="load" />
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px" @change="load">
          <el-option label="未开始" value="not_started" />
          <el-option label="学习中" value="in_progress" />
          <el-option label="已完成" value="completed" />
        </el-select>
        <el-select v-model="filters.sort" style="width: 130px" @change="load">
          <el-option label="按进度" value="progress" />
          <el-option label="按时长" value="study" />
          <el-option label="按最近学习" value="recent" />
        </el-select>
        <el-button :loading="loading" @click="load">查询</el-button>
        <el-tag effect="plain">学生 {{ students.length }} 人</el-tag>
      </div>
    </div>

    <div class="eduai-card" v-loading="loading">
      <el-table :data="students" stripe>
        <el-table-column label="学生" min-width="160">
          <template #default="{ row }">
            <strong>{{ row.real_name }}</strong>
            <p class="eduai-muted small">@{{ row.username }}</p>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="200">
          <template #default="{ row }">
            <el-progress :percentage="row.progress_percent" :stroke-width="8" />
            <span class="eduai-muted small">{{ row.completed_chapters }}/{{ row.total_chapters }} 章</span>
          </template>
        </el-table-column>
        <el-table-column label="学习时长" width="110">
          <template #default="{ row }">{{ row.study_hours }} 小时</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.learning_status === 'completed' ? 'success' : row.learning_status === 'in_progress' ? 'primary' : 'info'">
              {{ row.learning_status_label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="last_studied_at" label="最近学习" width="150">
          <template #default="{ row }">{{ row.last_studied_at || '暂无' }}</template>
        </el-table-column>
        <el-table-column label="提醒" min-width="160">
          <template #default="{ row }">
            <el-tag v-if="row.reminder" type="warning" size="small" effect="plain">{{ row.reminder }}</el-tag>
            <span v-else class="eduai-muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="详情" width="90">
          <template #default="{ row }">
            <el-button size="small" text type="primary" @click="openDetail(row)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-dialog v-model="detailVisible" title="学生学情详情" width="620px">
        <template v-if="detail">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="姓名">{{ detail.real_name }}</el-descriptions-item>
            <el-descriptions-item label="账号">{{ detail.username }}</el-descriptions-item>
            <el-descriptions-item label="选课时间">{{ detail.enrolled_at }}</el-descriptions-item>
            <el-descriptions-item label="进度">{{ detail.progress_percent }}%（{{ detail.completed_chapters }}/{{ detail.total_chapters }}）</el-descriptions-item>
            <el-descriptions-item label="累计学习">{{ detail.study_hours }} 小时</el-descriptions-item>
            <el-descriptions-item label="最近学习">{{ detail.last_studied_at || '暂无' }}</el-descriptions-item>
          </el-descriptions>
          <h4>已完成章节</h4>
          <div class="tags">
            <el-tag v-for="title in detail.completed_chapter_titles" :key="title" size="small" type="success" effect="plain">
              {{ title }}
            </el-tag>
            <span v-if="!detail.completed_chapter_titles.length" class="eduai-muted">暂无已完成章节</span>
          </div>
          <h4>学习分析（来自分析接口）</h4>
          <div v-if="analyticsRow">
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="总学习">{{ formatMinutes(analyticsRow.total_study_minutes) }}</el-descriptions-item>
              <el-descriptions-item label="近 7 天">{{ formatMinutes(analyticsRow.recent_7d_minutes) }}</el-descriptions-item>
              <el-descriptions-item label="活跃天数">{{ analyticsRow.active_days }}</el-descriptions-item>
              <el-descriptions-item label="作业提交率">{{ analyticsRow.assignment_submission_rate === null ? '暂无作业' : Math.round(analyticsRow.assignment_submission_rate * 100) + '%' }}</el-descriptions-item>
            </el-descriptions>
            <div class="tags" style="margin-top: 10px">
              <el-tag v-for="(r, i) in analyticsRow.reminders" :key="i" type="warning" size="small" effect="plain">{{ r }}</el-tag>
            </div>
          </div>
          <p v-else class="eduai-muted">暂无额外分析数据。</p>
        </template>
      </el-dialog>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/api/http'
import { fetchCourseAnalytics, fetchCourseStudents } from '@/api/teacher'
import type { StudentProgressItem, TeacherCourseAnalytics } from '@/types'
import { formatMinutes } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.id)
const students = ref<StudentProgressItem[]>([])
const analytics = ref<TeacherCourseAnalytics | null>(null)
const loading = ref(false)
const error = ref('')
const filters = reactive({ keyword: '', status: '', sort: 'progress' })

const detailVisible = ref(false)
const detail = ref<StudentProgressItem | null>(null)
const analyticsRow = ref<TeacherCourseAnalytics['students'][number] | null>(null)

function openDetail(row: StudentProgressItem) {
  detail.value = row
  analyticsRow.value = analytics.value?.students.find((s) => s.student_id === row.student_id) ?? null
  detailVisible.value = true
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    students.value = await fetchCourseStudents(courseId, {
      keyword: filters.keyword || undefined,
      status: filters.status || undefined,
      sort: filters.sort,
    })
  } catch (err) {
    error.value = errorMessage(err, '学情加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  load()
  try {
    analytics.value = await fetchCourseAnalytics(courseId)
  } catch {
    analytics.value = null
  }
})
</script>

<style scoped>
.small {
  font-size: 12px;
  margin: 0;
}
.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
</style>
