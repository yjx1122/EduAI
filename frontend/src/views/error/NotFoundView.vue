<template>
  <div class="error-page">
    <h1>404</h1>
    <p>页面不存在或已被移除。</p>
    <el-button type="primary" @click="router.push('/')">返回首页</el-button>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<style scoped>
.error-page {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
}
.error-page h1 {
  font-size: 64px;
  margin: 0;
  color: var(--eduai-primary);
}
</style>
