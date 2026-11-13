<script setup lang="ts">
// The write app's panel on Home: the latest sessions and a way to start one.
import { computed, onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useWriteStore } from './store'

const write = useWriteStore()
const recent = computed(() => write.sessions.slice(0, 4))
onMounted(() => void write.loadSessions())
</script>

<template>
  <section class="panel" aria-labelledby="write-home-title">
    <header class="pn-section-head">
      <div><h2 id="write-home-title">Write</h2></div>
      <RouterLink :to="{ name: 'write-list' }">All sessions</RouterLink>
      <PButton icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
    </header>
    <PEmpty v-if="write.error" title="Could not load sessions" tone="bad">{{ write.error }}<template #actions><PButton @click="write.loadSessions()">Reload sessions</PButton></template></PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="3" />
    <p v-else-if="!recent.length" class="note">No sessions yet. Pick a text file to start; the machines suggest edits and every edit waits for you.</p>
    <div v-else class="pn-rows">
      <RouterLink v-for="s in recent" :key="s.session_id" class="row" :to="{ name: 'write-session', params: { sessionId: s.session_id } }">
        <strong>{{ s.active_file }}</strong>
        <POwn v-if="s.origin_review_run_id" by="panel" label="From review" inline>From review</POwn>
        <POwn v-else by="you" label="Yours" inline>Your task</POwn>
        <small>{{ formatWhen(s.updated_at) }}</small>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.note {
  margin-top: var(--pn-space-4);
  max-width: 52ch;
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.panel {
  display: flex;
  flex-direction: column;
}

.row strong {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 550;
}

.row:hover strong {
  color: var(--pn-accent);
}

.row small {
  flex: none;
  width: 72px;
  text-align: right;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

@media (max-width: 600px) {
  .row small {
    display: none;
  }
}
</style>
