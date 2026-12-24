<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>学习计划</h2>
        <p>根据未完成章节、成绩预测风险与每日时间预算自动生成，不新增数据库表。</p>
      </div>
      <div class="eduai-actions">
        <span class="eduai-muted">每日学习时间</span>
        <el-slider v-model="dailyMinutes" :min="10" :max="180" :step="10" style="width: 180px" @change="load" />
        <span class="eduai-tag">{{ dailyMinutes }} 分钟</span>
        <el-button :loading="loading" @click="load">重新生成</el-button>
      </div>
    </div>

    <el-skeleton v-if="loading && !plan" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
      <template v-if="plan">
        <div class="stats">
          <div class="eduai-stat">
            <span class="label">计划任务</span>
            <span class="value">{{ plan.total_tasks }}</span>
          </div>
          <div class="eduai-stat">
            <span class="label">计划总时长</span>
            <span class="value">{{ formatMinutes(plan.total_minutes) }}</span>
          </div>
          <div class="eduai-stat">
            <span class="label">预计完成日期</span>
            <span class="value small-value">{{ plan.expected_finish_date || '-' }}</span>
          </div>
          <div class="eduai-stat">
            <span class="label">成绩风险模型</span>
            <span class="value small-value">{{ plan.model_available ? '已参与排序' : '暂不可用（基础计划）' }}</span>
          </div>
        </div>

        <el-alert v-if="plan.empty" type="success" :title="plan.empty_reason || '计划为空'" show-icon :closable="false" />

        <div class="eduai-card" v-else>
          <div class="eduai-section-title"><span>学习安排</span></div>
          <div v-for="day in grouped" :key="day.date" class="day-block">
            <div class="day-head">
              <strong>{{ day.date }}</strong>
              <span class="eduai-muted">{{ day.tasks.reduce((s, t) => s + t.planned_minutes, 0) }} 分钟</span>
            </div>
            <div v-for="task in day.tasks" :key="task.sequence" class="task">
              <el-tag size="small" effect="plain">{{ task.course_title }}</el-tag>
              <span class="task-title">{{ task.chapter_title }}<small v-if="task.split">（第 {{ task.part }} 部分）</small></span>
              <span class="eduai-muted">{{ task.planned_minutes }} 分钟</span>
              <span class="reason">{{ task.reason }}</span>
            </div>
          </div>
        </div>

        <div v-if="plan.suggestions.length" class="eduai-card">
          <div class="eduai-section-title"><span>拓展建议（不会自动选课）</span></div>
          <div v-for="s in plan.suggestions" :key="s.course_id" class="suggestion">
            <strong>{{ s.title }}</strong>
            <span class="eduai-muted">{{ s.reason }}</span>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchStudyPlan } from '@/api/student'
import { errorMessage } from '@/api/http'
import type { StudyPlan, StudyPlanTask } from '@/types'
import { formatMinutes } from '@/utils/format'

const plan = ref<StudyPlan | null>(null)
const loading = ref(true)
const error = ref('')
const dailyMinutes = ref(60)

const grouped = computed(() => {
  const map = new Map<string, StudyPlanTask[]>()
  for (const task of plan.value?.schedule ?? []) {
    if (!map.has(task.date)) map.set(task.date, [])
    map.get(task.date)!.push(task)
  }
  return [...map.entries()].map(([date, tasks]) => ({ date, tasks }))
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    plan.value = await fetchStudyPlan(dailyMinutes.value)
  } catch (err) {
    error.value = errorMessage(err, '学习计划生成失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.small-value {
  font-size: 16px;
}
.day-block {
  border-left: 3px solid var(--eduai-primary);
  padding: 4px 0 4px 14px;
  margin-bottom: 14px;
}
.day-head {
  display: flex;
  gap: 12px;
  align-items: baseline;
  margin-bottom: 8px;
}
.task {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 0;
  border-bottom: 1px dashed var(--eduai-border);
  font-size: 13px;
  flex-wrap: wrap;
}
.task:last-child {
  border-bottom: none;
}
.task-title {
  font-weight: 500;
}
.task-title small {
  color: var(--eduai-muted);
}
.reason {
  margin-left: auto;
  color: var(--eduai-muted);
  font-size: 12px;
}
.suggestion {
  display: flex;
  gap: 10px;
  padding: 6px 0;
  align-items: baseline;
}
@media (max-width: 900px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
