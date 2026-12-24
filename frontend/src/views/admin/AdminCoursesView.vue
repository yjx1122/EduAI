<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>课程管理</h2>
        <p>查看全平台课程，执行发布与归档操作。</p>
      </div>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-input v-model="filters.keyword" placeholder="搜索课程" clearable style="width: 220px" @keyup.enter="reload" @clear="reload" />
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px" @change="reload">
          <el-option label="草稿" value="draft" />
          <el-option label="已发布" value="published" />
          <el-option label="已归档" value="archived" />
        </el-select>
        <el-select v-model="filters.category_id" placeholder="全部分类" clearable style="width: 150px" @change="reload">
          <el-option v-for="c in categories" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-button :loading="loading" @click="reload">查询</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div class="eduai-card" v-loading="loading">
      <el-table v-if="list" :data="list.items" stripe>
        <el-table-column label="课程" min-width="200">
          <template #default="{ row }">
            <strong>{{ row.title }}</strong>
          </template>
        </el-table-column>
        <el-table-column prop="category_name" label="分类" width="110" />
        <el-table-column prop="teacher_name" label="教师" width="110" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="courseStatusTagType(row.status)">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chapter_count" label="章节" width="70" />
        <el-table-column prop="student_count" label="学生" width="70" />
        <el-table-column prop="updated_at" label="更新时间" width="140" />
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.status !== 'published'" size="small" type="success" plain @click="publish(row)">
              {{ row.status === 'archived' ? '重新发布' : '发布' }}
            </el-button>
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
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { adminArchiveCourse, adminPublishCourse, fetchAdminCourses } from '@/api/admin'
import { fetchCategories } from '@/api/courses'
import { errorMessage } from '@/api/http'
import type { AdminCourseItem, AdminCourseList, Category } from '@/types'
import { courseStatusTagType } from '@/utils/format'

const list = ref<AdminCourseList | null>(null)
const categories = ref<Category[]>([])
const loading = ref(false)
const error = ref('')
const page = ref(1)
const pageSize = 10
const filters = reactive({ keyword: '', status: '', category_id: undefined as number | undefined })

async function load() {
  loading.value = true
  error.value = ''
  try {
    list.value = await fetchAdminCourses({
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

async function publish(row: AdminCourseItem) {
  try {
    await adminPublishCourse(row.id)
    ElMessage.success('课程已发布')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '发布失败'))
  }
}

async function archive(row: AdminCourseItem) {
  try {
    await adminArchiveCourse(row.id)
    ElMessage.success('课程已归档')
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
.pager {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}
</style>
