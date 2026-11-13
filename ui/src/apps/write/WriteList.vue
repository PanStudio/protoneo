<script setup lang="ts">
// Your writing sessions. The tally says how many wait on you, how many the
// writer is working in, and how many are done, and filters the list; each row
// says whose move it is and ends on the verb that takes it.
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PFirstTime, { type FirstStop } from '../../kernel/ui/PFirstTime.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PTally, { type TallyItem } from '../../kernel/ui/PTally.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import { byUrgency, plural, sessionAsk as ask, sessionStanding, stoppedSay, turnTrouble, type SessionLane, type SessionStanding } from './progress'
import { useWriteStore, type WriteSessionSummary } from './store'

const FIRST_SESSION: FirstStop[] = [
  { who: 'you', label: 'Choose a manuscript and the work', body: 'One file from a workspace, and either your own instruction or the findings of a review you pick.' },
  { who: 'machines', label: 'The writer proposes edits', body: 'It reads the file and your instruction, and each change comes back as a diff you can read line by line.' },
  { who: 'you', label: 'Keep or set aside each edit', body: 'Nothing counts until you keep it. A review panel can then score the new version beside the old.' },
]
const write = useWriteStore()
const route = useRoute()

const LANES: { id: SessionLane; label: string; tone: TallyItem['tone'] }[] = [
  { id: 'yours', label: 'Waiting on you', tone: 'you' },
  { id: 'work', label: 'At work', tone: 'live' },
  { id: 'done', label: 'Done', tone: 'ok' },
]

interface Row {
  s: WriteSessionSummary
  p: SessionStanding
}

const rows = computed<Row[]>(() => write.sessions.map((s) => ({ s, p: sessionStanding(s) })))
const show = computed(() => (typeof route.query.show === 'string' && LANES.some((l) => l.id === route.query.show) ? (route.query.show as SessionLane) : null))
const shown = computed(() => (show.value ? rows.value.filter((r) => r.p.lane === show.value) : rows.value))
const yours = computed(() =>
  rows.value
    .filter((r) => r.p.lane === 'yours')
    .sort(byUrgency),
)

const tally = computed<TallyItem[]>(() => [
  ...LANES.map((l) => ({
    id: l.id,
    value: rows.value.filter((r) => r.p.lane === l.id).length,
    label: l.label,
    tone: l.tone,
    to: { query: { ...route.query, show: show.value === l.id ? undefined : l.id } },
    active: show.value === l.id,
  })),
  { id: 'all', value: write.sessions.length, label: 'All sessions', to: { query: { ...route.query, show: undefined } }, active: !show.value },
])

const to = (s: WriteSessionSummary) => ({ name: 'write-session', params: { sessionId: s.session_id } })

function lead(r: Row): string {
  const p = r.p
  if (p.waiting) return `Review ${plural(p.waiting, 'proposed edit')} in ${r.s.active_file}`
  if (p.stopped) return `The writer stopped in ${r.s.active_file}`
  return `Ask for an edit in ${r.s.active_file}`
}

function doneWords(p: SessionStanding): string {
  if (!p.edits) return 'No edit to review'
  return p.edits === 1 ? 'The edit is reviewed' : `All ${p.edits} edits reviewed`
}

// Until the list is read the head keeps its button: most lists are not empty,
// and only the first-time screen, which has its own, takes it away.
const read = ref(false)
onMounted(() => void write.loadSessions().finally(() => (read.value = true)))
</script>

<template>
  <PPage title="Sessions" :crumbs="[{ label: 'Write' }]">
    <template #lede>You instruct, the writer edits one manuscript in its workspace, and every edit waits for you to keep or set aside.</template>
    <template v-if="!read || write.sessions.length" #primary>
      <PButton :variant="yours.length ? 'secondary' : 'primary'" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton>
    </template>

    <PEmpty v-if="write.error && !write.sessions.length" title="The sessions did not load" tone="bad" :retry="() => write.loadSessions()" retry-label="Load them again">
      {{ write.error }}
    </PEmpty>
    <PSkeleton v-else-if="write.loading && !write.sessions.length" :lines="5" />
    <PFirstTime v-else-if="!write.sessions.length" eyebrow="Your first session" :stops="FIRST_SESSION" route-label="The route a session walks">
      <template #title>Your manuscript, <em>edited</em> on your word.</template>
      Tell the writer what to change, or hand it what a review found. It proposes; you keep what helps and set aside the rest.
      <template #actions><PButton variant="primary" size="lg" icon="plus" :to="{ name: 'write-new' }">Start a session</PButton></template>
    </PFirstTime>
    <template v-else>
      <PDecision v-if="yours.length === 1" :title="lead(yours[0]!)" class="block">
        <template v-if="yours[0]!.p.stopped">{{ stoppedSay(yours[0]!.p.stopped) }}</template>
        <template v-else-if="yours[0]!.p.waiting">The writer changed the file in place. Keep each edit or set it aside.</template>
        <template v-else>The session has no instruction yet. Say what to change; the edits wait for you.</template>
        <template #primary>
          <PButton variant="primary" icon-right="right" :to="to(yours[0]!.s)">{{ ask(yours[0]!.p).verb }}</PButton>
        </template>
      </PDecision>
      <PDecision v-else-if="yours.length" :title="`${yours.length} sessions wait on you`" class="block">
        <p class="lead-in">Edits to review first, then the oldest.</p>
        <ul class="asks">
          <li v-for="r in yours" :key="r.s.session_id" class="pn-open-row ask">
            <span class="pn-sign pn-sign--ink" aria-hidden="true" />
            <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
            <PIcon class="pn-chev" name="right" :size="16" />
            <span class="when">{{ ask(r.p).say }}</span>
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
          <li v-for="r in shown" :key="r.s.session_id" :class="['pn-open-row', 'row', `is-${r.p.lane}`]">
            <div class="say">
              <RouterLink class="name pn-source-title pn-cover" :to="to(r.s)">{{ r.s.active_file }}</RouterLink>
              <p class="facts">
                <span class="pn-mono path" :title="r.s.workspace_path">{{ r.s.workspace_path }}</span>
                <span>{{ r.s.origin_review_run_id ? 'From a review' : 'From your instructions' }}</span>
                <span v-if="r.p.total">{{ plural(r.p.edits, 'edit') }}</span>
                <span>{{ formatWhen(r.s.updated_at) }}</span>
              </p>
            </div>
            <div class="state">
              <template v-if="r.p.lane === 'yours'">
                <span :class="['yours', { stopped: r.p.stopped && !r.p.waiting }]">
                  <span :class="['pn-sign', r.p.stopped && !r.p.waiting ? 'stop' : 'pn-sign--ink']" aria-hidden="true" />{{ ask(r.p).say }}
                </span>
                <span v-if="r.p.stopped && !r.p.waiting && r.p.stopped.error" class="why" :title="turnTrouble(r.p.stopped.error).full ?? turnTrouble(r.p.stopped.error).say">{{ turnTrouble(r.p.stopped.error).say }}</span>
                <PWorking v-else-if="r.p.drafting" inline label="The writer drafts another" :since="r.p.drafting.created_at" />
              </template>
              <PWorking v-else-if="r.p.lane === 'work'" inline label="The writer is drafting" :since="r.p.drafting?.created_at ?? null" />
              <PStatus v-else status="completed" :label="doneWords(r.p)" />
            </div>
            <PButton size="sm" :variant="r.p.lane === 'yours' ? 'secondary' : 'ghost'" :to="to(r.s)">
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
