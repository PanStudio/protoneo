<script setup lang="ts">
// One rail for a run's lifecycle (spec 08, section 7). Done stages are ink,
// the running stage marches, a stage waiting for you is outlined in ink, a
// failed stage is filled with danger and says why. Narrow containers show
// "Stage 6 of 9 · Debate" over a segmented bar.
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

const props = withDefaults(defineProps<{ stages: readonly Stage[]; label?: string; selected?: string | null }>(), {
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
  <nav class="pn-rail" :aria-label="label">
    <p v-if="current" class="summary" aria-hidden="true">
      <span class="pn-num">Stage {{ currentIndex + 1 }} of {{ stages.length }}</span> · <b>{{ current.label }}</b>
      <span v-if="current.detail" class="detail"> · {{ current.detail }}</span>
    </p>
    <ol class="list">
      <li
        v-for="(s, i) in stages"
        :key="s.id"
        :class="['stage', `is-${s.state}`, `by-${s.owner}`, { 'is-selected': selected === s.id }]"
        :aria-current="i === currentIndex ? 'step' : undefined"
      >
        <button type="button" class="hit" @click="emit('select', s.id)">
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
  margin-bottom: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.summary b {
  color: var(--pn-text);
  font-weight: 600;
}

.list {
  display: flex;
  gap: 2px;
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
  gap: var(--pn-space-1);
  width: 100%;
  padding: 0 0 var(--pn-space-1);
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.bar {
  display: block;
  height: 8px;
  border: 1px solid var(--pn-border-strong);
  background-color: var(--pn-surface);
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
  width: 8px;
  height: 8px;
  background: var(--pn-hatch);
  background-color: transparent;
}

.by-human .owner {
  background: var(--pn-own-you);
}

.detail {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-text-faint);
}

.is-done .bar {
  border-color: var(--pn-text);
  background: var(--pn-text);
}

.is-done .name {
  color: var(--pn-text);
}

.is-running .bar {
  border-color: var(--pn-own-panel);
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
  border: 2px solid var(--pn-text);
}

.is-waiting .detail {
  color: var(--pn-text);
}

.is-failed .bar {
  border-color: var(--pn-danger);
  background: var(--pn-danger);
}

.is-failed .detail {
  color: var(--pn-danger);
  white-space: normal;
}

.is-skipped .bar {
  border-color: var(--pn-border);
  background: linear-gradient(to top right, transparent calc(50% - 0.5px), var(--pn-border-strong) 50%, transparent calc(50% + 0.5px));
}

.is-skipped .name {
  text-decoration: line-through;
  color: var(--pn-text-faint);
}

.is-queued .bar {
  border-color: var(--pn-border);
}

.is-selected .name {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.hit:hover .name {
  color: var(--pn-text);
}

@container (max-width: 640px) {
  .summary {
    display: block;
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
