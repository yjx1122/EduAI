<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>课程管理</h2>
        <p>创建、编辑、发布与归档本人负责的课程。</p>
      </div>
      <el-button type="primary" @click="openCreate">新建课程</el-button>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-input v-model="filters.keyword" placeholder="搜索课程" clearable style="width: 240px" @keyup.enter="reload" />
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px" @change="reload">
          <el-option label="草稿" value="draft" />
          <el-option label="已发布" value="published" />
          <el-option label="已归档" value="archived" />
        </el-select>
        <el-select v-model="filters.category_id" placeholder="全部分类" clearable style="width: 150px" @change="reload">
          <el-option v-for="c in categories" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-tag type="warning" effect="plain">草稿 {{ list?.draft_count ?? 0 }}</el-tag>
        <el-tag type="success" effect="plain">已发布 {{ list?.published_count ?? 0 }}</el-tag>
        <el-tag type="info" effect="plain">已归档 {{ list?.archived_count ?? 0 }}</el-tag>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div v-loading="loading" class="eduai-card">
      <el-empty v-if="!loading && !list?.items.length" description="暂无课程" />
      <el-table v-else :data="list?.items ?? []" stripe>
        <el-table-column label="课程" min-width="220">
          <template #default="{ row }">
            <strong>{{ row.title }}</strong>
            <p class="eduai-muted small">{{ row.subtitle || '暂无副标题' }}</p>
          </template>
        </el-table-column>
        <el-table-column prop="category_name" label="分类" width="110" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="courseStatusTagType(row.status)">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chapter_count" label="章节" width="70" />
        <el-table-column prop="student_count" label="学生" width="70" />
        <el-table-column prop="updated_at" label="更新时间" width="140" />
        <el-table-column label="操作" width="300" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="router.push(`/teacher/courses/${row.id}/chapters`)">章节</el-button>
            <el-button size="small" @click="router.push(`/teacher/courses/${row.id}/students`)">学情</el-button>
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="row.status !== 'published'" size="small" type="success" plain @click="publish(row)">发布</el-button>
            <el-button v-else size="small" type="warning" plain @click="archive(row)">归档</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="list?.total ?? 0"
          layout="prev, pager, next, total"
          background
          hide-on-single-page
          @current-change="load"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑课程' : '新建课程'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="课程名称" required>
          <el-input v-model="form.title" maxlength="128" show-word-limit />
        </el-form-item>
        <el-form-item label="副标题"><el-input v-model="form.subtitle" maxlength="255" /></el-form-item>
        <el-form-item label="课程简介">
          <el-input v-model="form.description" type="textarea" :rows="4" />
        </el-form-item>
        <el-form-item label="分类" required>
          <el-select v-model="form.category_id" placeholder="选择分类" style="width: 100%">
            <el-option v-for="c in categories" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="难度">
          <el-radio-group v-model="form.difficulty">
            <el-radio-button value="beginner">入门</el-radio-button>
            <el-radio-button value="intermediate">进阶</el-radio-button>
            <el-radio-button value="advanced">高级</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="预计学时">
          <el-input-number v-model="form.estimated_hours" :min="0" :max="1000" />
        </el-form-item>
        <el-form-item label="封面">
          <el-select v-model="form.cover" placeholder="选择封面" clearable style="width: 100%">
            <el-option v-for="cover in covers" :key="cover" :label="cover.replace('/assets/covers/', '').replace('.svg', '')" :value="cover" />
          </el-select>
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

import { fetchCategories, fetchCourseDetail } from '@/api/courses'
import { errorMessage } from '@/api/http'
import {
  archiveCourse,
  createCourse,
  fetchTeacherCourses,
  publishCourse,
  updateCourse,
} from '@/api/teacher'
import type { Category, TeacherCourseCard, TeacherCourseList } from '@/types'
import { courseStatusTagType } from '@/utils/format'

const router = useRouter()
const list = ref<TeacherCourseList | null>(null)
const categories = ref<Category[]>([])
const loading = ref(false)
const error = ref('')
const page = ref(1)
const pageSize = 8
const filters = reactive({ keyword: '', status: '', category_id: undefined as number | undefined })

const dialogVisible = ref(false)
const editing = ref<TeacherCourseCard | null>(null)
const saving = ref(false)
const form = reactive({
  title: '',
  subtitle: '',
  description: '',
  category_id: undefined as number | undefined,
  difficulty: 'beginner',
  estimated_hours: 12,
  cover: '',
})

const covers = [
  'python', 'algorithms', 'os', 'database', 'software-engineering', 'network',
  'deep-learning', 'machine-learning', 'vue', 'java', 'data-viz', 'linux',
].map((name) => `/assets/covers/${name}.svg`)

async function load() {
  loading.value = true
  error.value = ''
  try {
    list.value = await fetchTeacherCourses({
      page: page.value,
      page_size: pageSize,
      keyword: filters.keyword || undefined,
      status: filters.status || undefined,
      category_id: filters.category_id,
    })
  } catch (err) {
    error.value = errorMessage(err, '课程列表加载失败')
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openCreate() {
  editing.value = null
  Object.assign(form, {
    title: '', subtitle: '', description: '', category_id: categories.value[0]?.id,
    difficulty: 'beginner', estimated_hours: 12, cover: '',
  })
  dialogVisible.value = true
}

function openEdit(row: TeacherCourseCard) {
  editing.value = row
  Object.assign(form, {
    title: row.title,
    subtitle: row.subtitle ?? '',
    description: '',
    category_id: row.category_id,
    difficulty: row.difficulty,
    estimated_hours: row.estimated_hours,
    cover: row.cover ?? '',
  })
  dialogVisible.value = true
  // 列表接口不返回完整简介，从课程详情补充。
  fetchCourseDetail(row.id)
    .then((detail) => {
      form.description = detail.description ?? ''
    })
    .catch(() => {
      form.description = ''
    })
}

async function save() {
  if (!form.title.trim()) {
    ElMessage.warning('请填写课程名称')
    return
  }
  if (!form.category_id) {
    ElMessage.warning('请选择课程分类')
    return
  }
  saving.value = true
  try {
    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      subtitle: form.subtitle.trim() || null,
      description: form.description.trim() || null,
      category_id: form.category_id,
      difficulty: form.difficulty,
      estimated_hours: form.estimated_hours,
      cover: form.cover || null,
    }
    if (editing.value) {
      const result = await updateCourse(editing.value.id, payload)
      ElMessage.success(result.message)
    } else {
      const result = await createCourse(payload)
      ElMessage.success(result.message)
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function publish(row: TeacherCourseCard) {
  try {
    const result = await publishCourse(row.id)
    ElMessage.success(result.message)
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '发布失败'))
  }
}

async function archive(row: TeacherCourseCard) {
  try {
    const result = await archiveCourse(row.id)
    ElMessage.success(result.message)
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '归档失败'))
  }
}

onMounted(async () => {
  load()
  try {
    categories.value = await fetchCategories()
  } catch {
    categories.value = []
  }
})
</script>

<style scoped>
.small {
  font-size: 12px;
  margin: 2px 0 0;
}
.pager {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}
</style>
