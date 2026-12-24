<template>
  <div class="learning-page">
    <header class="learn-topbar">
      <el-button text @click="router.push('/student/courses')">
        <el-icon><ArrowLeft /></el-icon>返回
      </el-button>
      <div class="course-title">
        <strong>{{ data?.course.title || '在线学习' }}</strong>
        <span class="eduai-muted">{{ data?.course.teacher_name }}</span>
      </div>
      <div class="progress">
        <el-progress :percentage="data?.course.progress_percent ?? 0" :stroke-width="8" style="width: 200px" />
        <span class="eduai-muted">{{ data?.course.completed_chapters ?? 0 }}/{{ data?.course.chapter_count ?? 0 }} 章</span>
      </div>
      <span class="timer" :class="{ active: timerRunning }">
        <el-icon><Timer /></el-icon>本次学习 {{ formatMinutes(timerSeconds / 60) }}
        <small v-if="timerRunning">计时中</small>
        <small v-else>已暂停</small>
      </span>
    </header>

    <div class="learn-body">
      <aside class="toc">
        <p class="toc-title">章节目录</p>
        <div
          v-for="(chapter, index) in data?.chapters"
          :key="chapter.id"
          class="toc-item"
          :class="{ active: chapter.id === currentChapterId, done: chapter.is_completed }"
          @click="goChapter(chapter.id)"
        >
          <span class="toc-index">{{ index + 1 }}</span>
          <span class="toc-name">{{ chapter.title }}</span>
          <el-icon v-if="chapter.is_completed" class="ok"><CircleCheck /></el-icon>
        </div>
      </aside>

      <main class="content">
        <el-skeleton v-if="loading" :rows="10" animated />
        <el-alert v-else-if="error" type="error" :title="error" show-icon :closable="false" />
        <template v-else-if="data">
          <div class="eduai-card chapter-head">
            <div>
              <h2>{{ data.chapter.title }}</h2>
              <p class="eduai-muted">
                第 {{ data.chapter.sort_order }} 节 · 预计 {{ data.chapter.estimated_minutes }} 分钟
                <el-tag v-if="data.is_completed" type="success" size="small" style="margin-left: 8px">已完成</el-tag>
              </p>
            </div>
          </div>

          <div class="eduai-card">
            <article class="markdown-body" v-html="rendered" @click="onContentClick" />
          </div>

          <div class="eduai-card nav-actions">
            <el-button :disabled="!data.prev_chapter_id" @click="goChapter(data.prev_chapter_id!)">
              <el-icon><ArrowLeft /></el-icon>上一章
            </el-button>
            <div class="spacer" />
            <el-button v-if="!data.is_completed" type="success" :loading="completing" @click="markComplete">
              <el-icon><CircleCheck /></el-icon>标记完成
            </el-button>
            <el-button v-if="data.next_chapter_id" type="primary" @click="goChapter(data.next_chapter_id!)">
              下一章<el-icon><ArrowRight /></el-icon>
            </el-button>
            <el-button v-else type="primary" @click="router.push('/student/courses')">返回我的课程</el-button>
          </div>

          <el-alert v-if="data.is_course_completed" type="success" title="恭喜，你已经完成本课程的全部章节！" show-icon :closable="false" />
        </template>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, ArrowRight, CircleCheck, Timer } from 'lucide-vue-next'

import { completeChapter, fetchChapterContent, reportLearningEvent } from '@/api/courses'
import { errorMessage } from '@/api/http'
import type { ChapterContent } from '@/types'
import { copyText, renderMarkdown } from '@/utils/markdown'
import { formatMinutes } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const courseId = computed(() => Number(route.params.courseId))
const currentChapterId = computed(() => Number(route.params.chapterId))
const data = ref<ChapterContent | null>(null)
const loading = ref(true)
const error = ref('')
const completing = ref(false)

const rendered = computed(() => renderMarkdown(data.value?.chapter.content))

// ---------------- 学习计时：页面可见 + 近期有操作才累计 ----------------
const HEARTBEAT_SECONDS = 30
const IDLE_SECONDS = 120

const timerSeconds = ref(0)
const timerRunning = ref(false)
let lastTick = 0
let lastActivity = 0
let unflushed = 0
let eventStartedAt: Date | null = null
let tickHandle: number | undefined
let heartbeatHandle: number | undefined

function nowMs() {
  // 单调时钟：不受系统时间调整影响。
  return performance.now()
}

function markActivity() {
  lastActivity = nowMs()
}

function tick() {
  const ts = nowMs()
  const delta = Math.floor((ts - lastTick) / 1000)
  if (delta <= 0) return
  lastTick = ts
  const visible = document.visibilityState === 'visible'
  const active = ts - lastActivity < IDLE_SECONDS * 1000
  const running = visible && active && !!currentChapterId.value
  timerRunning.value = running
  if (!running) return
  timerSeconds.value += delta
  unflushed += delta
}

function newEventId(): string {
  if (crypto.randomUUID) return crypto.randomUUID().replace(/-/g, '')
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`
}

async function flushHeartbeat(force = false) {
  const duration = Math.min(unflushed, 120)
  if ((!force && duration < HEARTBEAT_SECONDS) || duration <= 0) return
  const chapterId = currentChapterId.value
  const course = courseId.value
  if (!chapterId || !course) return
  if (!eventStartedAt) eventStartedAt = new Date(Date.now() - duration * 1000)
  const endedAt = new Date()
  const payload = {
    event_id: newEventId(),
    course_id: course,
    chapter_id: chapterId,
    duration_seconds: duration,
    started_at: eventStartedAt.toISOString(),
    ended_at: endedAt.toISOString(),
  }
  unflushed -= duration
  eventStartedAt = endedAt
  try {
    await reportLearningEvent(payload)
  } catch {
    // 上报失败不打断学习；下一次心跳会携带新的时间段。
  }
}

function resetTimer() {
  timerSeconds.value = 0
  unflushed = 0
  eventStartedAt = null
  lastTick = nowMs()
  lastActivity = nowMs()
}

const onUserActivity = () => markActivity()
const onVisibility = () => {
  lastTick = nowMs()
  if (document.visibilityState === 'hidden') void flushHeartbeat(true)
}
const onBeforeUnload = () => {
  void flushHeartbeat(true)
}

onMounted(() => {
  ;['mousemove', 'keydown', 'scroll', 'click', 'wheel'].forEach((name) =>
    window.addEventListener(name, onUserActivity, { passive: true }),
  )
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('beforeunload', onBeforeUnload)
  tickHandle = window.setInterval(tick, 1000)
  heartbeatHandle = window.setInterval(() => void flushHeartbeat(), HEARTBEAT_SECONDS * 1000)
  lastTick = nowMs()
  lastActivity = nowMs()
  load()
})

onBeforeUnmount(() => {
  ;['mousemove', 'keydown', 'scroll', 'click', 'wheel'].forEach((name) =>
    window.removeEventListener(name, onUserActivity),
  )
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('beforeunload', onBeforeUnload)
  window.clearInterval(tickHandle)
  window.clearInterval(heartbeatHandle)
  void flushHeartbeat(true)
})

async function leaveGuard() {
  await flushHeartbeat(true)
  resetTimer()
  return true
}

onBeforeRouteLeave(leaveGuard)
onBeforeRouteUpdate(async () => {
  await flushHeartbeat(true)
  resetTimer()
})

// ---------------- 数据 ----------------
async function load() {
  if (!currentChapterId.value || Number.isNaN(currentChapterId.value)) {
    router.replace(`/courses/${courseId.value}`)
    return
  }
  loading.value = true
  error.value = ''
  try {
    data.value = await fetchChapterContent(courseId.value, currentChapterId.value)
  } catch (err) {
    error.value = errorMessage(err, '章节加载失败')
  } finally {
    loading.value = false
  }
}

function goChapter(chapterId: number) {
  router.push(`/student/learn/${courseId.value}/${chapterId}`)
}

async function markComplete() {
  if (!data.value) return
  completing.value = true
  try {
    const result = await completeChapter(data.value.chapter.id)
    if (result.already_completed) {
      ElMessage.info('该章节此前已完成')
    } else {
      ElMessage.success(`已完成章节，课程进度 ${result.progress_percent}%`)
    }
    await load()
    if (result.next_chapter_id) {
      goChapter(result.next_chapter_id)
    }
  } catch (err) {
    ElMessage.error(errorMessage(err, '标记完成失败'))
  } finally {
    completing.value = false
  }
}

async function onContentClick(event: MouseEvent) {
  const target = event.target as HTMLElement
  const copyButton = target.closest('[data-copy]') as HTMLElement | null
  if (copyButton) {
    await copyText(copyButton.dataset.copy || '')
    return
  }
  const pre = target.closest('pre')
  if (pre) {
    const code = pre.querySelector('code')?.textContent || pre.textContent || ''
    await copyText(code)
  }
}

watch(() => route.params.chapterId, () => load())
</script>

<style scoped>
.learning-page {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.learn-topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  background: #fff;
  border-bottom: 1px solid var(--eduai-border);
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 10px 20px;
}
.course-title {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
  min-width: 0;
}
.course-title strong {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.course-title span {
  font-size: 12px;
}
.progress {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  margin-left: auto;
}
.timer {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  padding: 4px 12px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
}
.timer.active {
  background: #dcfce7;
  color: #15803d;
}
.timer small {
  font-size: 11px;
  opacity: 0.8;
}
.learn-body {
  display: flex;
  flex: 1;
  min-height: 0;
}
.toc {
  width: 260px;
  background: #fff;
  border-right: 1px solid var(--eduai-border);
  padding: 16px 10px;
  overflow-y: auto;
  flex-shrink: 0;
}
.toc-title {
  font-size: 12px;
  color: var(--eduai-muted);
  padding: 0 10px 8px;
  margin: 0;
  letter-spacing: 1px;
}
.toc-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 10px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  color: #374151;
}
.toc-item:hover {
  background: #f1f5f9;
}
.toc-item.active {
  background: var(--eduai-primary-soft);
  color: var(--eduai-primary);
  font-weight: 600;
}
.toc-item.done .toc-name {
  color: #15803d;
}
.toc-index {
  width: 20px;
  text-align: center;
  font-size: 12px;
  color: var(--eduai-muted);
}
.toc-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ok {
  color: #16a34a;
}
.content {
  flex: 1;
  min-width: 0;
  padding: 24px;
  max-width: 980px;
}
.chapter-head h2 {
  margin: 0 0 4px;
}
.chapter-head p {
  margin: 0;
}
.nav-actions {
  display: flex;
  gap: 10px;
  align-items: center;
  position: sticky;
  bottom: 12px;
}
.spacer {
  flex: 1;
}
@media (max-width: 900px) {
  .toc {
    display: none;
  }
  .progress {
    display: none;
  }
}
</style>
