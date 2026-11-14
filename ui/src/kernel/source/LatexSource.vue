<script setup lang="ts">
// LaTeX project files as tabs with line numbers. Lines covered by an anchored
// or focused span are highlighted; clicking a line selects its first span.
import { computed, ref, watch } from 'vue'
import type { SourceFile, Span } from './adapters'
import { lineSpans, type Mark } from './highlight'

const props = defineProps<{ files: readonly SourceFile[]; spans: readonly Span[]; marks: ReadonlyMap<string, Mark> }>()
const emit = defineEmits<{ 'span-click': [spanId: string] }>()

const active = ref(props.files[0]?.path ?? '')
const file = computed(() => props.files.find((f) => f.path === active.value) ?? props.files[0] ?? null)
const lines = computed(() => file.value?.text.split('\n') ?? [])
const byLine = computed(() => (file.value ? lineSpans(file.value.path, props.spans) : new Map<number, string[]>()))

// Switch to the file holding the focused span.
watch(
  () => [...props.marks.values()].find((m) => m.focused)?.spanId,
  (spanId) => {
    const span = props.spans.find((s) => s.spanId === spanId)
    if (span?.locator.file) active.value = span.locator.file
  },
  { immediate: true },
)

function lineMark(n: number): Mark | null {
  const ids = byLine.value.get(n) ?? []
  const marks = ids.map((id) => props.marks.get(id)).filter((m): m is Mark => !!m)
  return marks.find((m) => m.focused) ?? marks[0] ?? null
}

function firstLineOf(spanId: string, n: number): boolean {
  const span = props.spans.find((s) => s.spanId === spanId)
  return span?.locator.lineStart === n
}
</script>

<template>
  <div class="latex">
    <div class="tabs" role="tablist">
      <button
        v-for="f in files"
        :key="f.path"
        type="button"
        role="tab"
        class="tab"
        :aria-selected="f.path === file?.path"
        @click="active = f.path"
      >
        {{ f.path }}
      </button>
    </div>
    <ol v-if="file" class="lines">
      <li
        v-for="(line, i) in lines"
        :key="i"
        class="line"
        :class="{ marked: lineMark(i + 1), focused: lineMark(i + 1)?.focused }"
        :data-status="lineMark(i + 1)?.status ?? ''"
        :data-tint="lineMark(i + 1)?.tint"
        :data-hollow="lineMark(i + 1)?.hollow ? '' : undefined"
        :data-span-id="byLine.get(i + 1)?.find((id) => firstLineOf(id, i + 1))"
        @click="byLine.get(i + 1)?.[0] && emit('span-click', byLine.get(i + 1)![0]!)"
      >
        <span class="num">{{ i + 1 }}</span><code>{{ line || ' ' }}</code>
      </li>
    </ol>
    <p v-else class="empty">This source has no files.</p>
  </div>
</template>

<style scoped>
.latex {
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  overflow: hidden;
}

.tabs {
  display: flex;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface-muted);
}

.tab {
  font: inherit;
  font-size: var(--pn-text-xs);
  font-family: var(--pn-font-mono);
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 0;
  background: none;
  cursor: pointer;
  color: var(--pn-text-muted);
}

.tab[aria-selected='true'] {
  background: var(--pn-surface);
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-accent);
}

.lines {
  list-style: none;
  margin: 0;
  padding: var(--pn-space-2) 0;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  overflow-x: auto;
}

.line {
  display: flex;
  cursor: pointer;
  white-space: pre;
}

.line.marked {
  background: var(--pn-accent-soft);
}

.line.marked[data-tint='signal'] {
  background: var(--pn-signal-soft);
}

.line.marked[data-tint='warn'] {
  background: var(--pn-warn-soft);
}

.line.marked[data-tint='danger'],
.line.marked[data-status='unverified'] {
  background: var(--pn-danger-soft);
}

/* Only hollow marks on the line: its code underlined in pencil. */
.line.marked[data-hollow] code {
  text-decoration: underline dashed var(--pn-graphite) 1px;
  text-underline-offset: 3px;
}

.line.focused {
  background: var(--pn-hl-on);
}

.num {
  flex: none;
  width: 48px;
  padding-right: var(--pn-space-3);
  text-align: right;
  color: var(--pn-text-faint);
  user-select: none;
}

code {
  background: none;
  padding: 0;
}

.empty {
  padding: var(--pn-space-4);
  color: var(--pn-text-muted);
}
</style>
