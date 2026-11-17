<script setup lang="ts">
// What the style-pattern signal rests on, folded under it: the patterns over the
// whole text, each section's signal, the densest passages and the tool's own
// limits. Each opens on demand, so the hint itself stays one card.
import { computed } from 'vue'
import type { AiTextReport } from './types'

const props = defineProps<{ report: AiTextReport }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const signals = computed(() => [...props.report.signals].sort((a, b) => b.strength - a.strength))
const sections = computed(() => props.report.sections.filter((s) => s.likelihood != null))
const pct = (n: number) => `${Math.round(Math.max(0, Math.min(1, n)) * 100)}%`
const where = (page: number | null | undefined) => (page == null ? '' : `p. ${page}`)
</script>

<template>
  <div class="detail">
    <details v-if="signals.length" class="fold">
      <summary>Patterns over the whole text <span class="n">{{ signals.length }}</span></summary>
      <ul class="signals">
        <li v-for="s in signals" :key="s.name" class="signal">
          <span class="label">{{ s.label }}</span>
          <span class="bar" aria-hidden="true"><span :style="{ width: pct(s.strength) }" /></span>
          <span class="val">{{ s.unit === 'per 1k words' ? `${s.value}/1k` : s.value }}</span>
          <span v-if="s.examples.length" class="ex">{{ s.examples.join(' · ') }}</span>
        </li>
      </ul>
      <p class="fine">Each bar runs from typical human academic prose (empty) to typical model prose (full). One pattern proves nothing; the same patterns in every section is what a person rarely writes.</p>
    </details>

    <details v-if="sections.length" class="fold">
      <summary>Section style-pattern signal <span class="n">{{ sections.length }}</span></summary>
      <ul class="sections">
        <li v-for="s in sections" :key="s.span_id">
          <button type="button" class="sec" @click="emit('span', s.span_id)">
            <span class="title">{{ s.title }}</span>
            <span class="heat" aria-hidden="true"><span :style="{ width: `${s.likelihood}%` }" /></span>
            <span class="val">{{ s.likelihood }}</span>
          </button>
        </li>
      </ul>
    </details>

    <details v-if="report.passages.length" class="fold">
      <summary>Densest passages <span class="n">{{ report.passages.length }}</span></summary>
      <ul class="list">
        <li v-for="p in report.passages.slice(0, 12)" :key="p.span_id">
          <button type="button" class="passage" @click="emit('span', p.span_id)">
            <span class="markers">{{ p.markers.slice(0, 5).join(' · ') }}</span>
            <span class="fine">{{ where(p.page) }} · {{ p.density }} per 100 words</span>
          </button>
        </li>
      </ul>
    </details>

    <details v-if="report.limits.length" class="fold">
      <summary>What the check cannot tell <span class="n">{{ report.limits.length }}</span></summary>
      <ul class="limits">
        <li v-for="(l, i) in report.limits" :key="i">{{ l }}</li>
      </ul>
    </details>
  </div>
</template>

<style scoped>
.detail {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-xs);
  color: var(--pn-pencil-text);
}

.fold {
  border-bottom: 1px solid var(--pn-border);
}

summary {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: 40px;
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  cursor: pointer;
}

.n {
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
}

.fold[open] > :last-child {
  margin-bottom: var(--pn-space-3);
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
}

.fine {
  margin: var(--pn-space-2) 0 0;
  color: var(--pn-text-faint);
  line-height: 1.5;
}

.signals {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px max-content;
  gap: 6px 10px;
  align-items: center;
}

.signal {
  display: contents;
}

.signal .ex {
  grid-column: 1 / -1;
  margin: -3px 0 3px;
  color: var(--pn-text-faint);
  overflow-wrap: anywhere;
}

.bar,
.heat {
  height: 4px;
  border-radius: 2px;
  background: var(--pn-border);
  overflow: hidden;
}

.bar > span,
.heat > span {
  display: block;
  height: 100%;
  background: var(--pn-graphite);
}

.val {
  color: var(--pn-text-faint);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.sec,
.passage {
  all: unset;
  box-sizing: border-box;
  width: 100%;
  border-radius: var(--pn-radius-sm);
  cursor: pointer;
}

.sec {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px 2.5ch;
  gap: 10px;
  align-items: center;
  padding: 5px 6px;
}

.sec .title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.passage {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px;
}

.passage .fine {
  margin: 0;
}

.markers {
  color: var(--pn-text);
}

.sec:hover,
.passage:hover {
  background: var(--pn-surface-muted);
}

.sec:focus-visible,
.passage:focus-visible {
  outline: var(--pn-focus-ring);
}

.limits {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-left: var(--pn-space-3);
  line-height: 1.5;
  list-style: disc;
}
</style>
