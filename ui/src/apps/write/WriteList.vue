<script setup lang="ts">
// Your writing sessions. The tally says how many wait on you, how many the
// writer is working in, and how many are done, and filters the list; each row
// says whose move it is and ends on the verb that takes it.
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PTally, { type TallyItem } from '../../kernel/ui/PTally.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import { plural, sessionProgress, type SessionLane, type SessionProgress } from './progress'
import { useWriteStore, type WriteSession } from './store'

const write = useWriteStore()
const route = useRoute()

const LANES: { id: SessionLane; label: string; tone: TallyItem['tone'] }[] = [
  { id: 'yours', label: 'Waiting on you', tone: 'you' },
  { id: 'work', label: 'At work', tone: 'live' },
  { id: 'done', label: 'Done', tone: 'ok' },
]

interface Row {
  s: WriteSession
  p: SessionProgress | null
}

const rows = computed<Row[]>(() =>
  write.sessions.map((s) => {
    const turns = write.overview[s.session_id]
    return { s, p: turns ? sessionProgress(turns) : null }
  }),
)
const counted = computed(() => write.sessions.length > 0 && rows.value.every((r) => r.p))
const show = computed(() => (typeof route.query.show === 'string' && LANES.some((l) => l.id === route.query.show) ? (route.query.show as SessionLane) : null))
const shown = computed(() => (show.value ? rows.value.filter((r) => r.p?.lane === show.value) : rows.value))
const yours = computed(() =>
  rows.value
    .filter((r) => r.p?.lane === 'yours')
    .sort((a, b) => (b.p!.waiting.length > 0 ? 1 : 0) - (a.p!.waiting.length > 0 ? 1 : 0) || a.s.updated_at.localeCompare(b.s.updated_at)),
)

const tally = computed<TallyItem[]>(() => [
  ...LANES.map((l) => ({
    id: l.id,
    value: counted.value ? rows.value.filter((r) => r.p?.lane === l.id).length : null,
    label: l.label,
    tone: l.tone,
    to: { query: { ...route.query, show: show.value === l.id ? undefined : l.id } },
    active: show.value === l.id,
  })),
  { id: 'all', value: write.sessions.length, label: 'All sessions', to: { query: { ...route.query, show: undefined } }, active: !show.value },
])

const to = (s: WriteSession) => ({ name: 'write-session', params: { sessionId: s.session_id } })

/** What waits on you in a session, as the row's state and its verb. */
function ask(p: SessionProgress): { say: string; verb: string } {
  if (p.waiting.length) return { say: `${plural(p.waiting.length, 'edit')} ${p.waiting.length === 1 ? 'waits' : 'wait'} for you`, verb: 'Review edits' }
  if (p.stopped) return { say: 'The writer stopped', verb: 'Ask again' }
  return { say: 'Waiting for your first instruction', verb: 'Ask for an edit' }
}

function lead(r: Row): string {
  const p = r.p!
  if (p.waiting.length) return `Review ${plural(p.waiting.length, 'proposed edit')} in ${r.s.active_file}`
  if (p.stopped) return `The writer stopped in ${r.s.active_file}`
  return `Ask for an edit in ${r.s.active_file}`
}

function doneWords(p: SessionProgress): string {
  if (!p.edits.length) return 'No edit to review'
  return p.edits.length === 1 ? 'The edit is reviewed' : `All ${p.edits.length} edits reviewed`
}

onMounted(async () => {
  await write.loadSessions()
  await write.loadOverview()
})
</script>

<template>
  <PPage title="Sessions" :crumbs="[{ label: 'Write' }]">
    <template #lede>You instruct, the writer edits one manuscript in its workspace, and every edit waits for you to keep or set aside.</template>
    <template v-if="write.sessions.length" #primary>
      <PButton :variant="yours.length ? 'secondary' : 'primary'" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
    </template>

    <PEmpty v-if="write.error && !write.sessions.length" title="The sessions did not load" tone="bad">
      {{ write.error }}
      <template #actions><PButton size="sm" @click="write.loadSessions()">Load them again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="write.loading && !write.sessions.length" :lines="5" />
    <PEmpty v-else-if="!write.sessions.length" title="No sessions yet." icon="edit">
      A session pairs one manuscript file with the writer. You say what to change; it proposes edits, and none is kept until you keep it.
      <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton></template>
    </PEmpty>
    <template v-else>
      <PDecision v-if="yours.length === 1" :title="lead(yours[0]!)" class="block">
        <template v-if="yours[0]!.p!.stopped">{{ yours[0]!.p!.stopped.error || 'The last turn ended without an edit.' }}</template>
        <template v-else-if="yours[0]!.p!.waiting.length">The writer changed the file in place. Keep each edit or set it aside.</template>
        <template v-else>The session has no instruction yet. Say what to change; the edits wait for you.</template>
        <template #primary>
          <PButton variant="primary" icon-right="right" :to="to(yours[0]!.s)">{{ ask(yours[0]!.p!).verb }}</PButton>
        </template>
      </PDecision>
      <PDecision v-else-if="yours.length" :title="`${yours.length} sessions wait on you`" class="block">
        <p class="lead-in">Edits to review first, then the oldest.</p>
        <ul class="asks">
          <li v-for="r in yours" :key="r.s.session_id" class="pn-open-row ask">
            <span class="pn-sign pn-sign--ink" aria-hidden="true" />
            <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
            <PIcon class="pn-chev" name="right" :size="16" />
            <span class="when">{{ ask(r.p!).say }}</span>
          </li>
        </ul>
      </PDecision>

      <section class="block" aria-labelledby="ws-h">
        <h2 id="ws-h" class="pn-sr-only">Every session</h2>
        <PTally :items="tally" label="Sessions by whose move it is; pick one to show only those" />
        <PEmpty v-if="!shown.length" title="No session in this state">
          Pick another count above, or show every session.
          <template #actions><PButton size="sm" :to="{ query: { ...route.query, show: undefined } }">Show all sessions</PButton></template>
        </PEmpty>
        <ul v-else class="list">
          <li v-for="r in shown" :key="r.s.session_id" :class="['pn-open-row', 'row', r.p ? `is-${r.p.lane}` : '']">
            <div class="say">
              <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
              <p class="facts">
                <span class="pn-mono path" :title="r.s.workspace_path">{{ r.s.workspace_path }}</span>
                <span>{{ r.s.origin_review_run_id ? 'From a review' : 'From your instructions' }}</span>
                <span v-if="r.p?.total">{{ plural(r.p.edits.length, 'edit') }}</span>
                <span>{{ formatWhen(r.s.updated_at) }}</span>
              </p>
            </div>
            <div class="state">
              <span v-if="!r.p" class="pn-faint">Reading its turns</span>
              <template v-else-if="r.p.lane === 'yours'">
                <span :class="['yours', { stopped: r.p.stopped && !r.p.waiting.length }]">
                  <span :class="['pn-sign', r.p.stopped && !r.p.waiting.length ? 'stop' : 'pn-sign--ink']" aria-hidden="true" />{{ ask(r.p).say }}
                </span>
                <span v-if="r.p.stopped && !r.p.waiting.length && r.p.stopped.error" class="why">{{ r.p.stopped.error }}</span>
                <PWorking v-else-if="r.p.drafting" inline label="The writer drafts another" :since="r.p.drafting.created_at" />
              </template>
              <PWorking v-else-if="r.p.lane === 'work'" inline label="The writer is drafting" :since="r.p.drafting?.created_at ?? null" />
              <PStatus v-else status="completed" :label="doneWords(r.p)" />
            </div>
            <PButton v-if="r.p" size="sm" :variant="r.p.lane === 'yours' ? 'secondary' : 'ghost'" :to="to(r.s)">
              {{ r.p.lane === 'yours' ? ask(r.p).verb : r.p.lane === 'work' ? 'Watch' : 'Open' }}
            </PButton>
            <PIcon class="pn-chev" name="right" :size="16" />
          </li>
        </ul>
      </section>
    </template>
  </PPage>
</template>

<style scoped>
.block + .block {
  margin-top: var(--pn-rhythm);
}

.lead-in {
  margin: 0 0 var(--pn-space-2);
}

.asks,
.list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.ask {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 2px var(--pn-space-3);
  padding: var(--pn-space-2) 0;
  border-top: 1px solid var(--pn-ink-soft);
}

.ask .when {
  grid-column: 2;
}

.ask .name {
  font-size: var(--pn-text-md);
}

.when {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

/* A session: the file and its facts, whose move it is, the verb that takes it. */
.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(200px, 30%) auto auto;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-gutter);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  overflow-wrap: anywhere;
}

.name:hover {
  text-decoration: none;
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.path {
  max-width: 36ch;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.state {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.yours {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  color: var(--pn-ink);
  font-weight: 600;
}

.yours.stopped {
  color: var(--pn-danger);
}

.stop {
  border-radius: 50%;
  background: var(--pn-danger);
}

.why {
  overflow: hidden;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@container shell-main (max-width: 700px) {
  /* On a phone the title takes the whole line; whose move it is and the verb share the next. */
  .row {
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    row-gap: var(--pn-space-3);
  }

  .row > :first-child {
    grid-column: 1 / -1;
  }

  .state {
    grid-column: 1;
  }

  .row > :deep(.pn-btn) {
    grid-column: 2;
  }

  .pn-chev {
    display: none;
  }
}
</style>
