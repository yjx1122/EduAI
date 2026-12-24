<template>
  <div class="learning-shell">
    <router-view />
  </div>
</template>

<script setup lang="ts">
// 沉浸式学习布局：无侧边栏，由在线学习页面自行提供顶部返回栏与章节目录。
</script>

<style scoped>
.learning-shell {
  min-height: 100vh;
  background: var(--eduai-bg);
}
</style>
