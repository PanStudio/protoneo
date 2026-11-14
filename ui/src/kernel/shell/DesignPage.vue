<script setup lang="ts">
// The vocabulary on one page (spec 09, round 2): every part of the three
// materials in each of its states, for designers and for anyone checking a
// change. Sample words only; nothing here reads or writes the server.
import { ref } from 'vue'
import PButton from '../ui/PButton.vue'
import DesignDirections from './DesignDirections.vue'
import DesignStates from './DesignStates.vue'
import PConfidence from '../ui/PConfidence.vue'
import PDecision from '../ui/PDecision.vue'
import PExchange, { type ExchangeState } from '../ui/PExchange.vue'
import PFirstTime, { type FirstStop } from '../ui/PFirstTime.vue'
import PGate from '../ui/PGate.vue'
import PGrounding from '../ui/PGrounding.vue'
import PHolders, { type Holder } from '../ui/PHolders.vue'
import PMaterials from '../ui/PMaterials.vue'
import type { Move } from '../ui/move'
import PPage from '../ui/PPage.vue'
import PPageStrip from '../ui/PPageStrip.vue'
import PProvenance from '../ui/PProvenance.vue'
import PRoute, { type RouteLeg } from '../ui/PRoute.vue'
import PRouteMove from '../ui/PRouteMove.vue'
import PStepHead from '../ui/PStepHead.vue'
import PSteer from '../ui/PSteer.vue'
import PTally, { type TallyItem } from '../ui/PTally.vue'
import PVerdict, { type VerdictValue } from '../ui/PVerdict.vue'
import PWorking from '../ui/PWorking.vue'

const WORDS =
  'The method claims the controller keeps overhead under two percent, but the evaluation reports one cluster at one load. A second site, or a sweep over arrival rates, would show whether the bound holds where it matters. The claim may still be right; the evidence offered does not yet carry it.'
const states: ExchangeState[] = ['idle', 'streaming', 'loading', 'accepted', 'edited', 'rejected', 'stale', 'error']
const picked = ref<Record<string, ExchangeState>>({ a: 'idle' })
const ask = ref('Where does the source measure overhead under load?')
const verdict = ref<VerdictValue | null>(null)
const view = ref('panel')
const startedAt = new Date(Date.now() - 4 * 60_000 - 12_000).toISOString()
const legs: RouteLeg[] = [
  { id: 'source', label: 'Source', stages: [{ id: 'in', label: 'Intake', owner: 'machine', state: 'done' }, { id: 'read', label: 'Read', owner: 'machine', state: 'done' }] },
  { id: 'panel', label: 'Panel', stages: [{ id: 'seats', label: 'Seats', owner: 'machine', state: 'done', detail: '5 seats' }, { id: 'debate', label: 'Debate', owner: 'machine', state: 'running', detail: '3 of 5 seats' }] },
  { id: 'agenda', label: 'Agenda', stages: [{ id: 'gate', label: 'Checkpoint', owner: 'human', state: 'waiting', detail: 'Waiting on you' }] },
  { id: 'yours', label: 'Your verdict', stages: [{ id: 'draft', label: 'Draft', owner: 'machine', state: 'queued' }, { id: 'sign', label: 'Sign', owner: 'human', state: 'queued' }] },
  { id: 'export', label: 'Export', stages: [{ id: 'out', label: 'Export', owner: 'human', state: 'queued' }] },
  { id: 'record', label: 'Record', stages: [], detail: '128 events' },
]
const move: Move = { state: 'waiting', step: 'Step 3 of 5', title: 'Settle the agenda: 4 questions', why: 'The debate takes only the questions you keep.', go: { id: 'agenda', label: 'Open the agenda' } }
const holders: Holder[] = [
  { id: 'yours', label: 'with you', n: 3, tone: 'yours' },
  { id: 'work', label: 'with the panel', n: 5, tone: 'work' },
  { id: 'stopped', label: 'stopped', n: 1, tone: 'stopped' },
  { id: 'done', label: 'done', n: 8, tone: 'done' },
  { id: 'set', label: 'set aside', n: 0, tone: 'done' },
]
const tally: TallyItem[] = [
  { id: 'yours', value: 3, label: 'Waiting on you', tone: 'you', active: true },
  { id: 'panel', value: 5, label: 'With the panel', tone: 'live' },
  { id: 'stopped', value: 0, label: 'Stopped', tone: 'bad' },
  { id: 'done', value: null, label: 'Done', tone: 'ok' },
]
const stops: FirstStop[] = [
  { who: 'you', label: 'Add the paper', body: 'A PDF and the program it is for.' },
  { who: 'machines', label: 'The panel drafts', body: 'Seats read it and propose answers, each with its quotes.' },
  { who: 'you', label: 'You decide', body: 'Accept, edit or set aside each answer, then sign.' },
]
const scale = [
  { value: 1, label: 'Reject' },
  { value: 2, label: 'Weak reject' },
  { value: 3, label: 'Borderline' },
  { value: 4, label: 'Weak accept' },
  { value: 5, label: 'Accept' },
]
</script>

<template>
  <PPage title="Design vocabulary">
    <template #lede>Paper is the input, pencil is the machine, ink is you. Each part below is shown in the states it can take.</template>
    <div class="gallery">
      <DesignDirections />
      <DesignStates />

      <section class="band">
        <h2 class="pn-eyebrow">Signs and materials</h2>
        <PMaterials :signer="{ who: 'Reader', model: 'qwen3-32b', where: 'network' }" />
        <PMaterials variant="legend" />
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">Route and step</h2>
        <PRoute v-model="view" :legs="legs" label="Sample route" />
        <PRouteMove v-model="view" :legs="legs" :move="move" label="Sample route with its move" @go="(id) => (view = id)" />
        <PStepHead title="Settle the agenda before the debate" :step="3" :of="5" owner="human" status="Waiting on you">
          The panel listed what it disagrees on. Keep, drop or add questions; the debate takes only what you keep.
          <template #actions><PButton variant="ghost" icon="info">How this step works</PButton></template>
        </PStepHead>
      </section>

      <section class="band two">
        <div class="band">
          <h2 class="pn-eyebrow">Who holds it</h2>
          <PHolders :groups="holders" />
        </div>
        <div class="band">
          <h2 class="pn-eyebrow">Where you stand in a source</h2>
          <p class="strip"><PPageStrip :pages="12" :read="[1, 2, 3, 4, 7]" label="5 of 12 pages read" /> 5 of 12 pages read</p>
          <p class="strip"><PPageStrip :pages="140" :read="[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 60, 61]" label="12 of 140 pages read" /> 12 of 140, folded to 32 cells</p>
        </div>
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">Tally: yours, at work, zero, not known yet</h2>
        <PTally :items="tally" label="Sample tally" />
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">First time</h2>
        <PFirstTime eyebrow="No papers yet" :stops="stops" route-label="How a review goes">
          <template #title>Bring a paper. The panel drafts; <em>you decide.</em></template>
          The machines read and propose. Nothing is decided until you sign.
          <template #actions><PButton variant="primary" icon="plus">Add your first paper</PButton></template>
        </PFirstTime>
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">Your move</h2>
        <PDecision title="Approve the agenda: 4 questions" step="Step 3 of 5">
          The debate starts when you approve. Nothing is sent before.
          <template #secondary><PButton>Open the agenda</PButton></template>
          <template #primary><PButton variant="primary" icon="check">Approve the agenda</PButton></template>
        </PDecision>
        <PDecision state="working" title="Five seats are debating the agenda">
          <PWorking inline label="Debate" phase="Round 2" :done="3" :total="5" />
        </PDecision>
        <PDecision state="done" title="You signed this off. Export when ready." compact />
        <PDecision state="blocked" title="The run stopped: a model did not answer" compact>
          <template #primary><PButton icon="refresh">Retry the seat</PButton></template>
        </PDecision>
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">Exchanges</h2>
        <div class="states" role="group" aria-label="Exchange state">
          <button v-for="s in states" :key="s" type="button" :class="['chip', { on: (picked.a ?? 'idle') === s }]" :aria-pressed="picked.a === s" @click="picked.a = s">{{ s }}</button>
        </div>
        <PExchange
          :state="picked.a"
          who="Technical soundness seat"
          model="gpu/qwen3-8b-flash-v2"
          where="local"
          cost="2 turns · 55k tokens"
          when="5 min ago"
          :statuses="['verified', 'verified', 'unverified']"
          :confidence="0.62"
          phase="Checking quotes"
          stale-note="Written before you edited the agenda."
          :lines="3"
        >
          <p>{{ WORDS }}</p>
          <p>{{ WORDS }}</p>
          <template #aside><span class="score">3</span></template>
          <template #quotes><p class="q">“overhead stays below 2% on the 64-node partition”</p></template>
          <template #actions>
            <PButton size="sm" variant="ghost" icon="chat">Ask</PButton>
            <PButton size="sm" variant="ghost" icon="close" @click="picked.a = 'rejected'">Set aside</PButton>
            <PButton size="sm" variant="ghost" icon="edit" @click="picked.a = 'edited'">Edit</PButton>
            <PButton size="sm" icon="check" @click="picked.a = 'accepted'">Accept</PButton>
          </template>
        </PExchange>
        <div class="row">
          <PWorking label="Three seats are reading" phase="Section 4" :since="startedAt" :done="2" :total="3" />
          <PWorking state="queued" label="The writer starts after the debate" />
          <PWorking state="stopped" label="A seat stopped: the model timed out" />
        </div>
        <div class="row">
          <PProvenance who="Reader" model="gpu/qwen3-8b" where="local" when="just now" />
          <PProvenance who="Methods seat" model="lab/llama-70b" where="network" cost="3 turns" />
          <PProvenance who="Chair" model="anthropic/claude-sonnet" where="cloud" cost="$0.04" />
        </div>
        <div class="row">
          <PConfidence level="high" /><PConfidence level="medium" /><PConfidence level="low" /><PConfidence />
          <PGrounding :statuses="['verified', 'verified']" /><PGrounding :statuses="['verified', 'unverified']" />
        </div>
      </section>

      <section class="band two">
        <div>
          <h2 class="pn-eyebrow">Steering</h2>
          <PSteer v-model="ask" label="Ask the source" send-label="Ask" :targets="[{ value: 'r', label: 'The reader' }, { value: 's', label: 'Technical seat' }]" />
        </div>
        <div>
          <h2 class="pn-eyebrow">Your verdict</h2>
          <PVerdict v-model="verdict" :options="scale" label="Overall merit" :suggested="3" suggested-by="Panel median" />
        </div>
      </section>

      <section class="band">
        <h2 class="pn-eyebrow">Checkpoints</h2>
        <PGate title="Approve the agenda" step="Checkpoint 1 of 2">
          Four questions go to the debate. You can add one or drop any.
          <template #actions><PButton>Send back</PButton><PButton variant="primary" icon="check">Approve</PButton></template>
        </PGate>
        <PGate state="approved" title="Agenda approved" compact />
        <PGate state="returned" title="Agenda sent back with a note" compact />
        <PGate state="upcoming" title="Sign your verdict" step="Checkpoint 2 of 2" compact />
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.gallery {
  display: flex;
  flex-direction: column;
  gap: var(--pn-rhythm);
  padding: 0 var(--pn-gutter) var(--pn-rhythm);
  max-width: 1080px;
}

.band {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.band.two {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: var(--pn-gutter);
}

.strip {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.states {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip {
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface);
  font: inherit;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
  cursor: pointer;
}

.chip.on {
  border-color: var(--pn-ink);
  color: var(--pn-ink);
  font-weight: 650;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-4) var(--pn-space-6);
}

/* Each sample keeps its own width and wraps whole, so none is squeezed into
   breaking its label. */
.row > .pn-working {
  flex: 0 1 auto;
}

.score {
  display: grid;
  place-items: center;
  width: 26px;
  height: 22px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-stance-3);
  color: var(--pn-stance-ink-3);
  font-size: var(--pn-text-xs);
  font-weight: 650;
}

.q {
  font-family: var(--pn-font-source);
  font-style: italic;
  font-size: var(--pn-text-read);
}
</style>
