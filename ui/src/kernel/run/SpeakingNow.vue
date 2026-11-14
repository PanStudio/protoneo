<script setup lang="ts">
// Who holds the floor on a live run, and the open items put to them: the
// console's pencil note above the turns while a seat is working.
import EventCard from '../record/EventCard.vue'
import POwn from '../ui/POwn.vue'
import type { SpeakingNow } from './speaking'

defineProps<{ speaking: SpeakingNow; who: string }>()
</script>

<template>
  <POwn by="panel" :label="who" :meta="`${speaking.kind} · ${speaking.phase}`" class="now" aria-label="Speaking now">
    <p v-if="!speaking.addressed.length" class="pn-muted why">No open challenge is addressed to this seat; this is its scheduled turn.</p>
    <template v-else>
      <p class="pn-muted why">
        Answering <span class="pn-num">{{ speaking.addressed.length }}</span> open {{ speaking.addressed.length === 1 ? 'item' : 'items' }}:
      </p>
      <EventCard v-for="e in speaking.addressed.slice(0, 2)" :key="e.eventId" :entry="e" compact class="asked" />
    </template>
  </POwn>
</template>

<style scoped>
.now {
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-rule-own) + var(--pn-space-3));
  border-radius: var(--pn-radius-md);
  background: var(--pn-pencil-ground);
}

.why {
  font-size: var(--pn-text-sm);
}

.asked {
  margin-top: var(--pn-space-2);
  padding-left: var(--pn-space-3);
  border-left: 2px solid var(--pn-border);
}
</style>
