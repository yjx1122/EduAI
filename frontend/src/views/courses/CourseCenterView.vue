<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>课程中心</h2>
        <p>浏览平台公开课程，支持搜索、分类与难度筛选。</p>
      </div>
    </div>

    <div class="eduai-card toolbar-card">
      <div class="eduai-toolbar">
        <el-input v-model="filters.keyword" placeholder="搜索课程名称或简介" clearable style="width: 260px" @keyup.enter="search" @clear="search">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="filters.category_id" placeholder="全部分类" clearable style="width: 150px" @change="search">
          <el-option v-for="c in categories" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-select v-model="filters.difficulty" placeholder="全部难度" clearable style="width: 130px" @change="search">
          <el-option label="入门" value="beginner" />
          <el-option label="进阶" value="intermediate" />
          <el-option label="高级" value="advanced" />
        </el-select>
        <el-radio-group v-model="filters.sort" @change="search">
          <el-radio-button value="comprehensive">综合</el-radio-button>
          <el-radio-button value="popular">热门</el-radio-button>
          <el-radio-button value="latest">最新</el-radio-button>
        </el-radio-group>
        <el-button type="primary" @click="search">搜索</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div v-loading="loading" class="course-grid">
      <div v-for="course in courses" :key="course.id" class="course-card" @click="router.push(`/courses/${course.id}`)">
        <div class="cover">
          <img v-if="course.cover" :src="course.cover" :alt="course.title" />
          <div v-else class="cover-fallback">{{ course.title.slice(0, 1) }}</div>
          <span class="diff">{{ course.difficulty_label }}</span>
        </div>
        <div class="body">
          <h3>{{ course.title }}</h3>
          <p class="eduai-muted subtitle">{{ course.subtitle || '暂无课程简介' }}</p>
          <div class="meta">
            <span class="eduai-tag">{{ course.category_name }}</span>
            <span class="eduai-muted">{{ course.teacher_name }}</span>
          </div>
          <div class="footer">
            <span class="eduai-muted">{{ course.chapter_count }} 章 · {{ course.student_count }} 人选课</span>
            <el-tag v-if="course.is_enrolled" size="small" type="success">已选课</el-tag>
          </div>
        </div>
      </div>
    </div>
    <el-empty v-if="!loading && courses.length === 0" description="没有找到符合条件的课程" />

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next, total"
        background
        hide-on-single-page
        @current-change="load"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Search } from 'lucide-vue-next'

import { fetchCategories, fetchCourses } from '@/api/courses'
import { errorMessage } from '@/api/http'
import type { Category, CourseCard } from '@/types'

const router = useRouter()
const categories = ref<Category[]>([])
const courses = ref<CourseCard[]>([])
const loading = ref(false)
const error = ref('')
const page = ref(1)
const pageSize = 9
const total = ref(0)
const filters = reactive({ keyword: '', category_id: undefined as number | undefined, difficulty: '', sort: 'comprehensive' })

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await fetchCourses({
      page: page.value,
      page_size: pageSize,
      keyword: filters.keyword || undefined,
      category_id: filters.category_id,
      difficulty: filters.difficulty || undefined,
      sort: filters.sort,
    })
    courses.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = errorMessage(err, '课程列表加载失败')
  } finally {
    loading.value = false
  }
}

function search() {
  page.value = 1
  load()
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
.toolbar-card {
  padding: 14px 16px;
}
.course-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  min-height: 120px;
}
.course-card {
  background: var(--eduai-card);
  border: 1px solid var(--eduai-border);
  border-radius: var(--eduai-radius);
  overflow: hidden;
  cursor: pointer;
  transition: transform 0.15s, box-shadow 0.15s;
  display: flex;
  flex-direction: column;
}
.course-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
}
.cover {
  position: relative;
  height: 130px;
  background: #eef2ff;
}
.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.cover-fallback {
  height: 100%;
  display: grid;
  place-items: center;
  font-size: 40px;
  color: var(--eduai-primary);
  background: linear-gradient(135deg, #e0e7ff, #f8fafc);
}
.diff {
  position: absolute;
  top: 10px;
  right: 10px;
  background: rgba(17, 24, 39, 0.72);
  color: #fff;
  font-size: 12px;
  border-radius: 999px;
  padding: 1px 10px;
}
.body {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}
.body h3 {
  margin: 0;
  font-size: 15px;
}
.subtitle {
  margin: 0;
  font-size: 12px;
  min-height: 34px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}
.footer {
  margin-top: auto;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}
.pager {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}
@media (max-width: 1000px) {
  .course-grid {
    grid-template-columns: 1fr;
  }
}
</style>
