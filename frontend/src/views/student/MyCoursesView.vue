<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>我的课程</h2>
        <p>已选课程的学习进度、时长与状态。</p>
      </div>
      <el-button @click="router.push('/courses')">浏览课程中心</el-button>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
      <div v-if="data" class="summary">
        <div class="eduai-stat">
          <span class="label">全部课程</span>
          <span class="value">{{ data.summary.total }}</span>
        </div>
        <div class="eduai-stat">
          <span class="label">学习中</span>
          <span class="value">{{ data.summary.learning }}</span>
        </div>
        <div class="eduai-stat">
          <span class="label">已完成</span>
          <span class="value">{{ data.summary.completed }}</span>
        </div>
        <div class="eduai-stat">
          <span class="label">累计学习</span>
          <span class="value">{{ data.summary.total_study_hours }}<small> 小时</small></span>
        </div>
      </div>

      <div class="eduai-card">
        <div class="eduai-toolbar" style="margin-bottom: 12px">
          <el-radio-group v-model="tab">
            <el-radio-button value="all">全部</el-radio-button>
            <el-radio-button value="learning">学习中</el-radio-button>
            <el-radio-button value="completed">已完成</el-radio-button>
            <el-radio-button value="history">历史</el-radio-button>
          </el-radio-group>
          <el-input v-model="keyword" placeholder="搜索课程" clearable style="width: 220px">
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
        </div>

        <el-empty v-if="filtered.length === 0" description="暂无课程" />
        <div v-for="item in filtered" :key="item.course_id" class="course-row">
          <div class="row-main">
            <div class="row-title">
              <strong>{{ item.title }}</strong>
              <el-tag size="small" :type="statusType(item.learning_status)">{{ statusLabel(item.learning_status) }}</el-tag>
              <el-tag v-if="item.enrollment_status === 'dropped'" size="small" type="info">已退课</el-tag>
            </div>
            <span class="eduai-muted">{{ item.category_name }} · {{ item.teacher_name }} · {{ item.difficulty_label }}</span>
            <el-progress :percentage="item.progress_percent" :stroke-width="6" />
            <span class="eduai-muted small">
              {{ item.completed_chapters }}/{{ item.total_chapters }} 章 · 学习 {{ item.study_hours }} 小时 ·
              {{ item.last_studied_at ? `最近 ${item.last_studied_at}` : '尚未学习' }}
            </span>
          </div>
          <div class="row-side">
            <el-button
              v-if="item.enrollment_status !== 'dropped'"
              type="primary"
              plain
              size="small"
              @click="continueLearning(item)"
            >
              继续学习
            </el-button>
            <el-popconfirm
              v-if="item.enrollment_status !== 'dropped' && item.can_drop"
              title="确定要退课吗？"
              @confirm="drop(item)"
            >
              <template #reference><el-button size="small">退课</el-button></template>
            </el-popconfirm>
            <el-tooltip v-else-if="item.enrollment_status !== 'dropped'" :content="item.drop_block_reason || '暂不可退课'">
              <span><el-button size="small" disabled>退课</el-button></span>
            </el-tooltip>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search } from 'lucide-vue-next'

import { dropCourse } from '@/api/courses'
import { errorMessage } from '@/api/http'
import { fetchMyCourses } from '@/api/student'
import type { MyCourseItem, MyCoursesData } from '@/types'

const router = useRouter()
const data = ref<MyCoursesData | null>(null)
const loading = ref(true)
const error = ref('')
const tab = ref('all')
const keyword = ref('')

const filtered = computed(() => {
  const items = data.value?.items ?? []
  const byTab = items.filter((item) => {
    if (tab.value === 'history') return item.enrollment_status === 'dropped'
    if (item.enrollment_status === 'dropped') return tab.value === 'all'
    if (tab.value === 'learning') return item.learning_status !== 'completed'
    if (tab.value === 'completed') return item.learning_status === 'completed'
    return true
  })
  const kw = keyword.value.trim()
  return kw ? byTab.filter((item) => item.title.includes(kw)) : byTab
})

function statusLabel(status: string) {
  return { not_started: '未开始', in_progress: '学习中', completed: '已完成', dropped: '已退课' }[status] ?? status
}

function statusType(status: string): 'success' | 'warning' | 'info' | 'primary' {
  if (status === 'completed') return 'success'
  if (status === 'in_progress') return 'primary'
  if (status === 'dropped') return 'info'
  return 'warning'
}

function continueLearning(item: MyCourseItem) {
  if (item.next_chapter_id) {
    router.push(`/student/learn/${item.course_id}/${item.next_chapter_id}`)
  } else {
    router.push(`/courses/${item.course_id}`)
  }
}

async function drop(item: MyCourseItem) {
  try {
    await dropCourse(item.course_id)
    ElMessage.success('已退课')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '退课失败'))
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchMyCourses()
  } catch (err) {
    error.value = errorMessage(err, '我的课程加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.summary small {
  color: var(--eduai-muted);
  font-size: 13px;
  font-weight: 500;
}
.course-row {
  display: flex;
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--eduai-border);
  align-items: center;
}
.course-row:last-child {
  border-bottom: none;
}
.row-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.row-title {
  display: flex;
  align-items: center;
  gap: 8px;
}
.small {
  font-size: 12px;
}
.row-side {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: flex-end;
}
@media (max-width: 900px) {
  .summary {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
