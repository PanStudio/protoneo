<script setup lang="ts">
// The reviewer's document: the venue form on the left, the paper beside it. Any
// citation opens its span in that pane. On a phone the paper sits behind a
// toggle and a citation opens it. The tally on top counts what is yours, one
// mark per required answer; the form ends on its last checkpoint, the export.
import { computed, ref, watch } from 'vue'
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
import PMenu from '../../../kernel/ui/PMenu.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { useToastsStore } from '../../../kernel/stores/toasts'
import type { Job } from '../api'
import PaperSplit from '../desk/PaperSplit.vue'
import type { Answer, Worksheet } from './api'
import FormFilePrompt from './FormFilePrompt.vue'
import { useWorksheet } from './useWorksheet'
import WorksheetField from './WorksheetField.vue'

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
const STATUS: Record<string, [string, string]> = { draft: ['draft', 'Draft'], ready: ['completed', 'Ready to export'], exported: ['completed', 'Exported'] }
const status = computed(() => STATUS[sheet.value?.status ?? 'draft'] ?? STATUS.draft!)
const missingNames = computed(() => {
  const s = sheet.value
  const name = (id: string) => (s?.fields.find((f) => f.fieldId === id)?.question ?? id).replace(/\s*\(required\)\s*$/i, '')
  return s ? s.missing.map((id) => ({ id, name: name(id) })) : []
})
const mine = computed(() => sheet.value?.fields.filter((f) => f.required && !sheet.value!.missing.includes(f.fieldId)).length ?? 0)
const requiredCount = computed(() => sheet.value?.fields.filter((f) => f.required).length ?? 0)
// One mark per required answer: ink when it is yours, hatched while it is the panel's draft.
const marks = computed(() =>
  (sheet.value?.fields ?? [])
    .filter((f) => f.required)
    .map((f) => ({ id: f.fieldId, by: !sheet.value!.missing.includes(f.fieldId) ? 'you' : f.origin === 'panel' && f.value ? 'panel' : 'none' })),
)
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

function jump(fieldId: string): void {
  container.value?.querySelector(`[data-field="${fieldId}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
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
</script>

<template>
  <div ref="container" class="ws">
    <PaperSplit storage-key="worksheet" :initial="720">
      <template #left>
        <div class="doc">
          <PSkeleton v-if="!sheet && !ws.error.value" :lines="10" />
          <PEmpty v-else-if="!sheet" title="Could not load the form" tone="bad" icon="alert">{{ ws.error.value }}</PEmpty>
          <template v-else>
            <header class="bar">
              <div class="tally">
                <span class="count"><b class="pn-num">{{ mine }}</b> of {{ requiredCount }} answers are yours</span>
                <span class="own-bar" aria-hidden="true"><i v-for="m in marks" :key="m.id" :class="m.by" /></span>
                <PStatus :status="status[0]!" :label="status[1]" />
              </div>
              <PButton class="paper-toggle" size="sm" icon="document" @click="paperOpen = !paperOpen">{{ paperOpen ? 'Hide paper' : 'Show paper' }}</PButton>
              <span class="acts">
                <PMenu label="Download" icon="document">
                  <a :href="ws.documentUrl('markdown')" download>Your answers as Markdown<span class="hint">.md</span></a>
                  <a :href="ws.documentUrl('pdf')" download>Your answers as PDF<span class="hint">.pdf</span></a>
                </PMenu>
                <PButton variant="primary" icon="export" :disabled="sheet.missing.length > 0 || !sheet.packetKey" :loading="ws.saving.value" @click="download">Export the form</PButton>
              </span>
              <p v-if="missingNames.length" class="missing" role="status">
                <span class="pn-label">Not yet yours</span>
                <a v-for="m in missingNames" :key="m.id" :href="`#ws-${m.id}-q`" class="jump" @click.prevent="jump(m.id)">{{ m.name }}</a>
              </p>
            </header>
            <p v-if="ws.error.value" class="err" role="alert">{{ ws.error.value }}</p>
            <FormFilePrompt v-if="!sheet.packetKey" :blocks="ws.blocks.value" @file="(text, submission) => ws.setForm(text, submission)" />
            <p v-if="!reportDone" class="pn-muted waiting">The text drafts arrive when the panel finishes and its report is written.</p>
            <ol class="fields">
              <WorksheetField
                v-for="f in sheet.fields"
                :key="f.fieldId"
                :field="f"
                :active-span="focusSpan"
                @set="setField"
                @revise="(id, note) => ws.revise(id, note)"
              />
            </ol>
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
    </PaperSplit>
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

/* The tally stays in view: how much of the form is in your ink, drawn as ink. */
.bar {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  margin-bottom: var(--pn-space-4);
  padding-block: var(--pn-space-4) var(--pn-space-3);
  background: var(--pn-bg);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

/* The count on top, the ink bar and the status under it; the actions wrap together. */
.tally {
  flex: 1 1 220px;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px var(--pn-space-3);
}

.acts {
  display: flex;
  gap: var(--pn-space-2);
  margin-left: auto;
}

.count {
  grid-column: 1 / -1;
  font-size: var(--pn-text-md);
  color: var(--pn-text-muted);
}

.count b {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-xl);
  font-weight: 600;
  letter-spacing: -0.03em;
  color: var(--pn-ink);
  margin-right: 2px;
}

.own-bar {
  display: flex;
  gap: 3px;
  max-width: 420px;
}

.own-bar i {
  flex: 1;
  height: 8px;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
  transition: background-color var(--pn-dur-3) var(--pn-ease);
}

.own-bar i.you {
  background: var(--pn-ink);
  box-shadow: none;
}

.own-bar i.panel {
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.missing {
  display: flex;
  flex-basis: 100%;
  align-items: center;
  gap: 6px;
  min-width: 0;
  margin: 0;
  /* One row that scrolls sideways: ten open questions must not pin four rows of chips. */
  overflow-x: auto;
  scrollbar-width: none;
  mask-image: linear-gradient(to right, #000 calc(100% - 32px), transparent);
  padding-right: 32px;
  color: var(--pn-text-muted);
  font-size: 13px;
}

.missing .pn-label {
  position: sticky;
  left: 0;
  z-index: 1;
  flex: none;
  padding-right: 10px;
  background: var(--pn-bg);
}

.jump {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 6px;
  padding: 2px 9px 2px 7px;
  white-space: nowrap;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface);
  color: var(--pn-text-muted);
}

.jump::before {
  content: '';
  width: 4px;
  height: 11px;
  background: var(--pn-hatch-fine);
}

.jump:hover {
  border-color: var(--pn-border-strong);
  color: var(--pn-text);
  text-decoration: none;
}

.paper-toggle {
  display: none;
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

  .paper-toggle {
    display: inline-flex;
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

/* A phone: the tally takes its own line, and the bar scrolls away so the ten
   "not yet yours" links do not hold a third of the screen. */
@media (max-width: 600px) {
  .bar {
    position: static;
  }

  .tally {
    flex-basis: 100%;
  }
}
</style>
