<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>学习分析</h2>
        <p>学习时长趋势、课程完成进度与活跃情况，统计口径与模型特征一致。</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-skeleton v-if="loading && !data" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
      <template v-if="data">
        <div class="stats">
          <div class="eduai-stat">
            <span class="label">在学课程</span>
            <span class="value">{{ data.course_count }}</span>
          </div>
          <div class="eduai-stat">
            <span class="label">累计有效学习</span>
            <span class="value">{{ formatMinutes(data.total_study_minutes) }}</span>
          </div>
          <div class="eduai-stat">
            <span class="label">近 7 天学习</span>
            <span class="value">{{ formatMinutes(data.recent_7d_minutes) }}</span>
          </div>
        </div>

        <div class="eduai-card">
          <div class="eduai-section-title"><span>近 30 天学习时长趋势（分钟）</span></div>
          <div ref="trendEl" class="chart" />
        </div>

        <div class="eduai-card">
          <div class="eduai-section-title"><span>分课程概览</span></div>
          <el-empty v-if="!data.courses.length" description="暂无选课记录" :image-size="70" />
          <div v-for="course in data.courses" :key="course.course_id" class="course-block">
            <div class="course-head">
              <strong>{{ course.course_title }}</strong>
              <span class="eduai-muted">
                累计 {{ formatMinutes(course.total_study_minutes) }} · 近 7 天 {{ formatMinutes(course.recent_7d_minutes) }} ·
                活跃 {{ course.active_days }} 天
              </span>
            </div>
            <div class="bars">
              <div class="bar-item">
                <span>章节完成</span>
                <el-progress :percentage="Math.round(course.chapter_completion_rate * 100)" :stroke-width="8" />
                <small>{{ course.completed_chapters }}/{{ course.chapter_count }}</small>
              </div>
              <div class="bar-item">
                <span>作业提交</span>
                <el-progress
                  :percentage="Math.round((course.assignment_submission_rate ?? 0) * 100)"
                  :stroke-width="8"
                  :status="course.assignment_submission_rate === null ? 'warning' : undefined"
                />
                <small>{{ course.submitted_assignments }}/{{ course.assignment_count }}</small>
              </div>
              <div class="bar-item">
                <span>作业均分</span>
                <strong>{{ course.graded_assignment_average === null ? '暂无' : Math.round(course.graded_assignment_average * 100) + ' 分' }}</strong>
              </div>
            </div>
            <div v-if="course.reminders.length" class="reminders">
              <el-tag v-for="(reminder, i) of course.reminders" :key="i" type="warning" size="small" effect="plain">
                {{ reminder }}
              </el-tag>
            </div>
            <p class="eduai-muted small">最近学习：{{ course.last_studied_at || '暂无记录' }}</p>
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

import { fetchStudentAnalytics } from '@/api/student'
import { errorMessage } from '@/api/http'
import type { StudentAnalytics } from '@/types'
import { formatMinutes } from '@/utils/format'

const data = ref<StudentAnalytics | null>(null)
const loading = ref(true)
const error = ref('')
const trendEl = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function renderChart() {
  if (!trendEl.value || !data.value) return
  if (!chart) chart = echarts.init(trendEl.value)
  chart.setOption({
    grid: { left: 40, right: 16, top: 20, bottom: 30 },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: data.value.last_30d_trend.map((p) => p.date.slice(5)),
      axisLabel: { interval: 4 },
    },
    yAxis: { type: 'value', name: '分钟' },
    series: [
      {
        type: 'line',
        smooth: true,
        symbol: 'none',
        areaStyle: { opacity: 0.15 },
        itemStyle: { color: '#2563eb' },
        data: data.value.last_30d_trend.map((p) => p.minutes),
      },
    ],
  })
}

function onResize() {
  chart?.resize()
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchStudentAnalytics()
    await nextTick()
    renderChart()
  } catch (err) {
    error.value = errorMessage(err, '学习分析加载失败')
  } finally {
    loading.value = false
  }
}

watch(data, () => nextTick(renderChart))
onMounted(() => {
  load()
  window.addEventListener('resize', onResize)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.chart {
  height: 260px;
  width: 100%;
}
.course-block {
  padding: 14px 0;
  border-bottom: 1px solid var(--eduai-border);
}
.course-block:last-child {
  border-bottom: none;
}
.course-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.bars {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
  font-size: 12px;
}
.bar-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.reminders {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
}
.small {
  font-size: 12px;
  margin: 8px 0 0;
}
@media (max-width: 900px) {
  .stats,
  .bars {
    grid-template-columns: 1fr;
  }
}
</style>
