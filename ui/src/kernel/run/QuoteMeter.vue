<script setup lang="ts">
// How many of the run's quotes match the source, as one bar and its words.
import { computed } from 'vue'
import type { LedgerEntry } from './adapters'
import { citationTally } from './speaking'

const props = defineProps<{ ledger: readonly LedgerEntry[] }>()
const tally = computed(() => citationTally(props.ledger))
const checkedQuotes = computed(() => tally.value.verified + tally.value.unverified)
const totalQuotes = computed(() => checkedQuotes.value + tally.value.other)
</script>

<template>
  <section v-if="totalQuotes" class="meter" aria-label="Quote checks">
    <p class="pn-eyebrow">Quotes checked</p>
    <div class="bar">
      <span class="v" :style="{ flex: tally.verified }" />
      <span class="u" :style="{ flex: tally.unverified }" />
      <span class="o" :style="{ flex: tally.other }" />
    </div>
    <p class="legend pn-num">
      <span v-if="checkedQuotes">{{ tally.verified }} of {{ checkedQuotes }} match the source</span>
      <span v-if="tally.unverified" class="warnc">{{ tally.unverified }} not matched</span>
      <span v-if="tally.other" class="pn-faint">{{ tally.other }} not checked</span>
    </p>
  </section>
</template>

<style scoped>
.meter {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
}

.bar {
  display: flex;
  gap: 2px;
  height: 5px;
  border-radius: 2px;
  overflow: hidden;
}

.v {
  background: var(--pn-ok);
}

.u {
  background: var(--pn-warn);
}

.o {
  background: var(--pn-border);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.warnc {
  color: var(--pn-warn);
}
</style>
