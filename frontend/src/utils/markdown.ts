import { ElMessage } from 'element-plus'
import markdownit from 'markdown-it'
import hljs from 'highlight.js'
import DOMPurify from 'dompurify'
import { computed } from 'vue'

const md = markdownit({
  html: false,
  linkify: true,
  breaks: true,
  highlight(code: string, lang: string): string {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return `<pre class="hljs"><code>${hljs.highlight(code, { language: lang }).value}</code></pre>`
      } catch {
        /* fall through */
      }
    }
    return `<pre class="hljs"><code>${md.utils.escapeHtml(code)}</code></pre>`
  },
})

/** Markdown 渲染（禁用原始 HTML，并再次经 DOMPurify 清洗）。 */
export function renderMarkdown(source: string | null | undefined): string {
  if (!source) return ''
  return DOMPurify.sanitize(md.render(source), { ADD_ATTR: ['target'] })
}

export function useMarkdown(source: () => string | null | undefined) {
  return computed(() => renderMarkdown(source()))
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制到剪贴板')
    return true
  } catch {
    ElMessage.error('复制失败，请手动选择文本复制')
    return false
  }
}
