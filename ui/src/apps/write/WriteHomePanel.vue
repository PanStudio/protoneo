<script setup lang="ts">
// The write app's panel on Home: who holds your sessions, as one strip (ink is
// yours, pencil the writer's), then the latest few with the verb that takes them.
import { computed, onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PHolders, { type HolderTone } from '../../kernel/ui/PHolders.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { plural, sessionStanding, type SessionLane } from './progress'
import { useWriteStore, type WriteSessionSummary } from './store'

const write = useWriteStore()
const HOLDERS: { id: SessionLane; label: string; tone: HolderTone }[] = [
  { id: 'yours', label: 'with you', tone: 'yours' },
  { id: 'work', label: 'with the writer', tone: 'work' },
  { id: 'done', label: 'done', tone: 'done' },
]
const rows = computed(() => write.sessions.map((s) => ({ s, p: sessionStanding(s) })))
const held = computed(() => HOLDERS.map((h) => ({ ...h, n: rows.value.filter((r) => r.p.lane === h.id).length })))
const recent = computed(() => rows.value.slice(0, 4))
const to = (s: WriteSessionSummary) => ({ name: 'write-session', params: { sessionId: s.session_id } })

onMounted(() => write.loadSessions())
</script>

<template>
  <section class="sessions" aria-labelledby="write-home-h">
    <header class="pn-section-head">
      <div>
        <h2 id="write-home-h">Sessions</h2>
        <p v-if="write.sessions.length">{{ plural(write.sessions.length, 'manuscript') }} with the writer</p>
      </div>
      <RouterLink :to="{ name: 'write-list' }">All sessions</RouterLink>
      <PButton icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
    </header>

    <PEmpty v-if="write.error && !write.sessions.length" title="The sessions did not load" tone="bad">
      {{ write.error }}<template #actions><PButton @click="write.loadSessions()">Load them again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="write.loading && !write.sessions.length" :lines="3" />
    <PEmpty v-else-if="!write.sessions.length" title="No sessions yet." icon="edit">
      Pick one manuscript file and say what to change. The writer proposes edits; none is kept until you keep it.
    </PEmpty>
    <template v-else-if="rows.length">
      <PHolders class="holders" :groups="held" />

      <ul class="rows">
        <li v-for="r in recent" :key="r.s.session_id" class="row pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
          <span v-if="r.p.lane === 'yours'" class="yours">
            {{ r.p.waiting ? `${plural(r.p.waiting, 'edit')} to review` : r.p.stopped ? 'The writer stopped' : 'Waiting for your instruction' }}
          </span>
          <PWorking v-else-if="r.p.lane === 'work'" inline label="The writer is drafting" :since="r.p.drafting?.created_at ?? null" />
          <span v-else class="done">{{ r.p.edits ? `${plural(r.p.edits, 'edit')} reviewed` : 'Nothing to review' }}</span>
          <PIcon class="pn-chev" name="right" :size="16" />
        </li>
      </ul>
    </template>
    <PSkeleton v-else :lines="3" />
  </section>
</template>

<style scoped>
.sessions {
  display: flex;
  flex-direction: column;
}

.holders {
  margin-top: var(--pn-space-5);
}

.rows {
  margin: var(--pn-space-5) 0 0;
  padding: 0;
  list-style: none;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, auto) 16px;
  align-items: center;
  gap: var(--pn-space-4);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.row:first-child {
  border-top: 1px solid var(--pn-border);
}

.name {
  overflow: hidden;
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.name:hover {
  text-decoration: none;
}

.yours {
  color: var(--pn-ink);
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.done {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

@container shell-main (max-width: 700px) {
  .row {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-2);
  }

  .row .pn-chev {
    display: none;
  }
}
</style>
