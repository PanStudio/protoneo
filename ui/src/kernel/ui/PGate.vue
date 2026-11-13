<script setup lang="ts">
// A checkpoint (spec 09, human controls): a place on the route where the
// machines stop and wait for you. A diamond, never a circle: circles are the
// machines' stops. Waiting is outlined in ink and breathes; approved is solid
// ink; sent back carries the arrow; upcoming is dashed pencil.
import { computed } from 'vue'

export type GateState = 'waiting' | 'approved' | 'returned' | 'upcoming'

const props = withDefaults(
  defineProps<{
    title: string
    state?: GateState
    /** "Checkpoint 1 of 2", "Before the debate". */
    step?: string | null
    compact?: boolean
  }>(),
  { state: 'waiting', step: null },
)

const WORDS: Record<GateState, string> = {
  waiting: 'Waiting on you',
  approved: 'You approved',
  returned: 'You sent it back',
  upcoming: 'Checkpoint ahead',
}
const word = computed(() => WORDS[props.state])
</script>

<template>
  <section :class="['pn-gate', `is-${state}`, { compact, 'pn-yours': state === 'waiting' }]" :aria-label="`Checkpoint: ${title}. ${word}`">
    <span :class="['diamond', { 'pn-waiting-ring': state === 'waiting' }]" aria-hidden="true">
      <svg v-if="state === 'approved'" viewBox="0 0 12 12"><path d="M3 6.2 5.2 8.4 9 4" /></svg>
      <svg v-else-if="state === 'returned'" viewBox="0 0 12 12"><path d="M5 3.5 2.8 5.7 5 7.9M3 5.7h4.2a2 2 0 0 1 0 4" /></svg>
    </span>
    <div class="say">
      <p class="eyebrow">
        <span>{{ word }}</span><span v-if="step" class="step">{{ step }}</span>
      </p>
      <h3 class="title">{{ title }}</h3>
      <div v-if="$slots.default" class="why"><slot /></div>
    </div>
    <div v-if="$slots.actions" class="acts"><slot name="actions" /></div>
  </section>
</template>

<style scoped>
.pn-gate {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: start;
  gap: var(--pn-space-3) var(--pn-space-4);
  padding: var(--pn-space-4);
  border-radius: var(--pn-radius-md);
}

.is-waiting {
  box-shadow:
    inset 0 0 0 1.5px var(--pn-ink),
    var(--pn-shadow-control);
}

.is-approved,
.is-returned {
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.is-upcoming {
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
  background: var(--pn-pencil-ground);
}

.diamond {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  margin: 4px 4px 0;
  transform: rotate(45deg);
  border-radius: 3px;
  border: 2px solid var(--pn-ink);
}

.diamond svg {
  width: 12px;
  height: 12px;
  transform: rotate(-45deg);
  fill: none;
  stroke: var(--pn-on-ink);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.is-approved .diamond {
  background: var(--pn-ink);
}

.is-returned .diamond svg {
  stroke: var(--pn-ink);
}

.is-upcoming .diamond {
  border: 1.5px dashed var(--pn-graphite);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.eyebrow {
  display: flex;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.is-upcoming .eyebrow {
  color: var(--pn-text-faint);
}

.step {
  font-weight: 500;
  color: var(--pn-text-faint);
}

.step::before {
  content: '·';
  margin-right: var(--pn-space-2);
}

.title {
  font-family: var(--pn-font-display);
  font-size: calc(var(--pn-text-md) * 1.08);
  font-weight: 580;
  line-height: 1.3;
}

.why {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  max-width: var(--pn-measure);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
  align-self: center;
}

.compact {
  padding: var(--pn-space-3);
}

/* The container query folds it inside a sized container; the media query is the
   fallback where no ancestor declares one. */
@container (max-width: 560px) {
  .pn-gate {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .acts {
    grid-column: 2;
  }
}

@media (max-width: 600px) {
  .pn-gate {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .acts {
    grid-column: 2;
  }
}
</style>
