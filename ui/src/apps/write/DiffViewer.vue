<script setup lang="ts">
// The writer's edit to the manuscript, as lines struck and lines written. The
// manuscript's own lines keep their place; each hunk opens with the line it
// starts on and the heading it sits under. A long edit folds after `fold` lines.
import { computed, ref, useId } from 'vue'
import { parseDiff } from './diff'

const props = withDefaults(defineProps<{ diffText: string; changedFiles: readonly string[]; fold?: number }>(), { fold: 14 })

interface Row {
  kind: 'hunk' | 'add' | 'remove' | 'context'
  text: string
  /** The line's number in the edited file; struck lines have none. */
  n: number | null
}

const files = computed(() =>
  parseDiff(props.diffText).map((file) => {
    const rows: Row[] = []
    let next = 0
    for (const line of file.lines) {
      if (line.kind === 'header') continue
      if (line.kind === 'hunk') {
        const m = /^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@ ?(.*)$/.exec(line.text)
        next = m ? Number(m[1]) : next
        rows.push({ kind: 'hunk', text: m ? `Line ${m[1]}${m[2] ? ` · ${m[2].trim()}` : ''}` : line.text, n: null })
        continue
      }
      const text = line.text.slice(1)
      if (line.kind === 'remove') rows.push({ kind: 'remove', text, n: null })
      else rows.push({ kind: line.kind, text, n: next++ })
    }
    while (rows.at(-1)?.kind === 'context' && !rows.at(-1)!.text.trim()) rows.pop()
    return {
      path: file.path,
      rows,
      added: rows.filter((r) => r.kind === 'add').length,
      removed: rows.filter((r) => r.kind === 'remove').length,
    }
  }),
)
const total = computed(() => files.value.reduce((n, f) => n + f.rows.length, 0))
const open = ref(false)
const folds = computed(() => props.fold > 0 && total.value > props.fold + 4)
const id = useId()

/** Each file's rows, cut so the folded view shows `fold` lines in all. */
const shown = computed(() => {
  let left = open.value || !folds.value ? Infinity : props.fold
  return files.value.map((f) => {
    const rows = f.rows.slice(0, Math.max(0, left))
    left -= rows.length
    return { ...f, rows }
  })
})
const SIGN: Record<Row['kind'], string> = { add: '+', remove: '−', context: '', hunk: '' }
const SPOKEN: Record<Row['kind'], string> = { add: 'Written: ', remove: 'Struck: ', context: '', hunk: '' }
</script>

<template>
  <div class="diff">
    <p v-if="!files.length && changedFiles.length" class="none">
      Changed {{ changedFiles.join(', ') }}. The text of the change could not be shown.
    </p>
    <div v-else :id="id" :class="['files', { folded: folds && !open }]">
      <section v-for="file in shown" :key="file.path" class="file" :aria-label="`Changes in ${file.path}`">
        <header class="file-head">
          <span class="path">{{ file.path }}</span>
          <span class="count pn-num"><span class="plus">+{{ file.added }}</span> <span class="minus">−{{ file.removed }}</span></span>
        </header>
        <ol class="rows">
          <li v-for="(row, i) in file.rows" :key="i" :class="['row', row.kind]">
            <template v-if="row.kind === 'hunk'"><span class="where">{{ row.text }}</span></template>
            <template v-else>
              <span class="n pn-num" aria-hidden="true">{{ row.n ?? '' }}</span>
              <span class="sign" aria-hidden="true">{{ SIGN[row.kind] }}</span>
              <span v-if="!row.text.trim()" class="t blank"><span v-if="SPOKEN[row.kind]" class="pn-sr-only">{{ SPOKEN[row.kind] }}a blank line</span>{{ row.text || ' ' }}</span>
              <span v-else class="t"><span v-if="SPOKEN[row.kind]" class="pn-sr-only">{{ SPOKEN[row.kind] }}</span>{{ row.text }}</span>
            </template>
          </li>
        </ol>
      </section>
    </div>
    <button v-if="folds" type="button" class="more" :aria-expanded="open" :aria-controls="id" @click="open = !open">
      {{ open ? 'Fold the edit' : `Show all ${total} lines` }}
    </button>
  </div>
</template>

<style scoped>
.diff {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
}

.files {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.file {
  position: relative;
  min-width: 0;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface);
  overflow: hidden;
}

.file-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: 6px var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-xs);
}

.path {
  font-family: var(--pn-font-mono);
  overflow-wrap: anywhere;
}

.count {
  white-space: nowrap;
  color: var(--pn-text-faint);
}

.plus {
  color: var(--pn-ok);
}

.minus {
  color: var(--pn-danger);
}

.rows {
  margin: 0;
  padding: 4px 0;
  list-style: none;
  font: var(--pn-text-xs) / 1.6 var(--pn-font-mono);
}

/* A line: its number in the edited file, its sign, its words, wrapped. */
.row {
  display: grid;
  grid-template-columns: 4ch 2ch minmax(0, 1fr);
  padding-right: var(--pn-space-3);
}

.n {
  padding-right: 1ch;
  text-align: right;
  color: var(--pn-text-faint);
  user-select: none;
}

.sign {
  text-align: center;
  user-select: none;
}

.t {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.row.context .t {
  color: var(--pn-text-muted);
}

.row.add {
  background: var(--pn-ok-soft);
}

.row.add .sign {
  color: var(--pn-ok);
}

.row.remove {
  background: var(--pn-danger-soft);
}

.row.remove .sign {
  color: var(--pn-danger);
}

.row.remove .t {
  text-decoration: line-through;
  text-decoration-thickness: 1px;
  text-decoration-color: color-mix(in oklab, var(--pn-danger) 55%, transparent);
}

/* A struck blank line would draw a lone dash beside its sign. */
.row.remove .t.blank {
  text-decoration: none;
}

.row.hunk {
  display: block;
  margin-top: 4px;
  padding: 2px var(--pn-space-3);
  color: var(--pn-text-faint);
  font-family: var(--pn-font);
}

.row.hunk:first-child {
  margin-top: 0;
}

/* Folded: a dashed cut, so the edit reads as continuing below. */
.files.folded .file:last-child {
  border-bottom-style: dashed;
  border-bottom-left-radius: 0;
  border-bottom-right-radius: 0;
}

.more {
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.more:hover {
  color: var(--pn-text);
}

.none {
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}
</style>
