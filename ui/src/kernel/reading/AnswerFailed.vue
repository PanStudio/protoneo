<script setup lang="ts">
// An answer that did not come: what stopped it in one sentence, the one thing to
// do before asking again, and the server's own words folded away for whoever
// needs them. Asking again is always on the card.
import { computed } from 'vue'
import PButton from '../ui/PButton.vue'
import PExchange from '../ui/PExchange.vue'
import type { Where } from '../ui/PProvenance.vue'
import { answerFailure } from './answer'

const props = defineProps<{ error: string | null | undefined; model: string | null; where?: Where | null; when: string | null }>()
const emit = defineEmits<{ again: [] }>()
const failure = computed(() => answerFailure(props.error))
</script>

<template>
  <PExchange kind="Answer" state="error" who="Reader" :model="model" :where="where" :when="when" :error="failure.says">
    <template v-if="failure.next || failure.detail" #note>
      <p v-if="failure.next" class="next">{{ failure.next }}</p>
      <details v-if="failure.detail" class="raw">
        <summary>What the server said</summary>
        <pre class="pn-mono">{{ failure.detail }}</pre>
      </details>
    </template>
    <template #actions>
      <PButton v-if="failure.next" size="sm" variant="ghost" icon="settings" to="/settings">Check the models</PButton>
      <PButton size="sm" icon="refresh" @click="emit('again')">Ask again</PButton>
    </template>
  </PExchange>
</template>

<style scoped>
.next {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.raw {
  margin-top: var(--pn-space-1);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.raw summary {
  width: fit-content;
  cursor: pointer;
}

.raw pre {
  margin: var(--pn-space-1) 0 0;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
