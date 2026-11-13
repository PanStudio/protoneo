<script setup lang="ts">
// The write app's panel on Home: who holds your sessions, as one strip (ink is
// yours, pencil the writer's), then the latest few with the verb that takes them.
import { computed, onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { plural, sessionProgress, type SessionLane } from './progress'
import { useWriteStore, type WriteSession } from './store'

const write = useWriteStore()
const HOLDERS: { id: SessionLane; label: string }[] = [
  { id: 'yours', label: 'with you' },
  { id: 'work', label: 'with the writer' },
  { id: 'done', label: 'done' },
]
const rows = computed(() =>
  write.sessions.flatMap((s) => {
    const turns = write.overview[s.session_id]
    return turns ? [{ s, p: sessionProgress(turns) }] : []
  }),
)
const held = computed(() => HOLDERS.map((h) => ({ ...h, n: rows.value.filter((r) => r.p.lane === h.id).length })))
const recent = computed(() => rows.value.slice(0, 4))
const to = (s: WriteSession) => ({ name: 'write-session', params: { sessionId: s.session_id } })

onMounted(async () => {
  await write.loadSessions()
  await write.loadOverview()
})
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
      <div class="hold" role="img" :aria-label="held.filter((h) => h.n).map((h) => `${h.n} ${h.label}`).join(', ')">
        <span v-for="h in held.filter((x) => x.n)" :key="h.id" :class="['seg', h.id]" :style="{ flexGrow: h.n }" />
      </div>
      <ul class="legend">
        <li v-for="h in held" :key="h.id" :class="[h.id, { none: !h.n }]"><span class="key" aria-hidden="true" /><b class="pn-num">{{ h.n }}</b> {{ h.label }}</li>
      </ul>

      <ul class="rows">
        <li v-for="r in recent" :key="r.s.session_id" class="row pn-open-row">
          <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
          <span v-if="r.p.lane === 'yours'" class="yours">
            {{ r.p.waiting.length ? `${plural(r.p.waiting.length, 'edit')} to review` : r.p.stopped ? 'The writer stopped' : 'Waiting for your instruction' }}
          </span>
          <PWorking v-else-if="r.p.lane === 'work'" inline label="The writer is drafting" :since="r.p.drafting?.created_at ?? null" />
          <span v-else class="done">{{ r.p.edits.length ? `${plural(r.p.edits.length, 'edit')} reviewed` : 'Nothing to review' }}</span>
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

/* Who holds the sessions, as one strip: ink is yours, pencil the writer's. */
.hold {
  display: flex;
  gap: 3px;
  height: 14px;
  margin-top: var(--pn-space-5);
}

.seg {
  flex-basis: 0;
  min-width: 8px;
  border-radius: 3px;
}

.seg.yours,
.legend .yours .key {
  background: var(--pn-ink);
}

.seg.work,
.legend .work .key {
  background: var(--pn-hatch);
  background-size: 10px 10px;
  box-shadow: inset 0 0 0 1px var(--pn-pencil-line);
}

.seg.work {
  animation: pn-march var(--pn-dur-march) linear infinite;
}

.seg.done,
.legend .done .key {
  background: var(--pn-graphite);
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.legend b {
  color: var(--pn-text);
  font-weight: 650;
}

.legend .yours b {
  color: var(--pn-ink);
}

.legend .none,
.legend .none b {
  color: var(--pn-text-faint);
}

.legend .none b {
  font-weight: 500;
}

.key {
  width: 10px;
  height: 10px;
  border-radius: 2px;
}

.legend .none .key {
  background: none;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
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

@media (prefers-reduced-motion: reduce) {
  .seg.work {
    animation: none;
  }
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
