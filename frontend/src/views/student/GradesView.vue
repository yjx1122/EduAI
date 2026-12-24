<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>我的成绩</h2>
        <p>只展示教师已发布的正式成绩，与 AI 预测结果完全区分。</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
    <el-skeleton v-if="loading" :rows="4" animated />
    <el-empty v-else-if="grades.length === 0" description="暂无已发布的正式成绩" />
    <template v-else>
      <div class="summary">
        <div class="eduai-stat">
          <span class="label">已公布课程</span>
          <span class="value">{{ grades.length }}</span>
        </div>
        <div class="eduai-stat">
          <span class="label">平均总评</span>
          <span class="value">{{ average ?? '-' }}</span>
        </div>
        <div class="eduai-stat">
          <span class="label">最高总评</span>
          <span class="value">{{ highest ?? '-' }}</span>
        </div>
      </div>
      <div class="eduai-card">
        <el-table :data="grades" stripe>
          <el-table-column prop="course_title" label="课程" min-width="180" />
          <el-table-column label="平时" width="90">
            <template #default="{ row }">{{ row.usual_score ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="期末" width="90">
            <template #default="{ row }">{{ row.final_score ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="总评" width="100">
            <template #default="{ row }"><strong>{{ row.total_score ?? '-' }}</strong></template>
          </el-table-column>
          <el-table-column label="等级" width="100">
            <template #default="{ row }">
              <el-tag v-if="row.grade_level" :type="gradeLevelTagType(row.grade_level)" size="small">
                {{ row.grade_level_label }}
              </el-tag>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column prop="published_at" label="公布时间" width="150" />
        </el-table>
        <p class="eduai-muted small">总评成绩由后端按平时 40% + 期末 60% 计算并四舍五入，本页面不做重新计算。</p>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchMyGrades } from '@/api/student'
import { errorMessage } from '@/api/http'
import type { MyGrade } from '@/types'
import { gradeLevelTagType } from '@/utils/format'

const grades = ref<MyGrade[]>([])
const loading = ref(true)
const error = ref('')

const totals = computed(() => grades.value.map((g) => g.total_score).filter((v): v is number => v !== null))
const average = computed(() => (totals.value.length ? (totals.value.reduce((a, b) => a + b, 0) / totals.value.length).toFixed(2) : null))
const highest = computed(() => (totals.value.length ? Math.max(...totals.value).toFixed(2) : null))

async function load() {
  loading.value = true
  error.value = ''
  try {
    grades.value = await fetchMyGrades()
  } catch (err) {
    error.value = errorMessage(err, '成绩加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.summary {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.small {
  font-size: 12px;
  margin: 12px 0 0;
}
</style>
