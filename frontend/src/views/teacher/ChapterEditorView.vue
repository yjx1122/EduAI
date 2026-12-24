<template>
  <div class="eduai-page">
    <el-page-header content="章节管理" @back="router.push('/teacher/courses')" style="margin-bottom: 16px" />
    <div class="editor-layout">
      <div class="eduai-card chapter-list">
        <div class="eduai-section-title">
          <span>章节目录</span>
          <el-button type="primary" size="small" @click="openCreate">新增章节</el-button>
        </div>
        <el-empty v-if="!chapters.length" description="暂无章节" :image-size="70" />
        <div
          v-for="(chapter, index) in chapters"
          :key="chapter.id"
          class="chapter-item"
          :class="{ active: chapter.id === selectedId }"
          @click="select(chapter)"
        >
          <span class="idx">{{ index + 1 }}</span>
          <div class="chapter-info">
            <strong>{{ chapter.title }}</strong>
            <span class="eduai-muted">{{ chapter.estimated_minutes }} 分钟 · {{ chapter.updated_at }}</span>
          </div>
          <div class="chapter-ops" @click.stop>
            <el-button text size="small" :disabled="index === 0" @click="move(index, -1)">↑</el-button>
            <el-button text size="small" :disabled="index === chapters.length - 1" @click="move(index, 1)">↓</el-button>
            <el-button
              text
              size="small"
              type="danger"
              :disabled="chapter.has_learning_records"
              :title="chapter.has_learning_records ? '已有学生学习记录，不能删除' : '删除章节'"
              @click="remove(chapter)"
            >
              删除
            </el-button>
          </div>
        </div>
      </div>

      <div class="eduai-card editor">
        <template v-if="selectedId">
          <div class="editor-head">
            <h3>{{ editingChapter?.id ? '编辑章节' : '新增章节' }}</h3>
            <el-button type="primary" :loading="saving" @click="save">保存章节</el-button>
          </div>
          <el-form label-width="80px" size="default">
            <el-form-item label="标题">
              <el-input v-model="draft.title" maxlength="128" show-word-limit />
            </el-form-item>
            <el-form-item label="预计时长">
              <el-input-number v-model="draft.estimated_minutes" :min="1" :max="600" />
              <span class="eduai-muted" style="margin-left: 8px">分钟</span>
            </el-form-item>
            <el-form-item label="正文">
              <div class="editor-body">
                <el-input v-model="draft.content" type="textarea" :rows="18" resize="vertical" placeholder="支持 Markdown 语法" />
                <div class="preview">
                  <p class="preview-title">实时预览</p>
                  <div class="markdown-body preview-body" v-html="previewHtml" />
                </div>
              </div>
            </el-form-item>
          </el-form>
        </template>
        <el-empty v-else description="选择或新增一个章节开始编辑" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errorMessage } from '@/api/http'
import {
  createChapter,
  deleteChapter,
  fetchChapters,
  reorderChapters,
  updateChapter,
} from '@/api/teacher'
import type { ChapterEditorItem } from '@/types'
import { renderMarkdown } from '@/utils/markdown'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.id)
const chapters = ref<ChapterEditorItem[]>([])
const selectedId = ref<number | null>(null)
const editingChapter = ref<ChapterEditorItem | null>(null)
const saving = ref(false)
const draft = reactive({ title: '', estimated_minutes: 30, content: '' })

const previewHtml = computed(() => renderMarkdown(draft.content))

async function load(keepSelection = true) {
  try {
    chapters.value = await fetchChapters(courseId)
    if (keepSelection && selectedId.value) {
      const current = chapters.value.find((c) => c.id === selectedId.value)
      if (current) select(current)
    }
  } catch (err) {
    ElMessage.error(errorMessage(err, '章节加载失败'))
  }
}

function select(chapter: ChapterEditorItem) {
  selectedId.value = chapter.id
  editingChapter.value = chapter
  draft.title = chapter.title
  draft.estimated_minutes = chapter.estimated_minutes
  draft.content = chapter.content
}

function openCreate() {
  selectedId.value = 0
  editingChapter.value = null
  draft.title = ''
  draft.estimated_minutes = 30
  draft.content = ''
}

async function save() {
  if (!draft.title.trim()) {
    ElMessage.warning('请填写章节标题')
    return
  }
  saving.value = true
  try {
    if (editingChapter.value?.id) {
      await updateChapter(editingChapter.value.id, {
        title: draft.title.trim(),
        estimated_minutes: draft.estimated_minutes,
        content: draft.content,
      })
      ElMessage.success('章节已更新')
    } else {
      const created = await createChapter(courseId, {
        title: draft.title.trim(),
        estimated_minutes: draft.estimated_minutes,
        content: draft.content,
      })
      selectedId.value = created.id
      ElMessage.success('章节已创建')
    }
    await load()
    const current = chapters.value.find((c) => c.id === selectedId.value)
    if (current) select(current)
  } catch (err) {
    ElMessage.error(errorMessage(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function remove(chapter: ChapterEditorItem) {
  try {
    await deleteChapter(chapter.id)
    ElMessage.success('章节已删除')
    if (selectedId.value === chapter.id) {
      selectedId.value = null
      editingChapter.value = null
    }
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '删除失败'))
  }
}

async function move(index: number, offset: number) {
  const target = index + offset
  if (target < 0 || target >= chapters.value.length) return
  const ids = chapters.value.map((c) => c.id)
  ;[ids[index], ids[target]] = [ids[target], ids[index]]
  try {
    await reorderChapters(courseId, ids)
    await load()
  } catch (err) {
    ElMessage.error(errorMessage(err, '排序失败'))
  }
}

onMounted(() => load(false))
</script>

<style scoped>
.editor-layout {
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 16px;
  align-items: start;
}
.chapter-list {
  padding: 14px;
  max-height: calc(100vh - 160px);
  overflow-y: auto;
}
.chapter-item {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px;
  border-radius: 8px;
  cursor: pointer;
}
.chapter-item:hover {
  background: #f8fafc;
}
.chapter-item.active {
  background: var(--eduai-primary-soft);
}
.idx {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #e2e8f0;
  font-size: 12px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.chapter-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.chapter-info strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chapter-info span {
  font-size: 11px;
}
.chapter-ops {
  display: flex;
}
.editor-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.editor-head h3 {
  margin: 0;
}
.editor-body {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  width: 100%;
}
.preview {
  border: 1px solid var(--eduai-border);
  border-radius: 8px;
  padding: 10px 14px;
  overflow-y: auto;
  max-height: 440px;
}
.preview-title {
  margin: 0 0 6px;
  font-size: 12px;
  color: var(--eduai-muted);
}
.preview-body {
  font-size: 13px;
}
@media (max-width: 1100px) {
  .editor-layout {
    grid-template-columns: 1fr;
  }
  .editor-body {
    grid-template-columns: 1fr;
  }
}
</style>
