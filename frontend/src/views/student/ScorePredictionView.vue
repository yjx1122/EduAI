<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>AI 学习成绩预测</h2>
        <p>基于阶段性学习行为预测成绩等级，结果仅供学习参考，不代表正式成绩。</p>
      </div>
    </div>

    <div class="eduai-card">
      <div class="picker">
        <el-select v-model="courseId" placeholder="选择已选课程" style="width: 340px" filterable>
          <el-option v-for="course in courses" :key="course.course_id" :label="course.title" :value="course.course_id" />
        </el-select>
        <el-button type="primary" :disabled="!courseId" :loading="loading" @click="predict">开始预测</el-button>
        <el-tag v-if="formalGrade" type="success" effect="plain">
          该课程正式成绩已公布（{{ formalGrade.total_score }} 分），预测已停止
        </el-tag>
      </div>
      <p class="eduai-muted tip">需要至少 10 条有效学习行为和已完成的章节，数据不足时不会给出虚假等级。</p>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <el-skeleton v-if="loading" :rows="6" animated />
    <div v-else-if="result" class="eduai-card">
      <h3 style="margin-top: 0">{{ result.course_title }}</h3>

      <el-alert
        v-if="result.level === null"
        type="info"
        :closable="false"
        show-icon
        :title="REASON_LABELS[result.reason || ''] || result.reason || '暂无预测结果'"
      />
      <template v-else>
        <div class="level-row">
          <div class="level-badge">{{ result.level_label }}</div>
          <div>
            <p class="eduai-muted" style="margin: 0">模型置信度（非真实准确率）</p>
            <strong class="confidence">{{ ((result.confidence || 0) * 100).toFixed(1) }}%</strong>
          </div>
        </div>
        <el-divider />
        <div class="two-col">
          <div>
            <h4>四类预测概率</h4>
            <div v-for="(probability, label) in result.probabilities" :key="label" class="prob-row">
              <span class="prob-label">{{ label }}</span>
              <el-progress :percentage="Math.round(probability * 100)" :stroke-width="10" style="flex: 1" />
            </div>
          </div>
          <div>
            <h4>学习建议</h4>
            <ul class="advice">
              <li v-for="(advice, index) in result.advice" :key="index">{{ advice }}</li>
            </ul>
          </div>
        </div>
      </template>

      <template v-if="result.features">
        <h4>六维学习行为特征</h4>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item v-for="(value, key) in result.features" :key="key" :label="FEATURE_LABELS[key] || key">
            {{ value === null ? '暂无数据' : Number(value).toFixed(4).replace(/\.?0+$/, '') }}
          </el-descriptions-item>
        </el-descriptions>
      </template>
      <p class="eduai-muted footer">
        模型版本：{{ result.model_version || '-' }} · 生成时间：{{ result.generated_at }}
      </p>
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="成绩预测结果仅供学习参考，不代表正式成绩。"
        style="margin-top: 12px"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchMyCourses, fetchMyGrades, fetchScorePrediction } from '@/api/student'
import { errorMessage } from '@/api/http'
import type { MyCourseItem, MyGrade, PredictionData } from '@/types'

const courses = ref<MyCourseItem[]>([])
const grades = ref<MyGrade[]>([])
const courseId = ref<number | null>(null)
const loading = ref(false)
const error = ref('')
const result = ref<PredictionData | null>(null)

const FEATURE_LABELS: Record<string, string> = {
  total_effective_minutes: '累计有效学习（分钟）',
  recent_7d_minutes: '近 7 天有效学习（分钟）',
  completed_chapter_ratio: '章节完成率',
  active_days_14d: '近 14 天活跃天数',
  assignment_submission_rate: '作业提交率',
  graded_assignment_mean_score: '已批改作业均分',
}

const REASON_LABELS: Record<string, string> = {
  insufficient_data: '学习记录不足：需要至少 10 条有效学习行为并已完成部分章节。',
  model_unavailable: '成绩预测模型暂不可用。',
  infer_error: '预测过程出现异常，请稍后重试。',
  official_grade_published: '该课程正式成绩已公布，请前往成绩页面查看。',
}

const formalGrade = computed(() => grades.value.find((grade) => grade.course_id === courseId.value) ?? null)

async function loadCourses() {
  try {
    const data = await fetchMyCourses()
    courses.value = data.items.filter((item) => item.enrollment_status !== 'dropped')
  } catch {
    courses.value = []
  }
  try {
    grades.value = await fetchMyGrades()
  } catch {
    grades.value = []
  }
}

async function predict() {
  if (!courseId.value) return
  loading.value = true
  error.value = ''
  try {
    result.value = await fetchScorePrediction(courseId.value)
  } catch (err) {
    error.value = errorMessage(err, '预测失败')
    result.value = null
  } finally {
    loading.value = false
  }
}

onMounted(loadCourses)
</script>

<style scoped>
.picker {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}
.tip {
  margin: 10px 0 0;
  font-size: 12px;
}
.level-row {
  display: flex;
  align-items: center;
  gap: 20px;
  margin: 16px 0;
}
.level-badge {
  font-size: 30px;
  font-weight: 700;
  color: var(--eduai-primary);
  background: var(--eduai-primary-soft);
  border-radius: 12px;
  padding: 10px 28px;
}
.confidence {
  font-size: 24px;
}
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
}
.prob-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 6px 0;
}
.prob-label {
  width: 40px;
}
.advice {
  margin: 0;
  padding-left: 18px;
  color: #374151;
  line-height: 2;
}
.footer {
  font-size: 12px;
  margin-top: 16px;
}
@media (max-width: 900px) {
  .two-col {
    grid-template-columns: 1fr;
  }
}
</style>
