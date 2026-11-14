<script setup lang="ts">
// First-run setup (/setup): a guided path, not a wall of checks. The next
// thing you must do leads as the one decision, with why. Below it the four
// steps run down a numbered spine: what the machines checked in pencil, what
// you do in ink. Done steps fold to one line; experts can open any step and
// act on it out of order. Beside the path, a slip of where you stand.
// Zero domain vocabulary (rule 2); app routes come from the injected registry.
import { computed, onMounted, ref } from 'vue'
import { useKernelServices } from '../services'
import { useRunsStore } from '../stores/runs'
import { useSettingsStore } from '../stores/settings'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStepHead from '../ui/PStepHead.vue'
import CopyCommand from '../settings/CopyCommand.vue'
import { GATEWAY_LABEL } from '../settings/gateway'
import LineupHowTo from '../settings/LineupHowTo.vue'
import { fixedOutside, guideFor, STEP_GUIDE } from './guide'
import HowItWorks from './HowItWorks.vue'
import { deriveSetupSteps, markSetupVisited, readCompletedSteps, sourceTally, writeCompletedSteps, type SetupStep, type SetupStepId } from './setup'

const { apps } = useKernelServices()
const system = useSystemStore()
const sources = useSourcesStore()
const runs = useRunsStore()
const settings = useSettingsStore()

const completed = ref<Set<SetupStepId>>(readCompletedSteps())
const opened = ref<Set<SetupStepId>>(new Set())

const tally = computed(() => sourceTally(sources.items))
const steps = computed(() =>
  deriveSetupSteps({
    health: system.health,
    lineup: system.lineup,
    subscriptions: system.subscriptions,
    catalogCount: system.catalog.length,
    ...tally.value,
    runCount: runs.items.length,
    completedSteps: completed.value,
    apps,
  }),
)

const doneCount = computed(() => steps.value.filter((s) => s.state === 'done').length)
const nextStep = computed<SetupStep | null>(() => steps.value.find((s) => s.state !== 'done') ?? null)
const lead = computed(() =>
  nextStep.value ? guideFor(nextStep.value, system.health?.gateway) : null,
)
// Only a gateway fault is fixed outside the app and then checked again; a seat
// waiting on a sign-in keeps its step's own action (Open subscriptions).
const gatewayLead = computed(() => !!nextStep.value && fixedOutside(nextStep.value, system.health?.gateway))
// No lineup yet: the steps happen in a terminal, so the lead shows them and then asks to check again.
const howTo = computed(() => nextStep.value?.id === 'seats' && !system.lineup)
const checkLead = computed(() => gatewayLead.value || howTo.value)
const checking = computed(() => system.status === 'loading')
const loaded = computed(() => system.status === 'ready' || !!system.health)

// Program and documents can be marked done by hand; models and seats are checked live.
const manual = (id: SetupStepId) => !STEP_GUIDE[id].checked

function toggleManual(id: SetupStepId): void {
  const next = new Set(completed.value)
  if (!next.delete(id)) next.add(id)
  completed.value = next
  writeCompletedSteps(next)
}

function toggleOpen(id: SetupStepId): void {
  const next = new Set(opened.value)
  if (!next.delete(id)) next.add(id)
  opened.value = next
}

// The step in the list points back up to the lead, where its one action lives.
function toLead(): void {
  const el = document.getElementById('setup-lead')
  if (!el) return
  el.scrollIntoView({ behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' })
  el.querySelector<HTMLElement>('.acts .pn-btn--primary')?.focus({ preventScroll: true })
}

function stateWords(step: SetupStep): string {
  if (step.state === 'done') return 'Done'
  if (step.state === 'attention') return 'Needs attention'
  return step.id === nextStep.value?.id ? 'Next' : 'Later'
}

function headOf(s: SetupStep) {
  return {
    title: STEP_GUIDE[s.id].instruction,
    step: s.number,
    of: steps.value.length,
    owner: s.state === 'done' && STEP_GUIDE[s.id].checked ? ('machine' as const) : ('human' as const),
    status: stateWords(s),
  }
}

// The lineup's distinct models, then any your own servers offer besides.
const models = computed(() => {
  const lineup = new Set(system.lineup?.roles.map((r) => r.modelKey) ?? []).size
  const found = system.catalog.length
  const parts = [system.lineup ? `${lineup} in the lineup` : null, found ? `${found} on your servers` : null].filter(Boolean)
  return parts.join(', ') || 'None yet'
})

const stand = computed(() => {
  const live = system.subscriptions.filter((s) => !s.legacy)
  return [
    { k: 'Gateway', v: GATEWAY_LABEL[system.health?.gateway.state ?? 'unknown'] },
    { k: 'Lineup', v: system.lineup ? `${system.lineup.name}, ${system.lineup.roles.length} seats` : 'None in use' },
    { k: 'Cloud sign-ins', v: `${live.filter((s) => s.loggedIn).length} of ${live.length}` },
    { k: 'Models', v: models.value },
    { k: 'Sources', v: `${sources.items.length}${tally.value.sourceFailed ? `, ${tally.value.sourceFailed} could not be read` : ''}` },
    { k: 'Runs', v: `${runs.items.length}` },
  ]
})

function reload(): void {
  void system.load()
  void settings.load()
  void sources.load()
  void runs.load({})
}

onMounted(() => {
  markSetupVisited()
  if (system.status === 'idle') void system.load()
  if (settings.status === 'idle') void settings.load()
  if (sources.status === 'idle') void sources.load()
  if (runs.status === 'idle') void runs.load({})
})
</script>

<template>
  <PPage title="Set up ProtoNeo" class="setup">
    <template #meta><span><span class="pn-num">{{ doneCount }} of {{ steps.length }}</span> steps done</span></template>
    <template #lede>
      Four steps from a fresh install to your first run. Machines do the reading and drafting; you decide what counts.
      They check what they can here and say so. Set up already? Open any step below, or <RouterLink to="/">go home</RouterLink>.
    </template>
    <template #actions>
      <PButton v-if="!checkLead" icon="refresh" :loading="checking" @click="reload">Check again</PButton>
    </template>

    <PEmpty v-if="system.status === 'error'" title="Could not ask the machines how they stand" tone="bad" :retry="reload">
      The server did not answer: {{ system.error?.message }}
    </PEmpty>
    <PSkeleton v-else-if="!loaded" :lines="8" />
    <div v-else class="pn-flow">
      <div class="path">
        <PDecision
          v-if="nextStep && lead"
          id="setup-lead"
          :class="{ 'lead-howto': howTo }"
          :title="lead.instruction"
          state="waiting"
          :step="`Step ${nextStep.number} of ${steps.length}`"
        >
          <p>{{ lead.why }}</p>
          <p v-if="STEP_GUIDE[nextStep.id].checked" :class="['seen', { warn: nextStep.state === 'attention' }]">
            <span class="pn-sign pn-sign--pencil" aria-hidden="true" />{{ nextStep.summary }}
          </p>
          <LineupHowTo v-if="howTo" class="howto" :lineups="settings.lineups" />
          <template #secondary>
            <PButton v-if="manual(nextStep.id)" variant="ghost" @click="toggleManual(nextStep.id)">I did this already</PButton>
            <PButton v-else-if="gatewayLead" variant="ghost" to="/settings">See every check</PButton>
          </template>
          <template #primary>
            <PButton v-if="checkLead" variant="primary" icon="refresh" :loading="checking" @click="reload">
              Check again
            </PButton>
            <PButton v-else variant="primary" :to="nextStep.actionTo">{{ nextStep.actionLabel }}</PButton>
          </template>
        </PDecision>
        <PDecision v-else title="You are set up" state="done" eyebrow="Ready" :step="`${steps.length} of ${steps.length} steps done`">
          <p>The machines answer, the seats are filled, and work has started. Settings keeps the details.</p>
          <template #primary><PButton variant="primary" to="/">Open home</PButton></template>
        </PDecision>

        <HowItWorks :lineup="system.lineup" />

        <ol class="pn-steps" aria-label="Setup steps">
          <li v-for="s in steps" :key="s.id" :class="['pn-step', `is-${s.state}`, { folded: s.state === 'done' && !opened.has(s.id) }]">
            <span class="pn-step-n" aria-hidden="true">
              <PIcon v-if="s.state === 'done'" name="check" :size="15" />
              <template v-else>{{ s.number }}</template>
            </span>

            <div v-if="s.state === 'done' && !opened.has(s.id)" class="done-line">
              <span class="pn-sr-only">Step {{ s.number }}, done:</span>
              <b>{{ STEP_GUIDE[s.id].instruction }}</b>
              <span class="pn-muted sum">{{ s.summary }}</span>
              <button type="button" class="open" :aria-expanded="false" @click="toggleOpen(s.id)">Show</button>
            </div>
            <template v-else>
              <PStepHead v-if="s.id === nextStep?.id" v-bind="headOf(s)" />
              <PStepHead v-else v-bind="headOf(s)">{{ STEP_GUIDE[s.id].why }}</PStepHead>
              <p v-if="STEP_GUIDE[s.id].checked || s.state === 'done'" class="seen">
                <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
                <span>{{ s.summary }}</span>
              </p>
              <p v-if="s.detail" class="detail">{{ s.detail }}</p>
              <button v-if="s.id === nextStep?.id" type="button" class="here" @click="toLead">
                <PIcon class="up" name="down" :size="14" />The next thing to do is above
              </button>
              <div v-else class="acts">
                <PButton size="sm" :to="s.actionTo">{{ s.actionLabel }}</PButton>
                <PButton v-if="s.secondaryLabel && s.secondaryTo" size="sm" variant="ghost" :to="s.secondaryTo">{{ s.secondaryLabel }}</PButton>
                <PButton v-if="manual(s.id) && (s.state !== 'done' || completed.has(s.id))" size="sm" variant="ghost" @click="toggleManual(s.id)">
                  {{ completed.has(s.id) ? 'Mark as not done' : 'I did this already' }}
                </PButton>
                <button v-if="s.state === 'done'" type="button" class="open" :aria-expanded="true" @click="toggleOpen(s.id)">Fold</button>
              </div>
            </template>
          </li>
        </ol>
      </div>

      <aside class="pn-slip pn-note" aria-labelledby="stand-h">
        <div class="body">
          <h2 id="stand-h" class="pn-note-head">Where you stand</h2>
          <dl>
            <template v-for="row in stand" :key="row.k">
              <dt>{{ row.k }}</dt>
              <dd class="pn-num">{{ row.v }}</dd>
            </template>
          </dl>
          <p class="pn-faint note">
            Your work is kept in your data folder on this machine. Cloud seats send what they read to their provider. To see where the folder is:
          </p>
          <CopyCommand command="protoneo data" />
          <RouterLink to="/settings" class="more">All readiness checks</RouterLink>
        </div>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.setup {
  --pn-page-max: calc(1120px + 2 * var(--pn-page-pad));
}

.path {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
}

.seen {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.seen.warn {
  color: var(--pn-warn);
}

.here {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: inherit;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  cursor: pointer;
}

.here:hover {
  text-decoration: underline;
}

.here .up {
  transform: rotate(180deg);
}

/* The lead's own steps sit in the decision, a little apart from its why. */
.howto {
  margin-top: var(--pn-space-3);
}

/* With steps to follow, Check again waits at the bottom, beside the last one. */
.pn-decision.lead-howto {
  align-items: flex-end;
}

.detail {
  max-width: 68ch;
}

.seen + .detail {
  margin-left: calc(var(--pn-sign) + var(--pn-space-3));
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.pn-step.is-done .pn-step-n {
  border-color: var(--pn-border-strong);
  color: var(--pn-ok);
}

.pn-step.is-attention .pn-step-n {
  border-color: var(--pn-warn);
  color: var(--pn-warn);
}

/* A done step folds to one line on the spine. */
.pn-step.folded {
  padding-bottom: var(--pn-space-5);
}

.done-line {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  min-height: 32px;
  padding-top: 6px;
  font-size: var(--pn-text-sm);
}

.done-line b {
  font-weight: 600;
}

.sum {
  flex: 1 1 200px;
  min-width: 0;
}

.open {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  font-size: var(--pn-text-sm);
  cursor: pointer;
}

.open:hover {
  text-decoration: underline;
}

.note {
  font-size: var(--pn-text-sm);
}

.more {
  font-size: var(--pn-text-sm);
}

@media (max-width: 600px) {
  .done-line {
    padding-top: 0;
  }
}
</style>
