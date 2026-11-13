<script setup lang="ts">
// Whether a model likely wrote the prose, as a hint for the human reader. A
// statement by the authors decides it; otherwise patterns that recur across the
// whole text do, capped below certainty. Nothing in a review reads this, and AI
// use is never a fault: it tells the reader what the authors already shared.
import { computed } from 'vue'
import PBadge, { type BadgeTone } from '../ui/PBadge.vue'
import PEmpty from '../ui/PEmpty.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import { BAND_LABEL, type AiTextStore } from './aitext'
import type { AiTextReport } from './types'

const props = defineProps<{ store: AiTextStore }>()
const emit = defineEmits<{ span: [spanId: string] }>()

const TONE: Record<AiTextReport['band'], BadgeTone> = { ai_stated: 'warn', ai_typical: 'warn', mixed: 'neutral', human_typical: 'ok' }
const report = computed(() => props.store.report)
const statements = computed(() => report.value?.disclosure.statements ?? [])
const signals = computed(() => [...(report.value?.signals ?? [])].sort((a, b) => b.strength - a.strength))
const sections = computed(() => (report.value?.sections ?? []).filter((s) => s.likelihood != null))
const pct = (n: number) => `${Math.round(Math.max(0, Math.min(1, n)) * 100)}%`
const where = (page: number | null | undefined) => (page == null ? '' : `p. ${page}`)
</script>

<template>
  <div class="ai-text">
    <PSkeleton v-if="store.status === 'loading' || store.status === 'idle'" :lines="6" />
    <PEmpty v-else-if="!report" title="No estimate" icon="mark">{{ store.error ?? 'The estimate is computed once the source is parsed.' }}</PEmpty>
    <template v-else>
      <header class="head">
        <div class="verdict">
          <span class="num">{{ report.likelihood }}<span class="of">/100</span></span>
          <div class="what">
            <PBadge :tone="TONE[report.band]">{{ BAND_LABEL[report.band] }}</PBadge>
            <span class="pn-faint">{{ report.confidence }} confidence · {{ report.basis === 'statement' ? 'from the authors’ statement' : 'from writing patterns' }}</span>
          </div>
        </div>
        <div class="meter" role="meter" :aria-valuenow="report.likelihood" aria-valuemin="0" aria-valuemax="100" aria-label="Likelihood the prose is AI-written">
          <span :style="{ width: `${report.likelihood}%` }" />
          <i class="ceiling" :style="{ left: `${report.style_ceiling}%` }" :title="`Patterns alone never pass ${report.style_ceiling}`" />
        </div>
        <p class="summary">{{ report.summary }}</p>
        <p class="pn-faint fine">A hint for you, never an input to the review or a score. {{ report.words.toLocaleString() }} words read; patterns recur in {{ report.sections_recurring }} of {{ report.sections_measured }} sections.</p>
      </header>

      <section v-if="statements.length" class="block">
        <h3>What the authors state</h3>
        <ul class="list">
          <li v-for="(s, i) in statements" :key="i">
            <button type="button" class="quote" @click="emit('span', s.span_id)">
              <q>{{ s.quote }}</q>
              <span class="pn-faint">{{ where(s.page) }}<template v-if="s.scopes.length"> · {{ s.denies ? 'denies' : 'covers' }} {{ s.scopes.join(', ') }}</template><template v-if="s.vendors.length"> · {{ s.vendors.join(', ') }}</template></span>
            </button>
          </li>
        </ul>
      </section>

      <section v-if="signals.length" class="block">
        <h3>Patterns, over the whole text</h3>
        <ul class="signals">
          <li v-for="s in signals" :key="s.name" class="signal">
            <span class="label">{{ s.label }}</span>
            <span class="bar" aria-hidden="true"><span :style="{ width: pct(s.strength) }" /></span>
            <span class="val pn-faint">{{ s.unit === 'per 1k words' ? `${s.value}/1k` : s.value }}</span>
            <span v-if="s.examples.length" class="ex pn-faint">{{ s.examples.join(' · ') }}</span>
          </li>
        </ul>
        <p class="pn-faint fine">Each bar runs from typical human academic prose (empty) to typical model prose (full). One pattern proves nothing; the same patterns in every section is what a person rarely writes.</p>
      </section>

      <section v-if="sections.length" class="block">
        <h3>By section</h3>
        <ul class="sections">
          <li v-for="s in sections" :key="s.span_id">
            <button type="button" class="sec" @click="emit('span', s.span_id)">
              <span class="title">{{ s.title }}</span>
              <span class="heat" aria-hidden="true"><span :style="{ width: `${s.likelihood}%` }" :class="{ hot: (s.likelihood ?? 0) >= 55, warm: (s.likelihood ?? 0) >= 35 }" /></span>
              <span class="val pn-faint">{{ s.likelihood }}</span>
            </button>
          </li>
        </ul>
      </section>

      <section v-if="report.passages.length" class="block">
        <h3>Densest passages</h3>
        <ul class="list">
          <li v-for="p in report.passages.slice(0, 12)" :key="p.span_id">
            <button type="button" class="quote" @click="emit('span', p.span_id)">
              <span class="markers">{{ p.markers.slice(0, 5).join(' · ') }}</span>
              <span class="pn-faint">{{ where(p.page) }} · {{ p.density }} per 100 words</span>
            </button>
          </li>
        </ul>
      </section>

      <section v-if="report.limits.length" class="block">
        <h3>Limits</h3>
        <ul class="limits pn-faint">
          <li v-for="(l, i) in report.limits" :key="i">{{ l }}</li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.ai-text {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  padding: var(--pn-space-4);
  font-size: var(--pn-text-sm);
  min-width: 0;
}

.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.verdict {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
}

.num {
  font: 600 var(--pn-text-2xl) / 1 var(--pn-font-display);
  font-variant-numeric: tabular-nums;
}

.of {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.what {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  font-size: var(--pn-text-xs);
}

.meter {
  position: relative;
  height: 6px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-border);
}

.meter > span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--pn-ok), var(--pn-warn));
}

.ceiling {
  position: absolute;
  top: -3px;
  bottom: -3px;
  width: 1px;
  background: var(--pn-text-faint);
}

.summary {
  line-height: 1.5;
}

.fine {
  font-size: var(--pn-text-xs);
  line-height: 1.5;
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

h3 {
  font: 500 var(--pn-label-size) / 1.2 var(--pn-font);
  color: var(--pn-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
}

.list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.quote,
.sec {
  all: unset;
  box-sizing: border-box;
  display: flex;
  width: 100%;
  cursor: pointer;
  border-radius: var(--pn-radius-sm);
  transition: background var(--pn-dur-1) var(--pn-ease);
}

.quote {
  flex-direction: column;
  gap: 2px;
  padding: 6px 8px;
  font-size: var(--pn-text-xs);
}

.quote q {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.quote:hover,
.sec:hover {
  background: var(--pn-surface-muted);
}

.quote:focus-visible,
.sec:focus-visible {
  outline: var(--pn-focus-ring);
}

.markers {
  color: var(--pn-text);
}

.signals {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px max-content;
  gap: 6px 10px;
  align-items: center;
  font-size: var(--pn-text-xs);
}

.signal {
  display: contents;
}

.signal .ex {
  grid-column: 1 / -1;
  margin: -3px 0 3px;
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
  background: var(--pn-text-faint);
}

.heat > span.warm {
  background: var(--pn-signal);
}

.heat > span.hot {
  background: var(--pn-warn);
}

.val {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.sections {
  display: flex;
  flex-direction: column;
}

.sec {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px 2.5ch;
  gap: 10px;
  align-items: center;
  padding: 5px 8px;
  font-size: var(--pn-text-xs);
}

.sec .title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.limits {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-xs);
  line-height: 1.5;
}
</style>
