<script setup lang="ts">
// One rail for a run's lifecycle (spec 08, section 7). Done stages are ink,
// the running stage marches, a stage waiting for you is outlined in ink, a
// failed stage is filled with danger and says why. Narrow containers show
// "Stage 6 of 9 · Debate" over a segmented bar. `compact` is that same meter
// on one line, for a workspace bar: the words, then the ticks.
import { computed } from 'vue'

export type StageOwner = 'machine' | 'human'
export type StageState = 'done' | 'running' | 'waiting' | 'queued' | 'failed' | 'skipped'

export interface Stage {
  id: string
  label: string
  owner: StageOwner
  state: StageState
  /** Running progress ("3 of 5 seats"), the wait ("Waiting for you") or the failure reason. */
  detail?: string | null
}

const props = withDefaults(defineProps<{ stages: readonly Stage[]; label?: string; selected?: string | null; compact?: boolean }>(), {
  label: 'Stages',
  selected: null,
})
const emit = defineEmits<{ select: [id: string] }>()

const stateWords: Record<StageState, string> = {
  done: 'Done',
  running: 'Running',
  waiting: 'Waiting for you',
  queued: 'Not started',
  failed: 'Stopped',
  skipped: 'Skipped',
}

const currentIndex = computed(() => {
  const active = props.stages.findIndex((s) => s.state === 'running' || s.state === 'waiting' || s.state === 'failed')
  if (active >= 0) return active
  let last = -1
  props.stages.forEach((s, i) => {
    if (s.state === 'done') last = i
  })
  return Math.max(last, 0)
})
const current = computed(() => props.stages[currentIndex.value])
</script>

<template>
  <nav :class="['pn-rail', { compact }]" :aria-label="label">
    <p v-if="current" class="summary" aria-hidden="true">
      <span class="step pn-num">Stage {{ currentIndex + 1 }} of {{ stages.length }}</span>
      <b :class="`by-${current.owner}`"><span class="owner" />{{ current.label }}</b>
      <span v-if="current.detail" class="detail">{{ current.detail }}</span>
      <span v-else-if="current.state === 'waiting'" class="detail">Waiting for you</span>
    </p>
    <ol class="list">
      <li
        v-for="(s, i) in stages"
        :key="s.id"
        :class="['stage', `is-${s.state}`, `by-${s.owner}`, { 'is-selected': selected === s.id }]"
        :aria-current="i === currentIndex ? 'step' : undefined"
      >
        <button type="button" class="hit" :title="`${s.label} · ${stateWords[s.state]}`" @click="emit('select', s.id)">
          <span :class="['bar', { 'pn-march': s.state === 'running' }]" aria-hidden="true" />
          <span class="name">
            <span class="owner" aria-hidden="true" />{{ s.label }}
          </span>
          <span class="pn-sr-only">{{ s.owner === 'human' ? 'Yours' : 'Machine' }}, {{ stateWords[s.state] }}.</span>
          <span v-if="s.detail && s.state !== 'done' && s.state !== 'queued'" class="detail">{{ s.detail }}</span>
          <span v-else-if="s.state === 'waiting'" class="detail">Waiting for you</span>
        </button>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.pn-rail {
  container-type: inline-size;
  min-width: 0;
}

.summary {
  display: none;
  align-items: baseline;
  gap: 10px;
  margin-bottom: var(--pn-space-2);
  font-size: 13px;
  color: var(--pn-text-muted);
  white-space: nowrap;
  min-width: 0;
}

.summary b {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text);
  font-weight: 600;
}

.summary .step {
  font-stretch: 92%;
  color: var(--pn-text-faint);
}

.summary .detail {
  margin: 0;
  font-size: 13px;
}

.compact {
  container-type: normal;
  display: flex;
  align-items: center;
  gap: var(--pn-space-4);
}

.compact .summary {
  display: flex;
  margin: 0;
}

.compact .list {
  flex: none;
  width: 150px;
  gap: 2px;
}

.compact .name,
.compact .hit > .detail {
  display: none;
}

.compact .hit {
  padding: 8px 0;
}

.list {
  display: flex;
  gap: 3px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.stage {
  flex: 1 1 0;
  min-width: 0;
}

.hit {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
  padding: 0 0 var(--pn-space-1);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  font: 400 13px / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

/* The bar is the stage's ink: muted once done, hatched and marching while the
   machine works, solid while it waits for you. */
.bar {
  display: block;
  height: 4px;
  border-radius: 2px;
  background-color: var(--pn-border);
  transition: background-color var(--pn-dur-2) var(--pn-ease);
}

.name {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Owner glyph: a solid square for your stages, a hatched one for machine stages. */
.owner {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 1px;
  background: var(--pn-hatch-fine);
  background-color: transparent;
  opacity: 0.8;
}

.by-human .owner {
  background: var(--pn-own-you);
}

.detail {
  margin-top: -3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12.5px;
  color: var(--pn-text-faint);
}

.is-done .bar {
  background: var(--pn-text-faint);
}

.is-done .name {
  color: var(--pn-text-muted);
}

.is-running .bar {
  height: 6px;
  margin-top: -1px;
  margin-bottom: -1px;
  background-color: transparent;
  outline: 1px solid var(--pn-own-panel);
  outline-offset: -1px;
}

.is-running .name,
.is-waiting .name,
.is-failed .name {
  color: var(--pn-text);
  font-weight: 600;
}

.is-running .detail {
  color: var(--pn-text-muted);
}

.is-waiting .bar {
  background: var(--pn-own-you);
}

.is-waiting .detail {
  color: var(--pn-text-muted);
}

.is-failed .bar {
  background: var(--pn-danger);
}

.is-failed .detail {
  color: var(--pn-danger);
  white-space: normal;
}

.is-skipped .bar {
  background: repeating-linear-gradient(90deg, var(--pn-border-strong) 0 3px, transparent 3px 6px);
}

.is-skipped .name {
  text-decoration: line-through;
  color: var(--pn-text-faint);
}

.is-selected .name {
  color: var(--pn-text);
}

.is-selected .bar {
  box-shadow: 0 0 0 2px var(--pn-bg), 0 0 0 3px var(--pn-border-strong);
}

.hit:hover .name {
  color: var(--pn-text);
}

@container (max-width: 640px) {
  .summary {
    display: flex;
  }

  .name,
  .detail {
    display: none;
  }

  .hit {
    padding: 0;
  }
}
</style>
