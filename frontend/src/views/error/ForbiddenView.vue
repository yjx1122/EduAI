<template>
  <div class="error-page">
    <h1>403</h1>
    <p>当前账号没有访问该页面的权限。</p>
    <el-button type="primary" @click="router.push(auth.homePath())">返回工作台</el-button>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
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
