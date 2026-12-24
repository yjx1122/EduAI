<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>作业管理</h2>
        <p>创建、发布、关闭作业，并查看学生提交与批改情况。</p>
      </div>
      <el-button type="primary" @click="openCreate">新建作业</el-button>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-select v-model="courseFilter" placeholder="全部课程" clearable style="width: 220px" @change="load">
          <el-option v-for="c in courses" :key="c.id" :label="c.title" :value="c.id" />
        </el-select>
        <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 130px" @change="load">
          <el-option label="草稿" value="draft" />
          <el-option label="已发布" value="published" />
          <el-option label="已关闭" value="closed" />
        </el-select>
        <el-button :loading="loading" @click="load">刷新</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div v-loading="loading" class="eduai-card">
      <el-empty v-if="!loading && assignments.length === 0" description="暂无作业" />
      <el-table v-else :data="assignments" stripe>
        <el-table-column label="作业" min-width="200">
          <template #default="{ row }">
            <strong>{{ row.title }}</strong>
            <p class="eduai-muted small">{{ row.course_title }}</p>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="courseStatusTagType(row.status)">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="deadline" label="截止时间" width="170" />
        <el-table-column label="提交/批改" width="110">
          <template #default="{ row }">{{ row.submission_count }} / {{ row.graded_count }}</template>
        </el-table-column>
        <el-table-column label="操作" width="290" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" plain @click="router.push(`/teacher/assignments/${row.id}`)">
              提交与批改
            </el-button>
            <el-button v-if="row.status === 'draft'" size="small" type="success" plain @click="publish(row)">发布</el-button>
            <el-button v-if="row.status === 'published'" size="small" type="warning" plain @click="close(row)">关闭</el-button>
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑作业' : '新建作业'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="所属课程" required>
          <el-select v-model="form.course_id" style="width: 100%" :disabled="!!editing">
            <el-option v-for="c in courses" :key="c.id" :label="c.title" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="作业标题" required>
          <el-input v-model="form.title" maxlength="128" show-word-limit />
        </el-form-item>
        <el-form-item label="作业说明">
          <el-input v-model="form.description" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item label="满分">
          <el-input-number v-model="form.total_score" :min="1" :max="1000" />
        </el-form-item>
        <el-form-item label="截止时间" required>
          <el-date-picker v-model="form.deadline" type="datetime" style="width: 100%" placeholder="选择截止时间" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errorMessage } from '@/api/http'
import {
  closeAssignment,
  createAssignment,
  fetchTeacherAssignments,
  fetchTeacherCourses,
  publishAssignment,
  updateAssignment,
} from '@/api/teacher'
import type { TeacherAssignment, TeacherCourseCard } from '@/types'
import { courseStatusTagType } from '@/utils/format'

const router = useRouter()
const assignments = ref<TeacherAssignment[]>([])
const courses = ref<TeacherCourseCard[]>([])
const loading = ref(false)
const error = ref('')
const courseFilter = ref<number | undefined>()
const statusFilter = ref<string | undefined>()

const dialogVisible = ref(false)
const editing = ref<TeacherAssignment | null>(null)
const saving = ref(false)
const form = reactive({
  course_id: undefined as number | undefined,
  title: '',
  description: '',
  total_score: 100,
  deadline: null as Date | null,
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    assignments.value = await fetchTeacherAssignments({
      course_id: courseFilter.value,
      status: statusFilter.value,
    })
  } catch (err) {
    error.value = errorMessage(err, '作业列表加载失败')
  } finally {
    loading.value = false
  }
}

async function loadCourses() {
  try {
    const data = await fetchTeacherCourses({ page: 1, page_size: 24 })
    courses.value = data.items
  } catch {
    courses.value = []
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, {
    course_id: courses.value[0]?.id,
    title: '',
    description: '',
    total_score: 100,
    deadline: null,
  })
  dialogVisible.value = true
}

function openEdit(row: TeacherAssignment) {
  editing.value = row
  Object.assign(form, {
    course_id: row.course_id,
    title: row.title,
    description: row.description ?? '',
    total_score: row.total_score,
    deadline: new Date(row.deadline.replace(' ', 'T')),
  })
  dialogVisible.value = true
}

function toLocalIso(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

async function save() {
  if (!form.course_id || !form.title.trim() || !form.deadline) {
    ElMessage.warning('请填写课程、标题和截止时间')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateAssignment(editing.value.id, {
        title: form.title.trim(),
        description: form.description.trim() || null,
        total_score: form.total_score,
        deadline: toLocalIso(form.deadline),
      })
      ElMessage.success('作业已更新')
    } else {
      await createAssignment({
        course_id: form.course_id,
        title: form.title.trim(),
        description: form.description.trim() || undefined,
        total_score: form.total_score,
        deadline: toLocalIso(form.deadline),
      })
      ElMessage.success('作业已创建（草稿）')
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function publish(row: TeacherAssignment) {
  try {
    await publishAssignment(row.id)
    ElMessage.success('作业已发布')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '发布失败'))
  }
}

async function close(row: TeacherAssignment) {
  try {
    await closeAssignment(row.id)
    ElMessage.success('作业已关闭')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '关闭失败'))
  }
}

onMounted(() => {
  load()
  loadCourses()
})
</script>

<style scoped>
.small {
  font-size: 12px;
  margin: 2px 0 0;
}
</style>
