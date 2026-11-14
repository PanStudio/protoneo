<script setup lang="ts">
// A list page before its first item (spec 09, honest states): an invitation on
// the left, and on the right the route the work will walk, drawn in the
// materials (your stops in ink, the machines' in pencil), so a first-timer sees
// where the machines draft and where they decide before they start.
export interface FirstStop {
  who: 'you' | 'machines'
  label: string
  body: string
}

defineProps<{ eyebrow: string; stops: readonly FirstStop[]; routeLabel: string }>()
</script>

<template>
  <section class="pn-first" :aria-label="eyebrow">
    <div class="invite">
      <p class="pn-eyebrow">{{ eyebrow }}</p>
      <h2 class="title"><slot name="title" /></h2>
      <p class="lede"><slot /></p>
      <div class="go"><slot name="actions" /></div>
      <slot name="notice" />
    </div>

    <ol class="route" :aria-label="routeLabel">
      <li v-for="(s, i) in stops" :key="s.label" :class="['stop', s.who]" :style="{ '--i': i }">
        <span class="mark" aria-hidden="true"><span :class="['pn-sign', s.who === 'you' ? 'pn-sign--ink' : 'pn-sign--pencil']" /></span>
        <div class="card">
          <p class="who">{{ s.who === 'you' ? 'You' : 'The machines' }} <span class="pn-num">{{ String(i + 1).padStart(2, '0') }}</span></p>
          <h3>{{ s.label }}</h3>
          <p>{{ s.body }}</p>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.pn-first {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 6fr);
  gap: var(--pn-space-7) clamp(32px, 5vw, 80px);
  align-items: start;
  padding-block: var(--pn-space-6) var(--pn-rhythm);
}

.invite {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-6));
  display: grid;
  gap: var(--pn-space-4);
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) backwards;
}

.invite .pn-eyebrow {
  margin: 0;
  color: var(--pn-ink);
}

.title {
  margin: 0;
  font-family: var(--pn-font-display);
  font-size: clamp(1.9rem, 1.2rem + 1.9vw, 2.75rem);
  font-weight: 560;
  font-optical-sizing: auto;
  line-height: var(--pn-display-lead);
  letter-spacing: var(--pn-display-track);
  text-wrap: balance;
}

/* The words that are yours are written in your ink, by hand. */
.title :deep(em) {
  font-style: italic;
  font-weight: 500;
  color: var(--pn-ink);
}

.lede {
  margin: 0;
  max-width: 46ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.55;
}

.go {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-2);
}

.route {
  position: relative;
  display: grid;
  gap: var(--pn-space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

/* The track the stops sit on, in pencil. */
.route::before {
  content: '';
  position: absolute;
  inset: 22px auto 22px 13px;
  border-left: 2px dashed var(--pn-pencil-line);
}

.stop {
  position: relative;
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: var(--pn-space-4);
  align-items: start;
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) backwards;
  animation-delay: calc(120ms + var(--i) * 70ms);
}

.mark {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  margin-top: var(--pn-space-4);
  border-radius: 50%;
  background: var(--pn-surface);
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

/* Your checkpoints are diamonds in ink; the machine's stop is a circle in pencil. */
.you .mark {
  border-radius: 3px;
  transform: rotate(45deg) scale(0.78);
  box-shadow: inset 0 0 0 2px var(--pn-ink);
}

.you .mark .pn-sign {
  transform: rotate(-45deg);
}

.card {
  padding: var(--pn-space-4) var(--pn-space-5);
  border-radius: var(--pn-radius-md);
}

.you .card {
  background: var(--pn-ink-ground);
  box-shadow: inset 0 0 0 1px var(--pn-ink-line);
}

.machines .card {
  position: relative;
  padding-left: calc(var(--pn-edge) + var(--pn-space-5));
  background: var(--pn-pencil-ground);
}

.machines .card::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: var(--pn-edge);
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-hatch);
}

.who {
  display: flex;
  justify-content: space-between;
  margin: 0 0 var(--pn-space-1);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.machines .who {
  color: var(--pn-graphite);
}

.who .pn-num {
  color: var(--pn-text-faint);
  font: 400 11px / 1.4 var(--pn-font-mono);
}

h3 {
  margin: 0 0 var(--pn-space-1);
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-lg);
  font-weight: 580;
  letter-spacing: -0.01em;
}

.card p:last-child {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

@media (max-width: 900px) {
  .pn-first {
    grid-template-columns: minmax(0, 1fr);
    padding-top: var(--pn-space-3);
  }

  .invite {
    position: static;
  }
}

@media (prefers-reduced-motion: reduce) {
  .invite,
  .stop {
    animation: none;
  }
}
</style>
