import 'katex/dist/katex.min.css'
import './rich.css'
import katex from 'katex'
import MarkdownIt from 'markdown-it'
import { createHighlighterCore, type HighlighterCore, type LanguageInput } from 'shiki/core'
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript'
import githubDark from '@shikijs/themes/github-dark'
import githubLight from '@shikijs/themes/github-light'
import type { RenderRichOptions } from './index'

type LangLoader = () => Promise<{ default: LanguageInput }>

const LANG_LOADERS: Readonly<Record<string, LangLoader>> = {
  python: () => import('@shikijs/langs/python'),
  py: () => import('@shikijs/langs/python'),
  javascript: () => import('@shikijs/langs/javascript'),
  js: () => import('@shikijs/langs/javascript'),
  typescript: () => import('@shikijs/langs/typescript'),
  ts: () => import('@shikijs/langs/typescript'),
  json: () => import('@shikijs/langs/json'),
  yaml: () => import('@shikijs/langs/yaml'),
  yml: () => import('@shikijs/langs/yaml'),
  toml: () => import('@shikijs/langs/toml'),
  bash: () => import('@shikijs/langs/bash'),
  sh: () => import('@shikijs/langs/shellscript'),
  shell: () => import('@shikijs/langs/shellscript'),
  c: () => import('@shikijs/langs/c'),
  cpp: () => import('@shikijs/langs/cpp'),
  'c++': () => import('@shikijs/langs/cpp'),
  cuda: () => import('@shikijs/langs/cpp'),
  rust: () => import('@shikijs/langs/rust'),
  rs: () => import('@shikijs/langs/rust'),
  go: () => import('@shikijs/langs/go'),
  java: () => import('@shikijs/langs/java'),
  sql: () => import('@shikijs/langs/sql'),
  latex: () => import('@shikijs/langs/latex'),
  tex: () => import('@shikijs/langs/latex'),
  markdown: () => import('@shikijs/langs/markdown'),
  md: () => import('@shikijs/langs/markdown'),
  html: () => import('@shikijs/langs/html'),
  css: () => import('@shikijs/langs/css'),
  xml: () => import('@shikijs/langs/xml'),
  diff: () => import('@shikijs/langs/diff'),
  r: () => import('@shikijs/langs/r'),
  julia: () => import('@shikijs/langs/julia'),
  matlab: () => import('@shikijs/langs/matlab'),
}

const CANONICAL_LANG: Readonly<Record<string, string>> = {
  py: 'python',
  js: 'javascript',
  ts: 'typescript',
  yml: 'yaml',
  sh: 'shellscript',
  shell: 'shellscript',
  'c++': 'cpp',
  cuda: 'cpp',
  rs: 'rust',
  tex: 'latex',
  md: 'markdown',
}

let highlighterPromise: Promise<HighlighterCore> | null = null
const loadedLangs = new Set<string>()

function getHighlighter(): Promise<HighlighterCore> {
  if (!highlighterPromise) {
    highlighterPromise = createHighlighterCore({
      themes: [githubLight, githubDark],
      langs: [],
      engine: createJavaScriptRegexEngine(),
    })
  }
  return highlighterPromise
}

async function ensureLanguages(langs: Iterable<string>): Promise<HighlighterCore> {
  const hl = await getHighlighter()
  const tasks: Promise<void>[] = []
  for (const raw of langs) {
    const key = raw.trim().toLowerCase()
    const loader = LANG_LOADERS[key]
    const canonical = CANONICAL_LANG[key] ?? key
    if (!loader || loadedLangs.has(canonical)) continue
    loadedLangs.add(canonical)
    tasks.push(
      loader().then((mod) => hl.loadLanguage(mod.default)),
    )
  }
  if (tasks.length) await Promise.all(tasks)
  return hl
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function safeHref(url: string): boolean {
  const trimmed = url.trim()
  if (trimmed.startsWith('#') || (trimmed.startsWith('/') && !trimmed.startsWith('//'))) return true
  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' || parsed.protocol === 'mailto:'
  } catch {
    return false
  }
}

function installMathRules(md: InstanceType<typeof MarkdownIt>): void {
  md.inline.ruler.after('escape', 'math_inline', (state, silent) => {
    if (state.src[state.pos] !== '$') return false
    const double = state.src[state.pos + 1] === '$'
    const delim = double ? '$$' : '$'
    const start = state.pos + delim.length
    if (!double && (state.src[start] === ' ' || state.src[start] === '\t' || state.src[start] === '$')) {
      return false
    }
    let match = start
    while ((match = state.src.indexOf(delim, match)) !== -1) {
      let backslashes = 0
      let k = match - 1
      while (k >= 0 && state.src[k] === '\\') {
        backslashes += 1
        k -= 1
      }
      if (backslashes % 2 === 0) break
      match += delim.length
    }
    if (match === -1 || match === start) return false
    if (!double && (state.src[match - 1] === ' ' || state.src[match - 1] === '\t')) return false
    if (!silent) {
      const token = state.push(double ? 'math_display' : 'math_inline', 'math', 0)
      token.content = state.src.slice(start, match)
      token.markup = delim
    }
    state.pos = match + delim.length
    return true
  })

  md.block.ruler.after('blockquote', 'math_block', (state, startLine, endLine, silent) => {
    const startPos = (state.bMarks[startLine] ?? 0) + (state.tShift[startLine] ?? 0)
    const maxPos = state.eMarks[startLine] ?? 0
    if (startPos + 2 > maxPos || state.src.slice(startPos, startPos + 2) !== '$$') return false
    const firstRest = state.src.slice(startPos + 2, maxPos).trim()
    if (firstRest.endsWith('$$') && firstRest.length > 2) {
      if (silent) return true
      const token = state.push('math_display', 'math', 0)
      token.content = firstRest.slice(0, -2).trim()
      token.map = [startLine, startLine + 1]
      state.line = startLine + 1
      return true
    }
    let nextLine = startLine
    let found = false
    while (++nextLine < endLine) {
      const lStart = (state.bMarks[nextLine] ?? 0) + (state.tShift[nextLine] ?? 0)
      const lEnd = state.eMarks[nextLine] ?? 0
      if (state.src.slice(lStart, lEnd).trim().endsWith('$$')) {
        found = true
        break
      }
    }
    if (!found) return false
    if (silent) return true
    const lines: string[] = []
    if (firstRest) lines.push(firstRest)
    for (let l = startLine + 1; l <= nextLine; l++) {
      const lStart = state.bMarks[l] ?? 0
      const lEnd = state.eMarks[l] ?? 0
      const raw = state.src.slice(lStart, lEnd)
      lines.push(l === nextLine ? raw.replace(/\$\$\s*$/, '') : raw)
    }
    const token = state.push('math_display', 'math', 0)
    token.content = lines.join('\n').trim()
    token.map = [startLine, nextLine + 1]
    state.line = nextLine + 1
    return true
  })

  md.renderer.rules.math_inline = (tokens, idx) =>
    katex.renderToString(tokens[idx]?.content ?? '', {
      displayMode: false,
      throwOnError: false,
      strict: 'ignore',
      trust: false,
    })

  md.renderer.rules.math_display = (tokens, idx) =>
    katex.renderToString(tokens[idx]?.content ?? '', {
      displayMode: true,
      throwOnError: false,
      strict: 'ignore',
      trust: false,
    })
}

/** Defense-in-depth strip of executable tags and unsafe attributes on real HTML elements. */
function sanitizeHtml(html: string): string {
  return html
    .replace(/<(script|iframe|object|embed|form|meta|link)\b[^>]*>[\s\S]*?<\/\1>/gi, '')
    .replace(/<(script|iframe|object|embed|form|meta|link)\b[^>]*\/?>/gi, '')
    .replace(/<([a-z0-9-]+)([^>]*)>/gi, (_full, tag: string, attrs: string) => {
      const cleaned = attrs
        .replace(/\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '')
        .replace(/\s(href|src)\s*=\s*(?:"\s*javascript:[^"]*"|'\s*javascript:[^']*')/gi, '')
      return `<${tag}${cleaned}>`
    })
}

export async function renderRichInternal(
  markdown: string,
  options: RenderRichOptions = {},
): Promise<string> {
  const enableMath = options.math !== false
  const enableCode = options.code !== false

  const md = new MarkdownIt({
    html: false,
    linkify: true,
    typographer: true,
  })
  md.validateLink = (url) => safeHref(String(url))

  const defaultLinkOpen =
    md.renderer.rules.link_open ??
    ((tokens, idx, opts, _env, self) => self.renderToken(tokens, idx, opts))
  md.renderer.rules.link_open = (tokens, idx, opts, env, self) => {
    const token = tokens[idx]
    const href = String(token?.attrGet('href') ?? '')
    if (/^https?:\/\//i.test(href)) {
      token?.attrSet('target', '_blank')
      token?.attrSet('rel', 'noopener noreferrer')
    }
    return defaultLinkOpen(tokens, idx, opts, env, self)
  }

  if (enableMath) installMathRules(md)

  if (enableCode) {
    const tokens = md.parse(markdown, {})
    const fenceLangs = new Set<string>()
    for (const tok of tokens) {
      if (tok.type === 'fence' && tok.info) {
        const lang = tok.info.trim().split(/\s+/)[0]?.toLowerCase()
        if (lang) fenceLangs.add(lang)
      }
    }
    const hl = fenceLangs.size ? await ensureLanguages(fenceLangs) : null
    md.options.highlight = (code, lang) => {
      const key = lang.trim().toLowerCase()
      const canonical = CANONICAL_LANG[key] ?? key
      if (hl && loadedLangs.has(canonical)) {
        return hl.codeToHtml(code, {
          lang: canonical,
          themes: { light: 'github-light', dark: 'github-dark' },
        })
      }
      return `<pre><code>${escapeHtml(code)}</code></pre>`
    }
  }

  return sanitizeHtml(md.render(markdown))
}
