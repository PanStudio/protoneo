<script setup lang="ts">
// Your move (spec 09, human controls): the one decision a checkpoint asks of
// you, in ink, with its one primary action. It is the highest-contrast thing on
// a page. When nothing waits on you it says so plainly and steps back; when the
// machines hold the work it says what they are doing instead.
import { computed } from 'vue'

export type DecisionState = 'waiting' | 'working' | 'done' | 'blocked'

const props = withDefaults(
  defineProps<{
    /** The decision, as an instruction: "Confirm the answers you agree with". */
    title: string
    state?: DecisionState
    /** Overrides the eyebrow ("Your move", "At work", …). */
    eyebrow?: string
    /** Where on the route: "Step 8 of 9". */
    step?: string | null
    compact?: boolean
  }>(),
  { state: 'waiting', eyebrow: undefined, step: null },
)

const EYEBROW: Record<DecisionState, string> = {
  waiting: 'Your move',
  working: 'The machines have it',
  done: 'Nothing waits on you',
  blocked: 'Stopped',
}
const eyebrowText = computed(() => props.eyebrow ?? EYEBROW[props.state])
</script>

<template>
  <section :class="['pn-decision', `is-${state}`, { compact }]" :aria-label="`${eyebrowText}: ${title}`">
    <div class="say">
      <p class="eyebrow">
        <span :class="['sign', { 'pn-waiting-ring': state === 'waiting' }]" aria-hidden="true" />
        <span>{{ eyebrowText }}</span>
        <span v-if="step" class="step">{{ step }}</span>
      </p>
      <h2 class="title">{{ title }}</h2>
      <div v-if="$slots.default" class="why"><slot /></div>
    </div>
    <div v-if="$slots.primary || $slots.secondary" class="acts">
      <slot name="secondary" />
      <slot name="primary" />
    </div>
  </section>
</template>

<style scoped>
.pn-decision {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3) var(--pn-space-6);
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-4) calc(var(--pn-space-5) + 4px);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.pn-decision::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 5px;
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-border-strong);
}

.is-waiting {
  background: var(--pn-ink-ground);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.is-waiting::before {
  background: var(--pn-ink);
}

.is-working {
  background: var(--pn-pencil-ground);
  box-shadow: none;
}

.is-working::before {
  background: var(--pn-hatch);
  background-size: 14px 14px;
  animation: pn-march var(--pn-dur-march) linear infinite;
}

.is-blocked::before {
  background: var(--pn-danger);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1 1 320px;
  min-width: 0;
}

.eyebrow {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  letter-spacing: 0.01em;
  color: var(--pn-text-muted);
}

.is-waiting .eyebrow {
  color: var(--pn-ink);
}

.is-blocked .eyebrow {
  color: var(--pn-danger);
}

.sign {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pn-border-strong);
}

.is-waiting .sign {
  background: var(--pn-ink);
}

.is-working .sign {
  border-radius: 2px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.is-blocked .sign {
  background: var(--pn-danger);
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
  font-size: var(--pn-text-lg);
  font-weight: 600;
  line-height: 1.25;
  letter-spacing: -0.01em;
  color: var(--pn-text);
  text-wrap: balance;
}

.is-done .title {
  font-size: var(--pn-text-md);
  color: var(--pn-text-muted);
}

.why {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  max-width: var(--pn-measure);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.compact {
  padding-block: var(--pn-space-3);
}

.compact .title {
  font-size: var(--pn-text-md);
}
</style>
