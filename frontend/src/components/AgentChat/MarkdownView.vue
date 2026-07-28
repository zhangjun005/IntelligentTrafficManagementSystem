<template>
  <div class="markdown-body" :class="`theme-${theme}`" v-html="renderedHtml"></div>
</template>

<script setup>
import { computed } from 'vue'
import { marked } from 'marked'

// 配置 marked：转义 HTML / 启用 GFM / 支持代码块语言
marked.setOptions({
  gfm: true,
  breaks: true,
  pedantic: false,
})

// 自定义 code 块渲染：带代码高亮（如果有 hljs 则用，否则纯文本）
const renderer = new marked.Renderer()
const origCode = renderer.code.bind(renderer)
renderer.code = function (code, infostring, escaped) {
  const lang = (infostring || '').trim().split(/\s+/)[0]
  let highlighted = escapeHtml(code)
  try {
    const hljs = window.hljs
    if (lang && hljs && hljs.getLanguage(lang)) {
      highlighted = hljs.highlight(code, { language: lang, ignoreIllegals: true }).value
    } else if (hljs && hljs.highlightAuto) {
      highlighted = hljs.highlightAuto(code).value
    }
  } catch (e) {
    /* 高亮失败用纯文本 */
  }
  return `<pre class="md-pre"><code class="hljs language-${escapeHtml(lang || 'plaintext')}">${highlighted}</code></pre>`
}
marked.use({ renderer })

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

const props = defineProps({
  content: { type: String, default: '' },
  theme: { type: String, default: 'dark' }, // 'dark' | 'light'
})

const renderedHtml = computed(() => {
  if (!props.content) return ''
  try {
    return marked.parse(props.content)
  } catch (e) {
    return `<pre>${escapeHtml(props.content)}</pre>`
  }
})
</script>

<style scoped>
.markdown-body :deep(h1) {
  font-size: 1.5em;
  font-weight: 600;
  margin: 0.6em 0 0.4em;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  padding-bottom: 0.2em;
}
.markdown-body :deep(h2) {
  font-size: 1.3em;
  font-weight: 600;
  margin: 0.5em 0 0.3em;
}
.markdown-body :deep(h3) {
  font-size: 1.15em;
  font-weight: 600;
  margin: 0.4em 0 0.2em;
}
.markdown-body :deep(p) {
  margin: 0.5em 0;
  line-height: 1.65;
}
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0.5em 0 0.5em 1.5em;
  padding-left: 0.5em;
}
.markdown-body :deep(li) {
  margin: 0.15em 0;
  line-height: 1.6;
}
.markdown-body :deep(strong) { color: #f1f5f9; font-weight: 600; }
.markdown-body :deep(em) { color: #cbd5e1; }
.markdown-body :deep(a) {
  color: #67e8f9;
  text-decoration: none;
  border-bottom: 1px dashed rgba(103, 232, 249, 0.4);
}
.markdown-body :deep(a:hover) { border-bottom-style: solid; }

.markdown-body :deep(code) {
  background: rgba(255, 255, 255, 0.08);
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 0.9em;
  font-family: 'JetBrains Mono', Consolas, 'Courier New', monospace;
}
.markdown-body :deep(pre.md-pre) {
  background: #0f172a;
  border: 1px solid rgba(255, 255, 255, 0.08);
  padding: 10px 12px;
  border-radius: 6px;
  overflow-x: auto;
  margin: 0.5em 0;
}
.markdown-body :deep(pre.md-pre code) {
  background: transparent;
  padding: 0;
  font-size: 0.85em;
  line-height: 1.5;
}

.markdown-body :deep(blockquote) {
  border-left: 3px solid #67e8f9;
  margin: 0.5em 0;
  padding: 0.2em 0.8em;
  background: rgba(103, 232, 249, 0.05);
  color: #94a3b8;
}

.markdown-body :deep(table) {
  border-collapse: collapse;
  margin: 0.5em 0;
  width: 100%;
}
.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid rgba(255, 255, 255, 0.15);
  padding: 5px 9px;
  text-align: left;
}
.markdown-body :deep(th) {
  background: rgba(255, 255, 255, 0.05);
  font-weight: 600;
}
.markdown-body :deep(hr) {
  border: none;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  margin: 1em 0;
}

/* ============================================================
   Light 主题（用于浅色场景，如日报预览）
   强制接管所有可能继承 dark 颜色的元素
   ============================================================ */
.markdown-body.theme-light {
  color: #1f2937;
}
.markdown-body.theme-light :deep(h1),
.markdown-body.theme-light :deep(h2),
.markdown-body.theme-light :deep(h3),
.markdown-body.theme-light :deep(h4),
.markdown-body.theme-light :deep(h5),
.markdown-body.theme-light :deep(h6) {
  color: #0c4a6e;
}
.markdown-body.theme-light :deep(h1) {
  border-bottom: 1px solid #e5e7eb;
}
.markdown-body.theme-light :deep(p),
.markdown-body.theme-light :deep(li),
.markdown-body.theme-light :deep(dt),
.markdown-body.theme-light :deep(dd) {
  color: #1f2937;
}
.markdown-body.theme-light :deep(strong) {
  color: #0f172a;
  font-weight: 700;
}
.markdown-body.theme-light :deep(em) {
  color: #475569;
}
.markdown-body.theme-light :deep(a) {
  color: #0284c7;
  border-bottom-color: rgba(2, 132, 199, 0.4);
}
.markdown-body.theme-light :deep(code) {
  background: #f1f5f9;
  color: #be185d;
  border: 1px solid #e2e8f0;
}
.markdown-body.theme-light :deep(pre.md-pre) {
  background: #f8fafc;
  border-color: #e2e8f0;
}
.markdown-body.theme-light :deep(pre.md-pre code) {
  background: transparent;
  color: #1f2937;
}
.markdown-body.theme-light :deep(blockquote) {
  border-left-color: #0ea5e9;
  background: #f0f9ff;
  color: #475569;
}
.markdown-body.theme-light :deep(th),
.markdown-body.theme-light :deep(td) {
  border-color: #e2e8f0;
  color: #1f2937;
}
.markdown-body.theme-light :deep(th) {
  background: #f1f5f9;
  color: #0f172a;
}
.markdown-body.theme-light :deep(hr) {
  border-top-color: #e5e7eb;
}
.markdown-body.theme-light :deep(span),
.markdown-body.theme-light :deep(div) {
  color: inherit;
}
</style>
