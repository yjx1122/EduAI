<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>系统状态</h2>
        <p>来自后端健康检查接口的真实运行状态，包括 NeuMF 与 MLP 模型加载情况。</p>
      </div>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />
    <el-skeleton v-if="loading && !health" :rows="4" animated />
    <template v-if="health">
      <div class="grid">
        <div class="eduai-card status-card">
          <div class="status-head">
            <span>API 服务</span>
            <el-tag :type="health.status === 'ok' ? 'success' : 'warning'">{{ health.status === 'ok' ? '正常' : '降级' }}</el-tag>
          </div>
          <p class="eduai-muted">版本 {{ health.version }} · 服务器时间 {{ health.server_time }}</p>
        </div>
        <div class="eduai-card status-card">
          <div class="status-head">
            <span>数据库</span>
            <el-tag :type="health.database.status === 'connected' ? 'success' : 'danger'">
              {{ health.database.status === 'connected' ? '已连接' : '连接失败' }}
            </el-tag>
          </div>
          <p class="eduai-muted">类型：{{ health.database.type }} · 演示数据：{{ health.demo_data ? '已初始化' : '未初始化' }}</p>
        </div>
      </div>

      <div class="eduai-card">
        <div class="eduai-section-title"><span>深度学习模型</span></div>
        <div class="model-row">
          <div class="model-info">
            <strong>NeuMF 课程推荐模型</strong>
            <span class="eduai-muted">版本：{{ health.models.ncf_version || '-' }}</span>
          </div>
          <el-tag :type="modelTag(health.models.ncf_recommendation)">{{ modelLabel(health.models.ncf_recommendation) }}</el-tag>
        </div>
        <div class="model-row">
          <div class="model-info">
            <strong>MLP 成绩预测模型</strong>
            <span class="eduai-muted">版本：{{ health.models.mlp_version || '-' }}</span>
          </div>
          <el-tag :type="modelTag(health.models.mlp_grade_prediction)">{{ modelLabel(health.models.mlp_grade_prediction) }}</el-tag>
        </div>
        <div class="model-row">
          <div class="model-info">
            <strong>推理设备</strong>
            <span class="eduai-muted">在线推理统一使用 CPU，不占用 GPU</span>
          </div>
          <el-tag type="info">{{ health.models.inference_device }}</el-tag>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchHealth } from '@/api/admin'
import { errorMessage } from '@/api/http'
import type { HealthData } from '@/types'

const health = ref<HealthData | null>(null)
const loading = ref(true)
const error = ref('')

function modelTag(status: string): 'success' | 'warning' | 'danger' {
  if (status === 'loaded' || status === 'ok' || status === 'ready') return 'success'
  if (status === 'load_failed' || status === 'error') return 'danger'
  return 'warning'
}

function modelLabel(status: string): string {
  if (status === 'loaded' || status === 'ok' || status === 'ready') return '已加载'
  if (status === 'load_failed') return '加载失败'
  if (status === 'not_loaded') return '未加载'
  return status
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    health.value = await fetchHealth()
  } catch (err) {
    error.value = errorMessage(err, '健康检查失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.status-card p {
  margin: 8px 0 0;
  font-size: 12px;
}
.status-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
}
.model-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid var(--eduai-border);
}
.model-row:last-child {
  border-bottom: none;
}
.model-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}
</style>
