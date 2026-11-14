<script setup lang="ts">
// What a machine's words stand on (spec 09, the exchange): how many of its quotes
// match the source, said in one line, with the quotes themselves one click away.
// A clean check stays quiet; a quote that does not match is always counted aloud.
// The quote check is mechanical: it says the words are there, not that the
// reading is right.
import { computed, ref, useId, watch } from 'vue'
import { citationSummary, useSourceNoun } from '../record/verify'
import VerifyMark from '../record/VerifyMark.vue'
import PIcon from './PIcon.vue'

const props = withDefaults(
  defineProps<{
    /** Quote-check status per citation (`verified`, `unverified`, …). */
    statuses: readonly (string | null | undefined)[]
    /** Show the quotes; the reader can still fold them. */
    open?: boolean
  }>(),
  { open: false },
)

const noun = useSourceNoun()
const summary = computed(() => citationSummary(props.statuses, noun()))
const worst = computed(() => {
  const order = ['contradicted', 'unverified', 'partially_verified', 'not_checked', 'verified']
  return order.find((s) => props.statuses.includes(s)) ?? (props.statuses.length ? 'uncited' : null)
})
const shown = ref(props.open)
watch(
  () => props.open,
  (v) => (shown.value = v),
)
const id = useId()
</script>

<template>
  <div :class="['pn-ground', { loud: summary.unmatched > 0 }]">
    <button v-if="$slots.default && statuses.length" type="button" class="line" :aria-expanded="shown" :aria-controls="id" @click="shown = !shown">
      <VerifyMark v-if="worst" :status="worst" class="mark" />
      <span class="text">{{ summary.text }}</span>
      <PIcon name="down" :size="14" :class="['chev', { up: shown }]" />
    </button>
    <p v-else class="line static">
      <VerifyMark v-if="worst" :status="worst" class="mark" />
      <span class="text">{{ statuses.length ? summary.text : 'Cites nothing' }}</span>
    </p>
    <div v-if="$slots.default" v-show="shown" :id="id" class="quotes"><slot /></div>
  </div>
</template>

<style scoped>
.pn-ground {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
}

.line {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  align-self: flex-start;
  min-height: 28px;
  padding: 0 8px 0 4px;
  margin-left: -4px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  font: inherit;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
  cursor: pointer;
  transition: background-color var(--pn-dur-1) var(--pn-ease);
}

.line:hover {
  background: var(--pn-desk-hover);
  color: var(--pn-text);
}

.line.static {
  cursor: default;
}

.line.static:hover {
  background: none;
  color: var(--pn-text-muted);
}

.loud .text {
  color: var(--pn-warn);
  font-weight: 600;
}

.mark :deep(.word) {
  display: none;
}

.chev {
  transition: transform var(--pn-dur-2) var(--pn-ease);
}

.chev.up {
  transform: rotate(180deg);
}

.quotes {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

@media print {
  .line {
    min-height: 0;
  }

  .chev {
    display: none;
  }
}
</style>
