<template>
  <div class="login-page">
    <div class="login-left">
      <div class="hero">
        <div class="logo">E</div>
        <h1>EduAI 智能在线教育平台</h1>
        <p>课程学习 · 深度学习推荐 · 成绩预测 · 教学管理</p>
        <ul>
          <li>NeuMF 个性化课程推荐</li>
          <li>MLP 学习成绩预测与学习建议</li>
          <li>学生 / 教师 / 管理员三种角色</li>
        </ul>
      </div>
    </div>
    <div class="login-right">
      <div class="login-card">
        <h2>账号登录</h2>
        <p class="eduai-muted">请输入用户名和密码</p>
        <el-form @submit.prevent="submit">
          <el-form-item>
            <el-input v-model="username" size="large" placeholder="用户名" autocomplete="username">
              <template #prefix><el-icon><UserRound /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-form-item>
            <el-input
              v-model="password"
              size="large"
              type="password"
              placeholder="密码"
              autocomplete="current-password"
              show-password
              @keyup.enter="submit"
            >
              <template #prefix><el-icon><Lock /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon style="margin-bottom: 12px" />
          <el-button type="primary" size="large" native-type="submit" :loading="loading" style="width: 100%">
            登录
          </el-button>
        </el-form>
        <p class="demo-hint eduai-muted">
          演示账号：student / teacher / admin，密码均为 EduAI@123
        </p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Lock, UserRound } from 'lucide-vue-next'

import { errorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'

const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')
const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

async function submit() {
  if (!username.value || !password.value) {
    error.value = '请输入用户名和密码'
    return
  }
  error.value = ''
  loading.value = true
  try {
    const user = await auth.login(username.value, password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    if (redirect) {
      await router.push(redirect)
    } else {
      await router.push(user.role === 'admin' ? '/admin/dashboard' : user.role === 'teacher' ? '/teacher/dashboard' : '/student/home')
    }
  } catch (err) {
    error.value = errorMessage(err, '登录失败，请检查用户名和密码')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1.1fr 1fr;
}
.login-left {
  background: linear-gradient(135deg, #1d4ed8 0%, #0f172a 100%);
  color: #fff;
  display: flex;
  align-items: center;
  padding: 64px;
}
.hero h1 {
  color: #fff;
  font-size: 32px;
  margin: 20px 0 10px;
}
.hero p {
  color: #cbd5e1;
  margin: 0 0 24px;
}
.hero ul {
  padding-left: 18px;
  color: #e2e8f0;
  line-height: 2;
}
.logo {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: #fff;
  color: #1d4ed8;
  display: grid;
  place-items: center;
  font-weight: 800;
  font-size: 28px;
}
.login-right {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
}
.login-card {
  width: 380px;
}
.login-card h2 {
  margin: 0 0 4px;
  font-size: 24px;
}
.login-card > p {
  margin: 0 0 24px;
}
.demo-hint {
  margin-top: 20px;
  font-size: 12px;
  text-align: center;
}
@media (max-width: 960px) {
  .login-page {
    grid-template-columns: 1fr;
  }
  .login-left {
    display: none;
  }
}
</style>
