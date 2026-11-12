<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useWriteStore } from './store'

const write = useWriteStore()
const router = useRouter()
const recent = computed(() => write.sessions)
onMounted(() => void write.loadSessions())
</script>

<template>
  <PPage title="Write">
    <template #meta>
      <span>Work from a Review finding or write your own task; each turn keeps its events and file diff.</span>
      <span v-if="recent.length" class="pn-num">{{ recent.length }} {{ recent.length === 1 ? 'session' : 'sessions' }}</span>
    </template>
    <template v-if="recent.length" #primary>
      <PButton variant="primary" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
    </template>

    <PEmpty v-if="write.error" title="Could not load sessions" tone="bad">
      {{ write.error }}
      <template #actions><PButton size="sm" variant="primary" @click="write.loadSessions()">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="5" />
    <PEmpty v-else-if="!recent.length" title="No Write sessions yet">
      Select an editable manuscript file in a local workspace to begin.
      <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton></template>
    </PEmpty>
    <section v-else aria-labelledby="ws-h">
      <div class="section-head pn-section-rule">
        <h2 id="ws-h">Sessions</h2>
        <span class="pn-faint">Most recent first</span>
      </div>
      <table class="pn-table pn-table--stack">
        <thead>
          <tr>
            <th scope="col">Manuscript</th>
            <th scope="col">Workspace</th>
            <th scope="col">Origin</th>
            <th scope="col" class="when">Updated</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="s in recent"
            :key="s.session_id"
            class="is-link"
            @click="router.push({ name: 'write-session', params: { sessionId: s.session_id } })"
          >
            <td data-label="Manuscript" class="file-col">
              <RouterLink :to="{ name: 'write-session', params: { sessionId: s.session_id } }" @click.stop>{{ s.active_file }}</RouterLink>
            </td>
            <td data-label="Workspace" class="path">{{ s.workspace_path }}</td>
            <td data-label="Origin">
              <POwn v-if="s.origin_review_run_id" by="panel" label="From review" inline>From review</POwn>
              <POwn v-else by="you" label="Yours" inline>Your task</POwn>
            </td>
            <td data-label="Updated" class="when pn-faint">{{ formatWhen(s.updated_at) }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </PPage>
</template>

<style scoped>
.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
  margin-bottom: var(--pn-space-1);
}

.section-head h2 {
  font-size: var(--pn-text-lg);
}

.section-head span {
  font-size: var(--pn-text-sm);
}

.file-col a {
  color: var(--pn-text);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.path {
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-text-muted);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-sm);
}

.when {
  text-align: right;
  white-space: nowrap;
}

@media (max-width: 600px) {
  .path {
    max-width: none;
    white-space: normal;
    overflow-wrap: anywhere;
  }

  .when {
    text-align: left;
    white-space: normal;
  }
}
</style>
