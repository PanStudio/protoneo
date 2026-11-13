<script setup lang="ts">
// The mechanical quote check (rule 6), drawn the same way everywhere. Quiet when
// right: a match is a small outline square with a check and no word. Loud when
// wrong: every other state shows its words. Shapes differ, so color is not needed.
import { computed } from 'vue'
import { useSourceNoun, verifyState } from './verify'

const props = withDefaults(
  defineProps<{
    status: string | null | undefined
    /** Numbers the claim states that its quotes do not contain (`ext.unsupported_numbers`). */
    numbers?: readonly string[] | null
    /** Overrides the provided source noun in the words. */
    noun?: string
  }>(),
  { numbers: null, noun: undefined },
)

const provided = useSourceNoun()
const state = computed(() => verifyState(props.status, props.numbers ?? [], props.noun ?? provided()))
const tip = computed(() => (state.value ? `${state.value.word}. ${state.value.detail}` : ''))
</script>

<template>
  <span v-if="state" :class="['pn-verify', `k-${state.key}`]" :title="tip">
    <svg class="sq" width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
      <rect
        x="0.75"
        y="0.75"
        width="12.5"
        height="12.5"
        rx="2.5"
        :class="['box', { fill: state.key === 'contradicted' }]"
        :stroke-dasharray="state.key === 'unchecked' ? '2.5 2' : undefined"
      />
      <path v-if="state.key === 'match'" d="M3.5 7.2 L6 9.6 L10.6 4.4" class="ink" />
      <path v-else-if="state.key === 'partly'" d="M0.75 13.25 L13.25 0.75 L13.25 13.25 Z" class="half" />
      <path v-else-if="state.key === 'numbers'" d="M5.2 3.5 V10.5 M8.8 3.5 V10.5 M3.5 5.6 H10.5 M3.5 8.4 H10.5" class="ink thin" />
      <path v-else-if="state.key === 'contradicted'" d="M4 4 L10 10 M10 4 L4 10" class="cross" />
      <path v-else-if="state.key === 'uncited'" d="M3 11 L11 3" class="ink thin" />
    </svg>
    <span v-if="state.quiet" class="pn-sr-only">{{ state.word }}</span>
    <span v-else class="word">{{ state.word }}</span>
  </span>
</template>

<style scoped>
.pn-verify {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 5px;
  vertical-align: -2px;
  font: 500 12.5px / 1.2 var(--pn-font);
  white-space: nowrap;
  color: var(--pn-warn);
}

.sq {
  flex: none;
  overflow: visible;
}

.box {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.5;
}

.ink {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: square;
}

.ink.thin {
  stroke-width: 1.3;
}

.half {
  fill: currentColor;
}

.word {
  color: var(--pn-text);
}

.k-match {
  color: var(--pn-ok);
}

.k-missing {
  padding: 1px 7px 1px 4px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-warn-soft);
}

.k-contradicted {
  color: var(--pn-danger);
}

.box.fill {
  fill: currentColor;
}

.cross {
  stroke: var(--pn-on-strong);
  stroke-width: 1.8;
}

.k-unchecked,
.k-uncited {
  color: var(--pn-text-faint);
}

.k-unchecked .word,
.k-uncited .word {
  color: var(--pn-text-muted);
}
</style>
