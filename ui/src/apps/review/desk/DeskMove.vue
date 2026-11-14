<script setup lang="ts">
// Your move, set beside the paper's title (spec 09, decision bar): whose move it
// is and where on the route, the one thing to do, why, and the one button that
// takes you there. Waiting on you it is drawn in ink; while the panel works it
// is in pencil; stopped, it says so in red; done, it steps back. Until the
// route is known it holds its place empty, so the header does not jump.
import { computed } from 'vue'
import type { Move } from '../../../kernel/ui/move'
import PButton from '../../../kernel/ui/PButton.vue'

const props = defineProps<{ move: Move | null }>()
const emit = defineEmits<{ go: [id: string] }>()

const WHO: Record<Move['state'], string> = {
  waiting: 'Your move',
  working: 'The panel’s move',
  done: 'Nothing waits on you',
  blocked: 'Stopped',
}
/* Beside a button on a phone the long words would be cut; the short ones say the same. */
const SHORT: Partial<Record<Move['state'], string>> = { done: 'Nothing due' }
const eyebrow = computed(() => (props.move ? (props.move.eyebrow ?? WHO[props.move.state]) : ''))
const short = computed(() => (props.move && !props.move.eyebrow && props.move.go ? (SHORT[props.move.state] ?? null) : null))
</script>

<template>
  <div v-if="!move" class="desk-move is-held" aria-hidden="true" />
  <section v-else :class="['desk-move', `is-${move.state}`]" :aria-label="`${eyebrow}: ${move.title}`">
    <div class="say">
      <p class="eyebrow">
        <span class="sign" aria-hidden="true" />
        <span :class="{ long: short }">{{ eyebrow }}</span><span v-if="short" class="short" aria-hidden="true">{{ short }}</span>
        <span v-if="move.step" class="step">{{ move.step }}</span>
      </p>
      <p class="title">{{ move.title }}</p>
      <p v-if="move.why" class="why" :title="move.why">{{ move.why }}</p>
    </div>
    <PButton v-if="move.go" class="go" :variant="move.state === 'waiting' ? 'primary' : 'secondary'" size="sm" icon-right="right" @click="emit('go', move.go.id)">
      {{ move.go.label }}
    </PButton>
  </section>
</template>

<style scoped>
.desk-move {
  position: relative;
  /* One row hung from the top of the room held for it: the eyebrow level with
     the paper's facts, the button centred on what it answers. */
  display: grid;
  grid-auto-flow: column;
  grid-template-columns: minmax(0, 1fr);
  grid-auto-columns: auto;
  align-content: start;
  align-items: center;
  gap: var(--pn-space-4);
  /* Sized from outside, so a long eyebrow or button never pushes the header wider;
     the page may set its own share. */
  width: var(--desk-move-w, clamp(320px, 32vw, 440px));
  container: desk-move / inline-size;
  /* Eyebrow, title and the lines of why the page allows, whichever of them a move has. */
  min-height: calc(var(--pn-label-size) * 1.3 + var(--pn-text-md) * 1.3 + var(--pn-text-xs) * 1.4 * var(--desk-why-lines, 2) + 8px);
  padding: 2px 0 2px var(--pn-space-4);
}

.is-held::before {
  display: none;
}

/* The rule down its edge carries the state: ink, pencil, red or a hairline. */
.desk-move::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  border-radius: 2px;
  background: var(--pn-border-strong);
}

.is-waiting::before {
  background: var(--pn-ink);
}

.is-working::before {
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.is-blocked::before {
  background: var(--pn-danger);
}

.say {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.eyebrow {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-faint);
  font: 600 var(--pn-label-size) / 1.3 var(--pn-font);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  white-space: nowrap;
}

.eyebrow > span:not(.sign) {
  overflow: hidden;
  text-overflow: ellipsis;
}

.is-waiting .eyebrow {
  color: var(--pn-ink);
}

.is-blocked .eyebrow {
  color: var(--pn-danger);
}

.step::before {
  content: '·';
  margin-right: 6px;
}

.step {
  color: var(--pn-text-faint);
}

.sign {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--pn-text-faint);
}

.is-waiting .sign {
  background: var(--pn-ink);
}

.is-working .sign {
  border-radius: 1.5px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.is-blocked .sign {
  background: var(--pn-danger);
}

.title {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 600;
  line-height: 1.3;
  text-wrap: balance;
}

.is-done .title {
  color: var(--pn-text-muted);
  font-weight: 500;
}

.why {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  /* Two lines, unless the page has room beside a taller title. */
  -webkit-line-clamp: var(--desk-why-lines, 2);
  line-clamp: var(--desk-why-lines, 2);
  overflow: hidden;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.go {
  flex: none;
}

/* A phone gives the move the full width as one line: what, then the button. */
@media (max-width: 700px) {
  .desk-move {
    width: 100%;
    min-height: calc(var(--pn-label-size) * 1.3 + var(--pn-text-sm) * 1.3 + 6px);
    gap: var(--pn-space-3);
    padding-left: var(--pn-space-3);
  }

  .title {
    font-size: var(--pn-text-sm);
  }

  .why {
    display: none;
  }
}

/* Too narrow for the step beside the eyebrow: the route below already says where you are. */
@container desk-move (max-width: 389px) {
  .step {
    display: none;
  }
}

.short {
  display: none;
}

@container desk-move (max-width: 369px) {
  .eyebrow .long {
    display: none;
  }

  .eyebrow .short {
    display: inline;
  }
}
</style>
