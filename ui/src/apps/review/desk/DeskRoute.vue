<script setup lang="ts">
// The route as one quiet line under the title (spec 09, path): each leg is a view
// of this paper, with its stops as pips. Machine stops are circles in pencil, your
// checkpoints diamonds in ink. The leg you look at is underlined in ink; the one
// that waits on you says so in ink. Actions about the whole review ride at its end.
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { STAGE_WORDS, type DeskLeg } from './route'

const props = defineProps<{ legs: readonly DeskLeg[] }>()
const model = defineModel<string>({ required: true })
const list = ref<HTMLOListElement | null>(null)

// On a narrow screen the legs scroll sideways; the one you are on stays in sight,
// and an edge with more beyond it fades, so the route does not seem to end there.
const more = reactive({ start: false, end: false })
function edges(): void {
  const el = list.value
  if (!el) return
  more.start = el.scrollLeft > 2
  more.end = el.scrollLeft + el.clientWidth < el.scrollWidth - 2
}
function reveal(): void {
  const el = list.value
  const on = el?.querySelector<HTMLElement>('.leg.on')
  if (!el || !on || el.scrollWidth <= el.clientWidth) return edges()
  if (on.offsetLeft < el.scrollLeft || on.offsetLeft + on.offsetWidth > el.scrollLeft + el.clientWidth) el.scrollTo({ left: Math.max(on.offsetLeft - 12, 0) })
  edges()
}
const sized = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(edges)
// Measured in the next frame, with the page's own layout, rather than forcing one as the route mounts.
let frame = 0
onMounted(() => {
  frame = requestAnimationFrame(reveal)
  if (list.value) sized?.observe(list.value)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  sized?.disconnect()
})
watch(model, () => void nextTick(reveal))
watch(() => props.legs, () => void nextTick(edges))

function step(event: KeyboardEvent): void {
  const by = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
  if (!by) return
  event.preventDefault()
  const buttons = [...(list.value?.querySelectorAll<HTMLButtonElement>('button.hit') ?? [])]
  const at = buttons.indexOf(event.currentTarget as HTMLButtonElement)
  buttons[(at + by + buttons.length) % buttons.length]?.focus()
}
</script>

<template>
  <div class="desk-route">
    <nav class="way" aria-label="Views of this paper, along its route">
      <ol ref="list" :class="['legs', { 'more-start': more.start, 'more-end': more.end }]" @scroll.passive="edges">
        <li v-for="leg in legs" :key="leg.id" :class="['leg', `is-${leg.state}`, { on: leg.id === model }]">
          <button type="button" class="hit" :aria-current="leg.id === model ? 'page' : undefined" :title="leg.detail" @click="model = leg.id" @keydown="step">
            <span class="pips" aria-hidden="true">
              <span v-if="leg.state === 'aside'" class="pip aside" />
              <span
                v-for="s in leg.stages"
                v-else
                :key="s.id"
                :class="['pip', s.owner, `is-${s.state}`, { 'pn-waiting-ring': s.state === 'waiting' }]"
                :title="`${s.label}: ${s.detail ?? STAGE_WORDS[s.state]}`"
              />
            </span>
            <span class="name">{{ leg.label }}</span>
            <span class="state"><template v-if="leg.brief"><span class="long">{{ leg.detail }}</span><span class="brief">{{ leg.brief }}</span></template><template v-else>{{ leg.detail }}</template></span>
            <span v-if="leg.spoken" class="pn-sr-only">{{ leg.spoken }}</span>
          </button>
        </li>
      </ol>
    </nav>
    <div v-if="$slots.default" class="acts"><slot /></div>
  </div>
</template>

<style scoped>
.desk-route {
  container: desk-route / inline-size;
  display: flex;
  align-items: center;
  gap: var(--pn-space-4);
  min-height: 44px;
}

.way {
  flex: 1 1 auto;
  min-width: 0;
  container: desk-way / inline-size;
}

.legs {
  display: flex;
  align-items: stretch;
  margin: 0;
  padding: 0;
  overflow-x: auto;
  list-style: none;
  scrollbar-width: none;
}

.legs.more-end {
  mask-image: linear-gradient(to right, var(--pn-text) calc(100% - 40px), transparent);
}

.legs.more-start {
  mask-image: linear-gradient(to left, var(--pn-text) calc(100% - 40px), transparent);
}

.legs.more-start.more-end {
  mask-image: linear-gradient(to right, transparent, var(--pn-text) 40px, var(--pn-text) calc(100% - 40px), transparent);
}

.leg {
  display: flex;
  align-items: center;
  flex: none;
}

/* The track between legs: pencil dashes ahead of you, a solid line once reached. */
.leg + .leg::before {
  content: '';
  flex: none;
  width: clamp(12px, 2.4cqw, 36px);
  margin-inline: 2px;
  border-top: 1.5px dashed var(--pn-pencil-line);
}

.leg:not(.is-queued) + .leg:not(.is-queued)::before {
  border-top-style: solid;
  border-top-color: var(--pn-graphite);
}

/* The record stands beside the path, past a hairline, not on it. */
.leg.is-aside {
  margin-left: auto;
  padding-left: var(--pn-space-3);
}

/* Room for its count of events, so the record does not step left once the log is read. */
.leg.is-aside .state {
  min-width: 9ch;
  font-variant-numeric: tabular-nums;
}

.leg.is-aside::before {
  width: 1px;
  height: 16px;
  margin-right: var(--pn-space-2);
  border: 0;
  background: var(--pn-border);
}

.hit {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 44px;
  padding: 0 8px;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: inset 0 -2px 0 transparent;
  transition:
    color var(--pn-dur-1) var(--pn-ease),
    box-shadow var(--pn-dur-2) var(--pn-ease);
}

.hit:hover {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-border-strong);
}

.on .hit {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

.hit:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: -4px;
  border-radius: var(--pn-radius);
}

.pips {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.pip {
  flex: none;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pn-bg);
  box-shadow: inset 0 0 0 1.5px var(--pn-pencil-line);
}

.pip.human {
  width: 8px;
  height: 8px;
  border-radius: 1.5px;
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
  box-shadow: inset 0 0 0 1.5px var(--pn-graphite);
}

.pip.is-waiting {
  box-shadow: inset 0 0 0 2px var(--pn-ink);
}

.pip.is-failed {
  background: var(--pn-danger);
  box-shadow: none;
}

.pip.is-skipped {
  background: linear-gradient(var(--pn-graphite), var(--pn-graphite)) center / 6px 1.5px no-repeat var(--pn-bg);
}

.pip.aside {
  width: 11px;
  height: 8px;
  border-radius: 1px;
  background: repeating-linear-gradient(var(--pn-text-faint) 0 1.5px, transparent 1.5px 3.25px);
  box-shadow: none;
}

.name {
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.on .name {
  color: var(--pn-ink);
}

.state {
  max-width: 28ch;
  overflow: hidden;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  text-overflow: ellipsis;
}

.is-waiting .state {
  color: var(--pn-ink);
  font-weight: 600;
}

.is-failed .state {
  color: var(--pn-danger);
}

.is-running .state {
  color: var(--pn-text-muted);
}

.acts {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

/* Short of room, a leg that is simply done or not yet keeps its name and pips,
   and the record its name. */
@container desk-route (max-width: 1080px) {
  .leg:is(.is-done, .is-queued, .is-skipped, .is-aside):not(.on) .state {
    display: none;
  }
}

/* Shorter still, a leg at work or waiting on you gives its count; the move above says the rest. */
.brief {
  display: none;
}

@container desk-way (max-width: 800px) {
  .state .long {
    display: none;
  }

  .state .brief {
    display: inline;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .pip.is-running {
    background-size: 5px 5px;
    animation: desk-route-march 900ms linear infinite;
  }
}

@keyframes desk-route-march {
  to {
    background-position: 5px 0;
  }
}
</style>
