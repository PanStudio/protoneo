<script setup lang="ts">
// The mechanical citation check (rule 6), drawn the same way everywhere.
import { computed } from 'vue'

const props = defineProps<{ status: string | null | undefined }>()

const LABELS: Record<string, [string, string]> = {
  verified: ['Verified', 'ok'],
  partially_verified: ['Partly verified', 'warn'],
  unverified: ['Unverified', 'warn'],
  contradicted: ['Contradicted', 'bad'],
  uncited: ['No citation', 'warn'],
  not_checked: ['Not checked', 'muted'],
}
const mark = computed(() => LABELS[props.status ?? ''] ?? null)
</script>

<template>
  <span v-if="mark" :class="['pn-verify', `tone-${mark[1]}`]" :title="`Citation check: ${mark[0].toLowerCase()}`">{{ mark[0] }}</span>
</template>

<style scoped>
.pn-verify {
  display: inline-flex;
  align-items: center;
  height: 17px;
  padding: 0 5px;
  font: 500 var(--pn-label-size)/1 var(--pn-font-mono);
  letter-spacing: 0.05em;
  text-transform: uppercase;
  white-space: nowrap;
  color: var(--pn-on-strong);
  flex: none;
}

.tone-ok {
  background: var(--pn-ok);
}

.tone-warn {
  background: var(--pn-warn);
}

.tone-bad {
  background: var(--pn-danger);
}

.tone-muted {
  background: none;
  color: var(--pn-text-faint);
  border: 1px solid var(--pn-border);
}
</style>
