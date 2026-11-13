<script setup lang="ts">
// The route (spec 09, path): the pipeline as legs you walk, each leg a view of
// the work. Machine stops are circles in pencil; your checkpoints are diamonds
// in ink. The leg that waits on you says so in ink and its stop breathes; the
// leg you are looking at is underlined in ink. It replaces a tab strip and a
// stage meter with one line that answers "where am I, and whose turn is it".
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { Stage, StageState } from './PStageRail.vue'

export interface RouteLeg {
  id: string
  label: string
  /** A leg with no stops is a place beside the path (a log, a record): no pips, no track. */
  stages: readonly Stage[]
  /** Words under the name instead of the leg's state. */
  detail?: string | null
}

const props = withDefaults(defineProps<{ legs: readonly RouteLeg[]; modelValue?: string | null; label?: string }>(), {
  modelValue: null,
  label: 'Route',
})
const emit = defineEmits<{ 'update:modelValue': [id: string] }>()
const list = ref<HTMLOListElement | null>(null)

// On a narrow screen the legs scroll sideways; the one you are on stays in sight.
function reveal(): void {
  const el = list.value
  const on = el?.querySelector<HTMLElement>('.leg.on')
  if (!el || !on || el.scrollWidth <= el.clientWidth) return
  const left = on.offsetLeft
  if (left < el.scrollLeft || left + on.offsetWidth > el.scrollLeft + el.clientWidth) el.scrollTo({ left: Math.max(left - 12, 0) })
}
onMounted(reveal)
watch(() => props.modelValue, () => void nextTick(reveal))

const WORDS: Record<StageState, string> = {
  done: 'Done',
  running: 'At work',
  waiting: 'Waiting on you',
  queued: 'Not yet',
  failed: 'Stopped',
  skipped: 'Skipped',
}

function legState(stages: readonly Stage[]): StageState {
  for (const s of ['failed', 'waiting', 'running'] as const) if (stages.some((x) => x.state === s)) return s
  if (stages.length && stages.every((x) => x.state === 'done' || x.state === 'skipped')) return stages.every((x) => x.state === 'skipped') ? 'skipped' : 'done'
  return 'queued'
}

const view = computed(() =>
  props.legs.map((leg) => {
    const aside = !leg.stages.length
    const state = legState(leg.stages)
    const lead = leg.stages.find((s) => s.state === state)
    // Partly walked with nothing at work: say how far, not that a machine is busy.
    const walked = leg.stages.filter((s) => s.state === 'done' || s.state === 'skipped').length
    const word = state === 'queued' && walked ? `${walked} of ${leg.stages.length} done` : WORDS[state]
    const detail = leg.detail ?? (aside ? '' : state === 'done' || state === 'queued' || state === 'skipped' ? word : (lead?.detail ?? word))
    const spoken = leg.stages.map((s) => `${s.label}, ${WORDS[s.state].toLowerCase()}`).join('; ')
    return { ...leg, aside, state: aside ? 'aside' : state, detail, spoken }
  }),
)

function move(event: KeyboardEvent, index: number): void {
  const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
  if (!step) return
  event.preventDefault()
  const buttons = (event.currentTarget as HTMLElement).closest('ol')?.querySelectorAll<HTMLButtonElement>('button.hit')
  buttons?.[(index + step + props.legs.length) % props.legs.length]?.focus()
}
</script>

<template>
  <nav class="pn-route" :aria-label="label">
    <ol ref="list" class="legs">
      <li v-for="(leg, i) in view" :key="leg.id" :class="['leg', `is-${leg.state}`, { on: leg.id === modelValue }]">
        <button type="button" class="hit" :aria-current="leg.id === modelValue ? 'page' : undefined" @click="emit('update:modelValue', leg.id)" @keydown="move($event, i)">
          <span v-if="leg.aside" class="pips aside" aria-hidden="true"><span class="pip aside" /></span>
          <span v-else class="pips" aria-hidden="true">
            <span
              v-for="s in leg.stages"
              :key="s.id"
              :class="['pip', s.owner, `is-${s.state}`, { 'pn-waiting-ring': s.state === 'waiting' }]"
              :title="`${s.label}: ${s.detail ?? WORDS[s.state]}`"
            />
          </span>
          <span class="name">{{ leg.label }}</span>
          <span class="state">{{ leg.detail }}</span>
          <span v-if="leg.spoken" class="pn-sr-only">{{ leg.spoken }}</span>
        </button>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.pn-route {
  container: route / inline-size;
  min-width: 0;
}

.legs {
  position: relative;
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.leg {
  position: relative;
  min-width: 0;
}

/* The track: pencil dashes ahead of you, a solid line behind. */
.leg::before {
  content: '';
  position: absolute;
  top: 19px;
  left: 0;
  right: 0;
  border-top: 1.5px dashed var(--pn-pencil-line);
}

.leg.is-aside::before {
  display: none;
}

.leg.is-aside {
  padding-left: var(--pn-space-4);
  box-shadow: inset 1px 0 0 var(--pn-border);
}

.pip.aside {
  width: 12px;
  height: 9px;
  border-radius: 1.5px;
  background: repeating-linear-gradient(var(--pn-text-faint) 0 1.5px, transparent 1.5px 3.5px);
  box-shadow: none;
}

.leg.is-done::before,
.leg.is-skipped::before {
  border-top-style: solid;
  border-top-color: var(--pn-graphite);
}

.hit {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  width: 100%;
  min-height: 72px;
  padding: 13px var(--pn-space-3) 10px 0;
  border: 0;
  border-bottom: 3px solid transparent;
  background: none;
  font: inherit;
  text-align: left;
  color: var(--pn-text-muted);
  cursor: pointer;
  transition:
    color var(--pn-dur-1) var(--pn-ease),
    border-color var(--pn-dur-2) var(--pn-ease);
}

.hit:hover {
  color: var(--pn-text);
  border-bottom-color: var(--pn-border-strong);
}

.hit:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: -2px;
  border-radius: var(--pn-radius);
}

.on .hit {
  color: var(--pn-text);
  border-bottom-color: var(--pn-ink);
}

.pips {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  height: 14px;
  margin-bottom: 6px;
  padding-right: 6px;
  background: var(--pn-bg);
}

.pip {
  width: 11px;
  height: 11px;
  flex: none;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1.5px var(--pn-pencil-line);
  background: var(--pn-bg);
}

.pip.human {
  width: 10px;
  height: 10px;
  border-radius: 2px;
  transform: rotate(45deg);
  box-shadow: inset 0 0 0 1.5px var(--pn-ink-line);
}

.pip.is-done {
  background: var(--pn-graphite);
  box-shadow: none;
}

.pip.human.is-done {
  background: var(--pn-ink);
}

.pip.is-running {
  background: var(--pn-hatch-fine);
  background-size: 6px 6px;
  box-shadow: inset 0 0 0 1.5px var(--pn-graphite);
  animation: pn-route-march 900ms linear infinite;
}

.pip.is-waiting {
  background: var(--pn-bg);
  box-shadow: inset 0 0 0 2.5px var(--pn-ink);
}

.pip.is-failed {
  background: var(--pn-danger);
  box-shadow: none;
}

.pip.is-skipped {
  background: linear-gradient(var(--pn-graphite), var(--pn-graphite)) center / 7px 1.5px no-repeat var(--pn-bg);
}

.name {
  font-size: var(--pn-text-sm);
  font-weight: 650;
  line-height: 1.2;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

.on .name {
  color: var(--pn-ink);
}

.state {
  font-size: var(--pn-text-xs);
  line-height: 1.25;
  color: var(--pn-text-faint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

.is-waiting .state {
  color: var(--pn-ink);
  font-weight: 650;
}

.is-failed .state {
  color: var(--pn-danger);
}

@container route (max-width: 640px) {
  .legs {
    grid-auto-columns: minmax(112px, 1fr);
    overflow-x: auto;
    scroll-snap-type: x proximity;
    scrollbar-width: none;
  }

  .leg {
    scroll-snap-align: start;
  }
}

@keyframes pn-route-march {
  to {
    background-position: 6px 0;
  }
}
</style>
