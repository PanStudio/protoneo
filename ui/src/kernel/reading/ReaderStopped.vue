<script setup lang="ts">
// Before the first question: when the gateway does not let the server through,
// a reader seat that is not in the cloud cannot answer, so the panel says so
// with the one thing to do. A cloud seat reaches its model directly.
import { computed } from 'vue'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import type { Where } from '../ui/PProvenance.vue'
import { answerFailure } from './answer'

const props = defineProps<{ where: Where | null }>()
const system = useSystemStore()
const stopped = computed(() => {
  const g = system.health?.gateway
  return g?.state === 'unreachable' && props.where !== 'cloud' ? answerFailure(g.detail, 'The reader cannot answer yet') : null
})
</script>

<template>
  <div v-if="stopped" class="stopped" role="status">
    <p><b>{{ stopped.says }}</b> {{ stopped.next }}</p>
    <PButton size="sm" variant="ghost" icon="settings" to="/settings">Check the models</PButton>
  </div>
</template>

<style scoped>
.stopped {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
  margin: 0 var(--pn-space-1) var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-warn);
  background: var(--pn-warn-soft);
}

.stopped p {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.stopped b {
  color: var(--pn-text);
  font-weight: 600;
}
</style>
