<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>成绩管理</h2>
        <p>录入平时与期末成绩，总评由后端计算（平时 40% + 期末 60%），确认后发布正式成绩。</p>
      </div>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-select v-model="courseId" placeholder="选择课程" style="width: 280px" filterable @change="load">
          <el-option v-for="c in courses" :key="c.id" :label="c.title" :value="c.id" />
        </el-select>
        <el-button :loading="loading" :disabled="!courseId" @click="load">刷新</el-button>
        <span class="eduai-muted">总评与等级完全由后端计算，前端不重复实现评分规则。</span>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
    <el-empty v-if="!courseId" description="请选择课程" />
    <template v-else>
      <div v-if="data" class="stats">
        <div class="eduai-stat"><span class="label">学生人数</span><span class="value">{{ data.statistics.student_count }}</span></div>
        <div class="eduai-stat"><span class="label">已发布</span><span class="value">{{ data.statistics.published_count }}</span></div>
        <div class="eduai-stat"><span class="label">平均总评</span><span class="value">{{ data.statistics.average ?? '-' }}</span></div>
        <div class="eduai-stat"><span class="label">及格率</span><span class="value">{{ data.statistics.pass_rate === null ? '-' : Math.round(data.statistics.pass_rate * 100) + '%' }}</span></div>
      </div>

      <div class="eduai-card" v-loading="loading">
        <el-table v-if="data" :data="data.items" stripe>
          <el-table-column label="学生" min-width="130">
            <template #default="{ row }"><strong>{{ row.student_name }}</strong></template>
          </el-table-column>
          <el-table-column label="作业均分" width="100">
            <template #default="{ row }">{{ row.assignment_average ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="平时成绩" width="150">
            <template #default="{ row }">
              <el-input-number v-model="row.usual_score" :min="0" :max="100" :precision="1" :disabled="row.published" size="small" controls-position="right" />
            </template>
          </el-table-column>
          <el-table-column label="期末成绩" width="150">
            <template #default="{ row }">
              <el-input-number v-model="row.final_score" :min="0" :max="100" :precision="1" :disabled="row.published" size="small" controls-position="right" />
            </template>
          </el-table-column>
          <el-table-column label="总评（后端）" width="130">
            <template #default="{ row }">
              <strong>{{ row.total_score ?? '待录入' }}</strong>
              <el-tag v-if="row.grade_level" size="small" :type="gradeLevelTagType(row.grade_level)" style="margin-left: 6px">
                {{ row.grade_level_label }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag v-if="row.published" type="success" size="small">已发布</el-tag>
              <el-tag v-else-if="row.id" type="warning" size="small">草稿</el-tag>
              <el-tag v-else type="info" size="small">未录入</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button v-if="!row.published" size="small" :loading="savingId === row.student_id" @click="saveDraft(row)">
                保存草稿
              </el-button>
              <el-button v-if="!row.published" size="small" type="primary" plain :disabled="row.usual_score === null || row.final_score === null" @click="publish(row)">
                发布
              </el-button>
              <span v-else class="eduai-muted small">{{ row.published_at }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { errorMessage } from '@/api/http'
import {
  fetchCourseGrades,
  fetchTeacherCourses,
  publishGrade,
  saveGrade,
} from '@/api/teacher'
import type { CourseGrades, TeacherCourseCard, TeacherGradeItem } from '@/types'
import { gradeLevelTagType } from '@/utils/format'

const courses = ref<TeacherCourseCard[]>([])
const courseId = ref<number | undefined>()
const data = ref<CourseGrades | null>(null)
const loading = ref(false)
const error = ref('')
const savingId = ref<number | null>(null)

async function loadCourses() {
  try {
    const list = await fetchTeacherCourses({ page: 1, page_size: 24 })
    courses.value = list.items
    if (!courseId.value && courses.value.length) {
      courseId.value = courses.value[0].id
      await load()
    }
  } catch {
    courses.value = []
  }
}

async function load() {
  if (!courseId.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchCourseGrades(courseId.value)
  } catch (err) {
    error.value = errorMessage(err, '成绩列表加载失败')
  } finally {
    loading.value = false
  }
}

async function saveDraft(row: TeacherGradeItem) {
  savingId.value = row.student_id
  try {
    await saveGrade({
      student_id: row.student_id,
      course_id: row.course_id,
      usual_score: row.usual_score,
      final_score: row.final_score,
    })
    ElMessage.success('草稿已保存，总评由后端计算')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    savingId.value = null
  }
}

async function publish(row: TeacherGradeItem) {
  try {
    await ElMessageBox.confirm(
      `确认发布 ${row.student_name} 的正式成绩？发布后学生可见且不可修改。`,
      '发布成绩',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await publishGrade({ student_id: row.student_id, course_id: row.course_id })
    ElMessage.success('成绩已发布')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '发布失败'))
  }
}

onMounted(loadCourses)
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.small {
  font-size: 12px;
}
</style>
