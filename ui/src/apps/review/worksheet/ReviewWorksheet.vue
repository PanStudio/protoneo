<script setup lang="ts">
// The reviewer's document: the venue form on the left, the paper beside it. Any
// citation opens its span in that pane. On a phone the paper sits behind a
// toggle and a citation opens it. The tally on top counts what is yours, one
// mark per required answer; the form ends on its last checkpoint, the export.
// The keys judge it answer by answer, laying out the evidence of the one in hand.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { provideRecord } from '../../../kernel/record/context'
import type { LedgerCitation } from '../../../kernel/run/adapters'
import { roster } from '../../../kernel/run/display'
import SourceViewer from '../../../kernel/source/SourceViewer.vue'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PConnector from '../../../kernel/ui/PConnector.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PGate from '../../../kernel/ui/PGate.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PSplit from '../../../kernel/ui/PSplit.vue'
import { useToastsStore } from '../../../kernel/stores/toasts'
import type { Job } from '../api'
import type { Answer, Worksheet } from './api'
import { provideReview } from './context'
import { reviewChecks, type Hint } from './checks'
import DisputedPoints from './DisputedPoints.vue'
import VerifyList from './VerifyList.vue'
import FormFilePrompt from './FormFilePrompt.vue'
import { judgeBody, judgeSaid, type JudgeAct } from './judging'
import { useJudgeKeys } from './useJudgeKeys'
import { useWorksheet } from './useWorksheet'
import WorksheetBar from './WorksheetBar.vue'
import WorksheetField from './WorksheetField.vue'
import { questionTitle } from './words'

const props = defineProps<{ job: Job; run: RunStore }>()
const emit = defineEmits<{ 'no-form': []; sheet: [sheet: Worksheet] }>()
const router = useRouter()
const toasts = useToastsStore()

const ws = useWorksheet(props.job.jobId)
const container = ref<HTMLElement | null>(null)
const origin = ref<HTMLElement | null>(null)
const focusSpan = ref<string | null>(null)
const paperOpen = ref(false)
const sourceId = computed(() => props.job.sourceIds[0] ?? '')

const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))
const sheet = ws.sheet
const gate = computed(() => {
  const s = sheet.value
  if (!s) return null
  if (s.status === 'exported') return { state: 'approved' as const, say: 'You exported this form. Export it again after any change.' }
  const n = s.missing.length
  if (n) return { state: 'upcoming' as const, say: `${n} required ${n === 1 ? 'answer still needs' : 'answers still need'} you before the form can go out.` }
  return { state: 'waiting' as const, say: "Every required answer is yours. Exporting writes them into the venue's file." }
})
const reportDone = computed(() => props.job.reports.some((r) => r.roleReport && ['completed', 'partial', 'edited'].includes(r.status)))

function openCitation(c: LedgerCitation, from?: HTMLElement | null): void {
  if (!c.spanId) return
  focusSpan.value = c.spanId
  // On a phone the paper covers the form, so there is nothing to connect it to.
  origin.value = window.matchMedia('(max-width: 960px)').matches ? null : (from ?? null)
  paperOpen.value = true
}

provideRecord({
  event: (id) => byId.value.get(id) ?? null,
  get roster() {
    return who.value
  },
  openCitation,
  openEvent: (id) => void router.replace({ query: { tab: 'record', event: id } }),
  spanId: (seq) => (sourceId.value ? `${sourceId.value}:${String(seq).padStart(5, '0')}` : null),
})

function setField(fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }): void {
  origin.value = null
  void ws.setField(fieldId, body)
}

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
function goTo(el: Element | null | undefined): void {
  if (!(el instanceof HTMLElement)) return
  el.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'start' })
  el.focus({ preventScroll: true })
}
const fieldEl = (fieldId: string) => container.value?.querySelector(`[data-field="${fieldId}"]`)
const jump = (fieldId: string) => goTo(fieldEl(fieldId))
// The review of the review: recomputed as you write, with the judge's grounded findings.
const judged = computed(() => props.job.reports.find((r) => r.roleReport)?.judged ?? [])
const checks = computed(() => (sheet.value ? reviewChecks(sheet.value, judged.value) : new Map<string, Hint[]>()))
provideReview({
  sheet,
  rule: ws.rule,
  goTo: (id) => goTo(document.getElementById(id)),
  goToField: jump,
  hints: (fieldId) => checks.value.get(fieldId) ?? [],
  stance: (seat, criterionId) => byId.value.get(props.run.snapshot?.stances[seat]?.[criterionId]?.eventId ?? '') ?? null,
  criterion: (id) => props.run.criteria.find((c) => c.criterionId === id) ?? null,
  get snapshot() {
    return props.run.snapshot
  },
})

// The judging keys act on the answer in hand, said once in the live line.
const said = ref('')
// Only a key lays an answer's evidence open: a click must not move the button under it.
const opened = ref<string | null>(null)
const editors = new Map<string, { edit(): Promise<void> }>()
const fieldOf = (id: string) => sheet.value?.fields.find((f) => f.fieldId === id)
const judge = useJudgeKeys(sheet, {
  async move(id) {
    // Fold the last answer's evidence and lay this one's out before aiming the scroll.
    opened.value = id
    await nextTick()
    jump(id)
  },
  act(id: string, act: JudgeAct) {
    const f = fieldOf(id)
    const body = f && judgeBody(f, act)
    if (!f || !body) return void (said.value = `Nothing to ${act === 'aside' ? 'set aside' : act} on this answer.`)
    setField(id, body)
    said.value = judgeSaid(f, act, questionTitle(f.question))
  },
  edit: (id) => void editors.get(id)?.edit(),
  open(id) {
    const c = fieldOf(id)?.citations.find((x) => x.spanId)
    if (c) openCitation({ spanId: c.spanId, eventId: c.eventId, quote: c.quote, status: c.status }, fieldEl(id) as HTMLElement)
    else said.value = 'This answer cites no passage.'
  },
  idle: () => (said.value = 'Press j to take the first answer.'),
})
// Clicking into an answer puts it in hand, so the keys and the mouse agree.
function hold(event: Event): void {
  const id = (event.target as HTMLElement).closest<HTMLElement>('[data-field]')?.dataset.field
  if (!id) return
  judge.current.value = id
  if (opened.value !== id) opened.value = null
}

async function download(): Promise<void> {
  await ws.exportForm()
  if (!ws.error.value) toasts.push('The form is exported to your downloads.', 'ok')
}

watch(ws.noForm, (v) => v && emit('no-form'))
watch(sheet, (s) => s && emit('sheet', s))

// Report events reach the page through the run stream: reload for a new draft or suggestion.
const reportEvents = computed(() => props.run.feed.events.filter((e) => e.type === 'report_section_done' || e.type === 'report_completed').length)
watch(reportEvents, () => void ws.load())
void ws.load()

// What you must verify follows the answers: a claim about other work is in your words.
const answers = computed(() => sheet.value?.fields.map((f) => `${f.fieldId}=${String(f.value)}`).join('\u0001') ?? null)
let verifyTimer: ReturnType<typeof setTimeout> | undefined
watch(answers, (now, was) => {
  if (now === null) return
  clearTimeout(verifyTimer)
  verifyTimer = setTimeout(() => void ws.loadVerify(), was == null ? 0 : 800)
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(verifyTimer))
</script>

<template>
  <div ref="container" class="ws">
    <PSplit storage-key="worksheet" :initial="720">
      <template #left>
        <div class="doc">
          <PSkeleton v-if="!sheet && !ws.error.value" :lines="10" />
          <PEmpty v-else-if="!sheet" title="Could not load the form" tone="bad" icon="alert">{{ ws.error.value }}</PEmpty>
          <template v-else>
            <WorksheetBar :sheet="sheet" :saving="ws.saving.value" :paper-open="paperOpen" @paper="paperOpen = !paperOpen" @export="download" @jump="jump" />
            <p class="pn-sr-only" role="status">{{ said }}</p>
            <p v-if="ws.error.value" class="err" role="alert">{{ ws.error.value }}</p>
            <FormFilePrompt v-if="!sheet.packetKey" :blocks="ws.blocks.value" @file="(text, submission) => ws.setForm(text, submission)" />
            <p v-if="!reportDone" class="pn-muted waiting">The text drafts arrive when the panel finishes and its report is written.</p>
            <ol class="fields" @focusin="hold" @pointerdown="hold">
              <WorksheetField
                v-for="f in sheet.fields"
                :key="f.fieldId"
                :ref="(c) => (c ? editors.set(f.fieldId, c as unknown as { edit(): Promise<void> }) : editors.delete(f.fieldId))"
                :field="f"
                :active-span="focusSpan"
                :current="judge.current.value === f.fieldId"
                :open="opened === f.fieldId"
                @set="setField"
                @revise="(id, note) => ws.revise(id, note)"
              />
            </ol>
            <DisputedPoints />
            <VerifyList :items="ws.verifyItems.value" :error="ws.verifyError.value" :checked="sheet.checked" :check="ws.check" @retry="ws.loadVerify" />
            <PGate v-if="gate" class="last" :state="gate.state" title="Export the form" step="The last step">
              {{ gate.say }}
              <template #actions>
                <PButton icon="export" :disabled="sheet.missing.length > 0 || !sheet.packetKey" :loading="ws.saving.value" @click="download">Export</PButton>
              </template>
            </PGate>
          </template>
        </div>
      </template>
      <template #right>
        <div class="source" :class="{ open: paperOpen }">
          <button type="button" class="back" @click="paperOpen = false">Back to the form</button>
          <SourceViewer v-if="sourceId" :source-id="sourceId" :focus-span-id="focusSpan" :rail="false" @span-click="focusSpan = $event" />
        </div>
      </template>
    </PSplit>
    <PConnector :container="container" :from="origin" :to-selector="focusSpan ? `.focused[data-span-id='${focusSpan}']` : null" />
  </div>
</template>

<style scoped>
.ws {
  position: relative;
  flex: 1;
  min-height: 0;
}

.doc {
  max-width: 860px;
  margin-inline: auto;
  padding: 0 var(--pn-space-6) var(--pn-space-7);
}

.waiting,
.err {
  margin-top: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

.fields {
  display: flex;
  flex-direction: column;
  list-style: none;
  margin: var(--pn-space-4) 0 0;
  padding: 0;
  counter-reset: field;
}

.last {
  margin-top: var(--pn-space-2);
}

.back {
  display: none;
  position: sticky;
  top: 0;
  z-index: 1;
  width: calc(100% + 2 * var(--pn-space-4));
  margin-inline: calc(-1 * var(--pn-space-4));
  min-height: 44px;
  padding: 0 var(--pn-space-4);
  border: 0;
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
  color: var(--pn-accent);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.source {
  min-height: 100%;
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-5);
  background: var(--pn-well);
}

@media (max-width: 960px) {
  .ws {
    flex: none;
  }

  .source:not(.open) {
    display: none;
  }

  .source.open {
    position: fixed;
    inset: 0;
    z-index: 30;
    overflow: auto;
    padding-top: 0;
  }

  .source.open .back {
    display: block;
  }

  .doc {
    padding-inline: var(--pn-space-4);
  }
}
</style>
