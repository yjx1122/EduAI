<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>智能课程推荐</h2>
        <p>基于 NeuMF 神经网络与你的历史学习行为生成个性化推荐。</p>
      </div>
      <div class="eduai-actions">
        <el-select v-model="topK" style="width: 110px" @change="load">
          <el-option v-for="k in [5, 10, 20]" :key="k" :label="`Top ${k}`" :value="k" />
        </el-select>
        <el-button :loading="loading" @click="load">刷新</el-button>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
    <el-alert
      v-if="data?.degraded"
      type="warning"
      :title="`当前为热门课程推荐（非个性化）：${degradeLabel}`"
      show-icon
      :closable="false"
      style="margin-bottom: 16px"
    />
    <el-alert
      v-else-if="data"
      type="success"
      title="NeuMF 个性化推荐"
      show-icon
      :closable="false"
      style="margin-bottom: 16px"
    >
      基于你的学习行为，模型在 {{ data.candidate_count }} 门候选课程中排序。
      模型评分只表示相对偏好，不代表真实选课概率。
    </el-alert>

    <div v-loading="loading" class="list">
      <el-empty v-if="!loading && items.length === 0" description="暂无可推荐的课程" />
      <div v-for="(item, index) in items" :key="item.course_id" class="eduai-card course">
        <div class="rank">{{ index + 1 }}</div>
        <div class="course-main">
          <div class="title-row">
            <h3>{{ item.title }}</h3>
            <span class="eduai-tag">{{ item.category_name }}</span>
            <span class="eduai-tag plain">{{ item.difficulty }}</span>
          </div>
          <p class="eduai-muted">{{ item.subtitle || '暂无课程简介' }}</p>
          <p class="meta">
            教师：{{ item.teacher_name }} · 预计 {{ item.estimated_hours }} 小时 · 推荐说明：{{ item.reason }}
          </p>
        </div>
        <div class="course-side">
          <div class="score">
            <span class="label">{{ data?.strategy === 'neumf' ? '模型评分' : '热门度' }}</span>
            <strong>{{ item.score === null || item.score === undefined ? '-' : item.score.toFixed(4) }}</strong>
          </div>
          <el-button type="primary" size="small" :loading="enrollingId === item.course_id" @click="enroll(item.course_id)">
            加入课程
          </el-button>
          <el-button size="small" @click="router.push(`/courses/${item.course_id}`)">查看详情</el-button>
        </div>
      </div>
    </div>

    <p v-if="data" class="eduai-muted footer">
      模型版本：{{ data.model_version || '-' }} · 生成时间：{{ data.generated_at }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { enrollCourse } from '@/api/courses'
import { errorMessage } from '@/api/http'
import { fetchRecommendations } from '@/api/student'
import type { RecommendationData } from '@/types'

const router = useRouter()
const topK = ref(10)
const loading = ref(false)
const enrollingId = ref<number | null>(null)
const error = ref('')
const data = ref<RecommendationData | null>(null)
const items = computed(() => data.value?.items ?? [])

const DEGRADE_LABELS: Record<string, string> = {
  cold_start: '学习行为不足 5 条，暂无法形成个性化画像',
  unknown_user: '模型尚未学习到当前用户的行为模式',
  model_unavailable: '推荐模型暂不可用',
  infer_error: '推荐推理出现异常',
  no_candidate: '没有未选修的可推荐课程',
}

const degradeLabel = computed(() =>
  data.value?.degrade_reason ? DEGRADE_LABELS[data.value.degrade_reason] || data.value.degrade_reason : '-',
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchRecommendations(topK.value)
  } catch (err) {
    error.value = errorMessage(err, '推荐加载失败')
  } finally {
    loading.value = false
  }
}

async function enroll(courseId: number) {
  enrollingId.value = courseId
  try {
    const result = await enrollCourse(courseId)
    ElMessage.success(result.message)
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '选课失败'))
  } finally {
    enrollingId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.list {
  min-height: 120px;
}
.course {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.rank {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--eduai-primary-soft);
  color: var(--eduai-primary);
  font-weight: 700;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.course-main {
  flex: 1;
  min-width: 0;
}
.title-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.title-row h3 {
  margin: 0;
  font-size: 16px;
}
.course-main p {
  margin: 6px 0 0;
  font-size: 13px;
}
.eduai-tag.plain {
  background: #f1f5f9;
  color: #475569;
}
.meta {
  color: #475569;
}
.course-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
  min-width: 120px;
}
.score {
  text-align: right;
}
.score .label {
  display: block;
  font-size: 12px;
  color: var(--eduai-muted);
}
.footer {
  font-size: 12px;
  text-align: center;
}
</style>
