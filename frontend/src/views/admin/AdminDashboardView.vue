<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>管理工作台</h2>
        <p>平台用户、课程与学习数据的整体概况。</p>
      </div>
      <el-button @click="router.push('/admin/system')">系统状态</el-button>
    </div>

    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else>
      <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
      <template v-if="data">
        <div class="stats">
          <div class="eduai-stat"><span class="label">用户总数</span><span class="value">{{ data.stats.user_total }}</span><span class="hint">学生 {{ data.stats.student_count }} · 教师 {{ data.stats.teacher_count }} · 管理员 {{ data.stats.admin_count }}</span></div>
          <div class="eduai-stat"><span class="label">课程总数</span><span class="value">{{ data.stats.course_total }}</span><span class="hint">已发布 {{ data.stats.published_course_count }}</span></div>
          <div class="eduai-stat"><span class="label">选课记录</span><span class="value">{{ data.stats.enrollment_count }}</span></div>
          <div class="eduai-stat"><span class="label">作业 / 学习日志</span><span class="value">{{ data.stats.assignment_count }}<small> / {{ data.stats.learning_log_count }}</small></span></div>
        </div>

        <div class="columns">
          <div class="eduai-card">
            <div class="eduai-section-title"><span>角色分布</span></div>
            <div v-for="item in data.role_distribution" :key="item.role" class="dist-row">
              <span>{{ item.label }}</span>
              <el-progress :percentage="percent(item.count, maxRole)" :stroke-width="8" style="flex: 1" />
              <strong>{{ item.count }}</strong>
            </div>
          </div>

          <div class="eduai-card">
            <div class="eduai-section-title"><span>课程分类分布</span></div>
            <div v-for="item in data.category_distribution" :key="item.name" class="dist-row">
              <span>{{ item.name }}</span>
              <el-progress :percentage="percent(item.count, maxCategory)" :stroke-width="8" style="flex: 1" />
              <strong>{{ item.count }}</strong>
            </div>
          </div>
        </div>

        <div class="eduai-card">
          <div class="eduai-section-title">
            <span>最近注册用户</span>
            <el-button text @click="router.push('/admin/users')">用户管理</el-button>
          </div>
          <el-table :data="data.recent_users" size="small">
            <el-table-column prop="username" label="账号" width="140" />
            <el-table-column prop="real_name" label="姓名" width="140" />
            <el-table-column prop="role" label="角色" width="100" />
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column prop="created_at" label="注册时间" />
          </el-table>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchAdminDashboard } from '@/api/admin'
import { errorMessage } from '@/api/http'
import type { AdminDashboard } from '@/types'

const router = useRouter()
const data = ref<AdminDashboard | null>(null)
const loading = ref(true)
const error = ref('')

const maxRole = computed(() => Math.max(1, ...(data.value?.role_distribution.map((r) => r.count) ?? [1])))
const maxCategory = computed(() => Math.max(1, ...(data.value?.category_distribution.map((r) => r.count) ?? [1])))

function percent(value: number, max: number) {
  return Math.round((value / max) * 100)
}

onMounted(async () => {
  try {
    data.value = await fetchAdminDashboard()
  } catch (err) {
    error.value = errorMessage(err, '管理工作台加载失败')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
.stats small {
  font-size: 14px;
  color: var(--eduai-muted);
}
.columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.dist-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  font-size: 13px;
}
.dist-row > span {
  width: 90px;
  flex-shrink: 0;
}
@media (max-width: 1000px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
  .columns {
    grid-template-columns: 1fr;
  }
}
</style>
