<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>用户管理</h2>
        <p>搜索、创建、启停账号与重置密码（旧令牌会立即失效）。</p>
      </div>
      <el-button type="primary" @click="openCreate">新建用户</el-button>
    </div>

    <div class="eduai-card">
      <div class="eduai-toolbar">
        <el-input v-model="filters.keyword" placeholder="用户名/姓名" clearable style="width: 220px" @keyup.enter="reload" @clear="reload" />
        <el-select v-model="filters.role" placeholder="全部角色" clearable style="width: 130px" @change="reload">
          <el-option label="学生" value="student" />
          <el-option label="教师" value="teacher" />
          <el-option label="管理员" value="admin" />
        </el-select>
        <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 130px" @change="reload">
          <el-option label="正常" value="active" />
          <el-option label="已禁用" value="disabled" />
        </el-select>
        <el-button :loading="loading" @click="reload">查询</el-button>
        <el-tag v-if="list" effect="plain">
          共 {{ list.total }} 人 · 学生 {{ list.role_counts.student ?? 0 }} · 教师 {{ list.role_counts.teacher ?? 0 }}
        </el-tag>
      </div>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div class="eduai-card" v-loading="loading">
      <el-table v-if="list" :data="list.items" stripe>
        <el-table-column prop="username" label="账号" width="140" />
        <el-table-column prop="real_name" label="姓名" width="120" />
        <el-table-column prop="role_label" label="角色" width="90" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'danger'">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="email" label="邮箱" min-width="150">
          <template #default="{ row }">{{ row.email || '-' }}</template>
        </el-table-column>
        <el-table-column prop="last_login_at" label="最近登录" width="140">
          <template #default="{ row }">{{ row.last_login_at || '从未' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button
              size="small"
              :type="row.status === 'active' ? 'danger' : 'success'"
              plain
              @click="toggleStatus(row)"
            >
              {{ row.status === 'active' ? '禁用' : '启用' }}
            </el-button>
            <el-button size="small" type="warning" plain @click="openReset(row)">重置密码</el-button>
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

    <el-dialog v-model="createVisible" title="新建用户" width="520px">
      <el-form label-width="80px">
        <el-form-item label="账号" required><el-input v-model="createForm.username" placeholder="3-64 位字母、数字、下划线" /></el-form-item>
        <el-form-item label="姓名" required><el-input v-model="createForm.real_name" /></el-form-item>
        <el-form-item label="角色" required>
          <el-radio-group v-model="createForm.role">
            <el-radio-button value="student">学生</el-radio-button>
            <el-radio-button value="teacher">教师</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="初始密码" required><el-input v-model="createForm.password" type="password" show-password placeholder="至少 8 位" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="createForm.email" placeholder="可选" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="create">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="editVisible" title="编辑用户" width="520px">
      <el-form label-width="80px">
        <el-form-item label="姓名"><el-input v-model="editForm.real_name" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="editForm.email" placeholder="可选" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetVisible" title="重置密码" width="480px">
      <p class="eduai-muted">为用户 {{ currentUser?.username }} 设置新密码，旧登录令牌将立即失效。</p>
      <el-input v-model="newPassword" type="password" show-password placeholder="新密码（至少 8 位）" />
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="resetPassword">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  createUser,
  fetchAdminUsers,
  resetUserPassword,
  updateUser,
  updateUserStatus,
} from '@/api/admin'
import { errorMessage } from '@/api/http'
import type { AdminUserItem, AdminUserList } from '@/types'

const list = ref<AdminUserList | null>(null)
const loading = ref(false)
const error = ref('')
const saving = ref(false)
const page = ref(1)
const pageSize = 10
const filters = reactive({ keyword: '', role: '', status: '' })

const createVisible = ref(false)
const editVisible = ref(false)
const resetVisible = ref(false)
const currentUser = ref<AdminUserItem | null>(null)
const newPassword = ref('')
const createForm = reactive({ username: '', real_name: '', role: 'student', password: '', email: '' })
const editForm = reactive({ real_name: '', email: '' })

async function load() {
  loading.value = true
  error.value = ''
  try {
    list.value = await fetchAdminUsers({
      page: page.value,
      page_size: pageSize,
      keyword: filters.keyword || undefined,
      role: filters.role || undefined,
      status: filters.status || undefined,
    })
  } catch (err) {
    error.value = errorMessage(err, '用户列表加载失败')
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openCreate() {
  Object.assign(createForm, { username: '', real_name: '', role: 'student', password: '', email: '' })
  createVisible.value = true
}

async function create() {
  saving.value = true
  try {
    await createUser({
      username: createForm.username.trim(),
      real_name: createForm.real_name.trim(),
      role: createForm.role,
      password: createForm.password,
      email: createForm.email.trim() || undefined,
    })
    ElMessage.success('用户已创建')
    createVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '创建失败'))
  } finally {
    saving.value = false
  }
}

function openEdit(row: AdminUserItem) {
  currentUser.value = row
  editForm.real_name = row.real_name
  editForm.email = row.email ?? ''
  editVisible.value = true
}

async function saveEdit() {
  if (!currentUser.value) return
  saving.value = true
  try {
    await updateUser(currentUser.value.id, {
      real_name: editForm.real_name.trim(),
      email: editForm.email.trim() || null,
    })
    ElMessage.success('已保存')
    editVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function toggleStatus(row: AdminUserItem) {
  const next = row.status === 'active' ? 'disabled' : 'active'
  try {
    await ElMessageBox.confirm(
      `确定要${next === 'disabled' ? '禁用' : '启用'}用户 ${row.username} 吗？${next === 'disabled' ? '该用户当前令牌将立即失效。' : ''}`,
      '账号状态',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await updateUserStatus(row.id, next)
    ElMessage.success('状态已更新')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '状态更新失败'))
  }
}

function openReset(row: AdminUserItem) {
  currentUser.value = row
  newPassword.value = ''
  resetVisible.value = true
}

async function resetPassword() {
  if (!currentUser.value) return
  if (newPassword.value.length < 8) {
    ElMessage.warning('密码至少 8 位')
    return
  }
  saving.value = true
  try {
    await resetUserPassword(currentUser.value.id, newPassword.value)
    ElMessage.success('密码已重置，旧令牌已失效')
    resetVisible.value = false
  } catch (err) {
    ElMessage.error(errorMessage(err, '重置失败'))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.pager {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}
</style>
