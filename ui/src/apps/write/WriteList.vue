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
      <div class="pn-section-head">
        <div>
          <h2 id="ws-h">Sessions</h2>
          <p>Most recent first</p>
        </div>
      </div>
      <ul class="pn-rows">
        <li v-for="s in recent" :key="s.session_id" class="row" @click="router.push({ name: 'write-session', params: { sessionId: s.session_id } })">
          <span class="file">
            <RouterLink :to="{ name: 'write-session', params: { sessionId: s.session_id } }" @click.stop>{{ s.active_file }}</RouterLink>
            <span class="path">{{ s.workspace_path }}</span>
          </span>
          <POwn v-if="s.origin_review_run_id" by="panel" label="From review" inline>From review</POwn>
          <POwn v-else by="you" label="Yours" inline>Your task</POwn>
          <span class="when">{{ formatWhen(s.updated_at) }}</span>
        </li>
      </ul>
    </section>
  </PPage>
</template>

<style scoped>
.row {
  cursor: pointer;
}

.row:hover .file a {
  text-decoration: underline;
}

.file {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.file a {
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 550;
  overflow-wrap: anywhere;
}

.path {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-text-faint);
  font: 12px var(--pn-font-mono);
}

.when {
  flex: none;
  width: 96px;
  text-align: right;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  white-space: nowrap;
}

@media (max-width: 600px) {
  .row {
    flex-wrap: wrap;
    gap: var(--pn-space-2) var(--pn-space-4);
  }

  .file {
    flex-basis: 100%;
  }

  .path {
    white-space: normal;
    overflow-wrap: anywhere;
  }

  .when {
    width: auto;
    margin-left: auto;
  }
}
</style>
