<template>
  <div class="eduai-page">
    <div class="eduai-page-header">
      <div>
        <h2>分类管理</h2>
        <p>维护课程分类；被课程引用的分类不能删除。</p>
      </div>
      <el-button type="primary" @click="openCreate">新增分类</el-button>
    </div>

    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" style="margin-bottom: 16px" />

    <div class="eduai-card" v-loading="loading">
      <el-table :data="categories" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="name" label="名称" width="160" />
        <el-table-column prop="description" label="描述" min-width="200">
          <template #default="{ row }">{{ row.description || '-' }}</template>
        </el-table-column>
        <el-table-column prop="icon" label="图标" width="110" />
        <el-table-column prop="sort_order" label="排序" width="80" />
        <el-table-column prop="course_count" label="课程数" width="90" />
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-popconfirm
              :title="row.course_count ? '该分类下仍有课程，后端会拒绝删除。确定尝试？' : '确定删除该分类？'"
              @confirm="remove(row)"
            >
              <template #reference><el-button size="small" type="danger" plain>删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑分类' : '新增分类'" width="480px">
      <el-form label-width="70px">
        <el-form-item label="名称" required><el-input v-model="form.name" maxlength="64" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" maxlength="255" /></el-form-item>
        <el-form-item label="图标"><el-input v-model="form.icon" placeholder="如 code / brain / chart" /></el-form-item>
        <el-form-item label="排序"><el-input-number v-model="form.sort_order" :min="0" /></el-form-item>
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
import { ElMessage } from 'element-plus'

import { createCategory, deleteCategory, fetchAdminCategories, updateCategory } from '@/api/admin'
import { errorMessage } from '@/api/http'
import type { AdminCategoryItem } from '@/types'

const categories = ref<AdminCategoryItem[]>([])
const loading = ref(false)
const error = ref('')
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref<AdminCategoryItem | null>(null)
const form = reactive({ name: '', description: '', icon: '', sort_order: 0 })

async function load() {
  loading.value = true
  error.value = ''
  try {
    categories.value = await fetchAdminCategories()
  } catch (err) {
    error.value = errorMessage(err, '分类加载失败')
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  Object.assign(form, { name: '', description: '', icon: '', sort_order: 0 })
  dialogVisible.value = true
}

function openEdit(row: AdminCategoryItem) {
  editing.value = row
  Object.assign(form, {
    name: row.name,
    description: row.description ?? '',
    icon: row.icon ?? '',
    sort_order: row.sort_order,
  })
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写分类名称')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateCategory(editing.value.id, {
        name: form.name.trim(),
        description: form.description.trim() || null,
        icon: form.icon.trim() || null,
        sort_order: form.sort_order,
      })
      ElMessage.success('分类已更新')
    } else {
      await createCategory({
        name: form.name.trim(),
        description: form.description.trim() || undefined,
        icon: form.icon.trim() || undefined,
        sort_order: form.sort_order,
      })
      ElMessage.success('分类已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function remove(row: AdminCategoryItem) {
  try {
    await deleteCategory(row.id)
    ElMessage.success('分类已删除')
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '删除失败'))
  }
}

onMounted(load)
</script>
