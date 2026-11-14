<script setup lang="ts">
// Home's first lane (spec 09, Home): what waits on you, in ink. The first item
// is the decision to take now, with its why and the one primary action on the
// page; the rest queue under it in order. The list is the waiting store's, so
// it agrees with the drive bar.
import { computed } from 'vue'
import { useConnectionStore } from '../stores/connection'
import { placeOf, useWaitingStore } from '../stores/waiting'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PIcon from '../ui/PIcon.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import { formatWhen } from '../ui/status'
import { useSetupMove } from './setupMove'

/** Home holds the lane until the desk is settled, so nothing lands above it. */
const props = defineProps<{ hold?: boolean }>()
const waiting = useWaitingStore()
const connection = useConnectionStore()
const setup = useSetupMove()
// A list that could not be read is never "all clear".
const unread = computed(() => connection.lost || waiting.unread)
const step = computed(() => setup.next.value)
const guide = computed(() => setup.guide.value)
// Nothing waiting is only all clear once setup is known to ask nothing either.
const pending = computed(
  () => props.hold || (!first.value && !unread.value && (waiting.status !== 'ready' || !setup.known.value)),
)
const SHOWN = 8
const first = computed(() => waiting.items[0] ?? null)
const rest = computed(() => waiting.items.slice(1, SHOWN))
const more = computed(() => Math.max(waiting.count - SHOWN, 0))
const pad = (n: number) => String(n).padStart(2, '0')
</script>

<template>
  <section class="move" aria-labelledby="move-h">
    <h2 id="move-h" class="lane"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Your move</h2>
    <div v-if="pending" class="now-wait"><PSkeleton :lines="4" /></div>
    <PDecision v-else-if="first" class="now pn-rise" eyebrow="Start here" :step="waiting.count > 1 ? `1 of ${waiting.count}` : null" :title="first.action">
      <span :class="['what', { 'pn-source-title': first.sourceTitle }]">{{ first.title }}</span>
      <span v-if="first.say" class="say">{{ first.say }}</span>
      <span class="where">{{ placeOf(first) }}<template v-if="first.since"> · waiting since {{ formatWhen(first.since).toLowerCase() }}</template></span>
      <template #primary>
        <PButton variant="primary" icon-right="right" :to="first.to">Open</PButton>
      </template>
    </PDecision>
    <PDecision
      v-else-if="unread"
      class="now pn-rise"
      state="blocked"
      eyebrow="Unread"
      :title="connection.lost ? 'Out of touch with the server' : 'Part of what waits on you could not be read'"
    >
      {{ connection.lost
        ? 'What waits on you shows here again once the server answers. It is asked again on its own, or ask now.'
        : 'One of the lists that feed this did not answer. Read them again, or open the place you expect work from.' }}
      <template #primary>
        <PButton v-if="connection.lost" variant="primary" icon="refresh" :loading="connection.trying" @click="connection.retry()">Try now</PButton>
        <PButton v-else variant="primary" icon="refresh" @click="waiting.load(true)">Read again</PButton>
      </template>
    </PDecision>
    <PDecision
      v-else-if="step && guide"
      class="now pn-rise"
      :state="step.state === 'attention' ? 'blocked' : 'waiting'"
      :eyebrow="step.state === 'attention' ? 'Needs attention' : 'Start here'"
      :step="`Step ${step.number} of ${setup.steps.value.length}`"
      :title="guide.instruction"
    >
      {{ guide.why }}
      <template #primary>
        <PButton variant="primary" icon-right="right" :to="step.actionTo">{{ step.actionLabel }}</PButton>
      </template>
      <template #secondary>
        <PButton variant="ghost" to="/setup">Open the setup guide</PButton>
      </template>
    </PDecision>
    <PDecision v-else class="now" state="done" eyebrow="All clear" title="Nothing waits on you">
      When a machine needs a decision from you, it shows here first. Meanwhile, start something from your work below.
    </PDecision>

    <ol v-if="rest.length" class="queue" aria-label="Then">
      <li v-for="(i, n) in rest" :key="i.id" class="q pn-open-row" :style="{ '--i': n }">
        <span class="n" aria-hidden="true">{{ pad(n + 2) }}</span>
        <span class="body">
          <RouterLink :to="i.to" :class="['t', 'pn-cover', { 'pn-source-title': i.sourceTitle }]">{{ i.title }}</RouterLink>
          <span class="w">{{ [i.say, placeOf(i)].filter(Boolean).join(' · ') }}</span>
        </span>
        <span class="a">{{ i.action }}<PIcon name="right" :size="14" /></span>
      </li>
    </ol>
    <p v-if="more" class="more">And {{ more }} more. The drive bar lists them all.</p>
  </section>
</template>

<style scoped>
.move {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.lane {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
  font-weight: 650;
  color: var(--pn-ink);
}

/* Holds about the decision card's height until the list is read. */
.now-wait {
  display: flex;
  align-items: center;
  min-height: 13.5rem;
  padding: var(--pn-space-6);
  border-radius: var(--pn-radius-md);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.now-wait > * {
  flex: 1;
}

/* The decision to take now: wide margins, the source's title in its own face. */
.now {
  padding: var(--pn-space-6) var(--pn-space-6) var(--pn-space-6) calc(var(--pn-space-6) + 4px);
}

.now :deep(.title) {
  font-size: var(--pn-text-xl);
}

.now :deep(.why) {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: var(--pn-space-2);
}

.what {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  line-height: 1.35;
  text-wrap: pretty;
}

.say {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.where {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

/* Then: the rest, numbered in the order you would take them. */
.queue {
  list-style: none;
  margin: 0;
  padding: 0;
  counter-reset: none;
}

.q {
  display: grid;
  grid-template-columns: 2.4em minmax(0, 1fr) auto;
  align-items: baseline;
  gap: var(--pn-space-3);
  padding: var(--pn-row-y) var(--pn-space-2) var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
  animation: pn-q-in var(--pn-dur-3) var(--pn-ease-out) backwards;
  animation-delay: calc(var(--i) * 40ms + 120ms);
}

.q:first-child {
  border-top: 1px solid var(--pn-border);
}

.n {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
  text-align: right;
}

.body {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.t {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  line-height: 1.3;
  text-wrap: pretty;
}

.t:hover {
  text-decoration: none;
}

.w {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  color: var(--pn-ink);
  white-space: nowrap;
}

.a :deep(svg) {
  transition: transform var(--pn-dur-2) var(--pn-ease-out);
}

.q:hover .a :deep(svg) {
  transform: translateX(3px);
}

.q:hover .n {
  color: var(--pn-ink);
}

.more {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

@keyframes pn-q-in {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .q {
    animation: none;
  }
}

@container shell-main (max-width: 640px) {
  .now {
    padding: var(--pn-space-5) var(--pn-space-4) var(--pn-space-5) calc(var(--pn-space-4) + 4px);
  }

  .q {
    grid-template-columns: 1.8em minmax(0, 1fr);
  }

  .a {
    grid-column: 2;
  }
}
</style>
