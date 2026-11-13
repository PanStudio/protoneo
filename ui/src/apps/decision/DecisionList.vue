<script setup lang="ts">
// Decision runs on this server, newest first, and the programs a new one can
// use. The tally says how many wait on you, how many panels are at work, how
// many you decided and how many stopped, and filters the list; each row says
// whose move it is and ends on the verb that takes it.
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import type { RunInfo } from '../../kernel/run/adapters'
import { runWords, seriesColor } from '../../kernel/run/display'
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
import { formatDuration, formatWhen } from '../../kernel/ui/status'
import { optionLabels } from './api'
import { byUrgency, decisionAsk, decisionChosen, decisionLane, type DecisionLane } from './lanes'
import { useDecisionStore } from './store'

const FIRST_DECISION: FirstStop[] = [
  { who: 'you', label: 'Bring a decision record', body: 'The record and the options it weighed: an architecture decision, a design review, any choice with evidence.' },
  { who: 'machines', label: 'The panel argues it', body: 'Assessors read the record, an advocate argues for each option, and a judge weighs what they found.' },
  { who: 'you', label: 'Choose', body: 'The panel proposes an option and says whether the record supports the choice it made.' },
]
const store = useDecisionStore()
const route = useRoute()
onMounted(() => void store.load())

const LANES: { id: DecisionLane; label: string; tone: TallyItem['tone'] }[] = [
  { id: 'yours', label: 'Waiting on you', tone: 'you' },
  { id: 'work', label: 'At work', tone: 'live' },
  { id: 'decided', label: 'Decided', tone: 'ok' },
  { id: 'stopped', label: 'Stopped', tone: 'bad' },
]
const lane = (r: RunInfo) => decisionLane(r, store.choiceOf(r.runId))
const ask = decisionAsk
const words = (r: RunInfo) => runWords(r.status, r.error, r.stopReason)

const show = computed(() => (typeof route.query.show === 'string' && LANES.some((l) => l.id === route.query.show) ? (route.query.show as DecisionLane) : null))
const shown = computed(() => (show.value ? store.runs.filter((r) => lane(r) === show.value) : store.runs))
const yours = computed(() => store.runs.filter((r) => lane(r) === 'yours').sort(byUrgency))
const tally = computed<TallyItem[]>(() => [
  ...LANES.map((l) => ({
    id: l.id,
    value: store.runs.filter((r) => lane(r) === l.id).length,
    label: l.label,
    tone: l.tone,
    to: { query: { ...route.query, show: show.value === l.id ? undefined : l.id } },
    active: show.value === l.id,
  })),
  { id: 'all', value: store.runs.length, label: 'All decisions', to: { query: { ...route.query, show: undefined } }, active: !show.value },
])

const to = (r: RunInfo) => `/decision/runs/${r.runId}`
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
function facts(r: RunInfo): string[] {
  const n = Object.keys(optionLabels(r.meta)).length
  const took = r.finishedAt ? formatDuration(num(r.usage.wall_seconds)) : ''
  return [formatWhen(r.createdAt), n ? `${n} ${n === 1 ? 'option' : 'options'}` : '', took ? `argued for ${took}` : ''].filter(Boolean)
}
</script>

<template>
  <PPage title="Decisions">
    <template #lede>A panel weighs a decision record: which option its evidence favors, and whether the record supports the choice it made. You decide.</template>
    <template v-if="store.runs.length || store.status === 'idle' || store.status === 'loading'" #primary>
      <PButton :variant="yours.length ? 'secondary' : 'primary'" icon="plus" to="/decision/new">Start a decision</PButton>
    </template>

    <PEmpty v-if="store.status === 'error'" title="The decisions did not load" tone="bad" :retry="() => store.load()" retry-label="Load them again">
      {{ store.error?.message }}
    </PEmpty>
    <PSkeleton v-else-if="store.status !== 'ready' && !store.runs.length" :lines="5" />
    <PFirstTime v-else-if="!store.runs.length" eyebrow="Your first decision" :stops="FIRST_DECISION" route-label="The route a decision walks">
      <template #title>Every option <em>argued</em>, the choice yours.</template>
      Put a decision record to a panel. It tells you which option the evidence favors and where the record falls short.
      <template #actions><PButton variant="primary" size="lg" icon="plus" to="/decision/new">Start a decision</PButton></template>
    </PFirstTime>
    <template v-else>
      <PDecision v-if="yours.length === 1" :title="`${ask(yours[0]!).verb}: ${yours[0]!.title || yours[0]!.runId}`" class="block">
        <template v-if="yours[0]!.status === 'awaiting_human'">A seat on this panel is yours; it holds until you answer.</template>
        <template v-else-if="yours[0]!.status === 'paused'">You paused it; it goes on when you resume it.</template>
        <template v-else>The panel has proposed an option. Read its record and choose.</template>
        <template #primary>
          <PButton variant="primary" icon-right="right" :to="to(yours[0]!)">{{ ask(yours[0]!).verb }}</PButton>
        </template>
      </PDecision>
      <PDecision v-else-if="yours.length" :title="`${yours.length} decisions wait on you`" class="block">
        <p class="lead-in">Answers first, since the panel holds for them; then the oldest.</p>
        <ul class="asks">
          <li v-for="r in yours" :key="r.runId" class="pn-open-row ask">
            <span class="pn-sign pn-sign--ink" aria-hidden="true" />
            <RouterLink class="name pn-source-title pn-cover" :to="to(r)">{{ r.title || r.runId }}</RouterLink>
            <PIcon class="pn-chev" name="right" :size="16" />
            <span class="when">{{ ask(r).say }}</span>
          </li>
        </ul>
      </PDecision>

      <section class="block" aria-labelledby="dl-h">
        <h2 id="dl-h" class="pn-sr-only">Every decision</h2>
        <PTally :items="tally" label="Decisions by whose move it is; pick one to show only those" />
        <PEmpty v-if="!shown.length" title="No decision in this state">
          Pick another count above, or show every decision.
          <template #actions><PButton size="sm" :to="{ query: { ...route.query, show: undefined } }">Show all decisions</PButton></template>
        </PEmpty>
        <ul v-else class="rows">
          <li v-for="r in shown" :key="r.runId" :class="['row', 'pn-open-row', `is-${lane(r)}`]">
            <div class="say">
              <RouterLink :to="to(r)" class="pn-cover pn-source-title name">{{ r.title || r.runId }}</RouterLink>
              <p class="facts">
                <span v-for="f in facts(r)" :key="f">{{ f }}</span>
                <span class="pn-mono id">{{ r.runId }}</span>
              </p>
            </div>
            <div class="state">
              <span v-if="lane(r) === 'yours'" class="yours"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ ask(r).say }}</span>
              <PWorking
                v-else-if="lane(r) === 'work'" inline :state="r.status === 'running' ? 'working' : 'queued'"
                :label="r.status === 'running' ? 'The panel is deliberating' : 'Waiting for a machine'" :since="r.startedAt"
              />
              <PStatus v-else-if="lane(r) === 'decided'" status="completed" :label="decisionChosen(r, store.choiceOf(r.runId))" />
              <template v-else>
                <PStatus :status="r.status" :label="words(r).sentence ? 'Stopped' : words(r).label" />
                <span v-if="words(r).sentence" class="why">{{ words(r).sentence }}</span>
              </template>
            </div>
            <PButton size="sm" :variant="lane(r) === 'yours' ? 'secondary' : 'ghost'" :to="to(r)">
              {{ lane(r) === 'yours' ? ask(r).verb : lane(r) === 'work' ? 'Watch' : lane(r) === 'stopped' ? 'See why' : 'Open' }}
            </PButton>
            <PIcon name="right" :size="16" class="pn-chev" />
          </li>
        </ul>
      </section>
    </template>

    <section v-if="store.programs.length" class="block programs" aria-labelledby="dp-h">
      <header class="pn-section-head">
        <div>
          <h2 id="dp-h">Programs</h2>
          <p>How a decision panel is seated and how long it argues.</p>
        </div>
      </header>
      <article v-for="p in store.programs" :key="p.programId" class="prog">
        <div class="about">
          <h3>{{ p.name }} <span class="pn-mono pn-faint">{{ p.programId }}</span></h3>
          <p class="pn-muted">{{ p.description }}</p>
        </div>
        <dl class="pfacts">
          <dt>Assessors</dt>
          <dd>
            <span v-for="(a, i) in p.assessors" :key="a.roleId" class="pn-who" :style="{ '--who': seriesColor(i) }">{{ a.displayRole }}</span>
          </dd>
          <dt>Advocates</dt>
          <dd>One for each option</dd>
          <dt>Decides</dt>
          <dd>{{ p.adjudicator?.displayRole ?? 'A judge' }}, after {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument</dd>
        </dl>
      </article>
    </section>
  </PPage>
</template>

<style scoped>
/* One move on top, the tally that filters, ruled rows with the verb at the right edge; programs below as a ruled ledger. */
.block + .block {
  margin-top: var(--pn-rhythm);
}

.lead-in {
  margin: 0 0 var(--pn-space-2);
}

.asks,
.rows {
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

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(200px, 32%) auto auto;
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

.id {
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

.why {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.programs {
  margin-top: var(--pn-rhythm);
}

.prog {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  gap: var(--pn-space-3) var(--pn-space-6);
  padding: var(--pn-space-4) 0;
  border-bottom: 1px solid var(--pn-border);
}

.prog h3 {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.prog h3 .pn-mono {
  font-size: var(--pn-text-xs);
}

.about p {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
}

.pfacts {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr);
  gap: var(--pn-space-1) var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-text-sm);
}

.pfacts dt {
  color: var(--pn-text-faint);
}

.pfacts dd {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 14px;
  margin: 0;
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

  .prog {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
