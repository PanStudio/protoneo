<script setup lang="ts">
// The decision record of a finished run, drafted by the writer from the
// ledger (the adr_review report). Your decision leads it, in ink; what the
// panel proposes and every section the writer drafted follow, in pencil, each
// grounded in the quotes it cites. The run page owns whose move it is.
import { computed, nextTick, ref } from 'vue'
import { provideSourceNoun } from '../../kernel/record/verify'
import type { LedgerCitation, LedgerEntry } from '../../kernel/run/adapters'
import type { Roster } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PVerdict from '../../kernel/ui/PVerdict.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import AdrDecisions from './AdrDecisions.vue'
import AdrSection, { type Crux } from './AdrSection.vue'
import { useDecisionStore } from './store'
import type { AdrRecord } from './record'

const props = defineProps<{
  runId: string
  record: AdrRecord
  finished: boolean
  /** Why the run ended without a decision, when it did. */
  stopped: string | null
  /** The option the panel proposes, when it settled on one. */
  proposed: string | null
  labels: Readonly<Record<string, string>>
  roster: Roster
  event: (id: string) => LedgerEntry | null
}>()
const emit = defineEmits<{ citation: [citation: LedgerCitation] }>()

provideSourceNoun('record')
const report = computed(() => props.record.report)
const decisions = useDecisionStore()
const choice = computed(() => decisions.choiceOf(props.runId))
const options = computed(() => Object.entries(props.labels).map(([value, label]) => ({ value, label: label || value })))
const against = computed(() => !!choice.value && !!props.proposed && choice.value.option !== props.proposed)

const lists = computed(() => {
  const l = (report.value?.structured.lists ?? {}) as Record<string, unknown>
  const ids = (key: string) => (Array.isArray(l[key]) ? (l[key] as { event_id?: string }[]).map((x) => x.event_id ?? '').filter(Boolean) : [])
  return { costs: ids('costs'), risks: ids('risks'), cruxes: (Array.isArray(l.cruxes) ? l.cruxes : []) as { criterion_id?: string; values?: Record<string, unknown> }[] }
})
/** A dispute's positions as camps: one value, the seats that hold it. */
function camps(values: Record<string, unknown> | undefined): { value: string | boolean; who: string[] }[] {
  const by = new Map<string, { value: string | boolean; who: string[] }>()
  for (const [who, v] of Object.entries(values ?? {})) {
    const value = typeof v === 'boolean' ? v : String(v)
    const camp = by.get(String(v)) ?? { value, who: [] }
    camp.who.push(props.roster.resolve(who) ?? who)
    by.set(String(v), camp)
  }
  return [...by.values()].sort((a, b) => b.who.length - a.who.length)
}
function criterionTitle(cid: string | undefined): string {
  const d = ((report.value?.structured.decisions ?? {}) as Record<string, { title?: string }>)[cid ?? '']
  return d?.title ?? cid ?? ''
}
const cruxes = computed<Crux[]>(() => lists.value.cruxes.map((c) => ({ title: criterionTitle(c.criterion_id), camps: camps(c.values) })))
const rate = computed(() => {
  const m = (report.value?.structured.metrics ?? {}) as Record<string, unknown>
  return typeof m.citation_verification_rate === 'number' ? m.citation_verification_rate : null
})

const yours = ref<HTMLElement | null>(null)
function focusChoice(): void {
  yours.value?.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  yours.value?.querySelector<HTMLInputElement>('input[type="radio"]')?.focus({ preventScroll: true })
}
// The radios check themselves when clicked; a choice that did not save redraws
// them at the saved one, focus on the option tried, so picking it again fires.
const attempt = ref(0)
async function pick(option: string): Promise<void> {
  await decisions.choose(props.runId, option)
  if (!decisions.choiceError) return
  attempt.value += 1
  await nextTick()
  yours.value?.querySelector<HTMLInputElement>(`input[type="radio"][value="${CSS.escape(option)}"]`)?.focus({ preventScroll: true })
}
defineExpose({ focusChoice })
</script>

<template>
  <div class="adr">
    <p v-if="stopped" class="stopnote">
      <b>No record.</b> {{ stopped }} The panel did not decide, so there is nothing for the writer to draft.
    </p>
    <div v-else-if="!finished" class="hold pn-pencil is-working">
      <PWorking label="The panel is still deliberating" phase="The record is written once it decides" />
    </div>
    <PSkeleton v-else-if="!record.checked" :lines="6" />
    <div v-else-if="record.busy" class="hold pn-pencil is-working">
      <PWorking label="The writer is drafting each section" phase="Decisions and positions are copied from the ledger" />
    </div>
    <PEmpty v-else-if="!report" title="No record yet." icon="document">
      The panel has decided. The writer drafts each section from its ledger; the decisions and the seats' positions are copied, not written.
    </PEmpty>
    <template v-else>
      <section ref="yours" class="yours pn-yours" aria-labelledby="adr-yours">
        <h2 id="adr-yours" class="pn-sr-only">Your decision</h2>
        <PVerdict
          :key="attempt"
          :model-value="choice?.option ?? null" :options="options" label="Your decision: the option to take"
          :suggested="proposed" suggested-by="What the panel proposes" :disabled="decisions.choosing === runId" @update:model-value="(v) => pick(String(v))"
        />
        <p class="note">
          <template v-if="choice">
            You chose {{ choice.option }} {{ formatWhen(choice.at) }}<template v-if="against">, against what the panel proposes; say why in the ADR</template>.
          </template>
          Saved with the run; export the record to file it beside the ADR.
        </p>
        <p v-if="decisions.choiceError" class="note bad" role="alert">
          Your choice was not saved: {{ decisions.choiceError.message }}. Pick it again.
        </p>
        <div class="acts">
          <PButton size="sm" icon="export" :href="record.store?.exportUrl('markdown')">Export Markdown</PButton>
          <PButton size="sm" variant="ghost" icon="export" :href="record.store?.exportUrl('json')">Export JSON</PButton>
          <PButton v-if="choice" size="sm" variant="ghost" :loading="decisions.choosing === runId" @click="decisions.choose(runId, null)">Take it back</PButton>
        </div>
      </section>

      <article class="doc">
        <section class="proposal" aria-labelledby="adr-proposal">
          <header class="head">
            <h2 id="adr-proposal">What the panel proposes</h2>
            <p class="lede">
              Each assessor's final position, with the rule that turns them into one outcome. Written {{ formatWhen(report.createdAt) }}<template v-if="rate !== null">;
              <span class="pn-num">{{ Math.round(rate * 100) }}%</span> of its quotes match the record</template>.
            </p>
            <PButton size="sm" variant="ghost" icon="refresh" class="rewrite" @click="record.build()">Rewrite the record</PButton>
          </header>
          <AdrDecisions :structured="report.structured" :labels="labels" :roster="roster" />
        </section>
        <AdrSection
          v-for="sec in report.sections" :key="sec.sectionId" :sec="sec" :when="formatWhen(report.createdAt)" :roster="roster" :event="event"
          :ledger="sec.sectionId === 'costs' ? [...lists.costs, ...lists.risks] : []" :cruxes="sec.sectionId === 'open' ? cruxes : []"
          @citation="(c) => emit('citation', c)"
        />
      </article>
    </template>
    <p v-if="record.failure" class="fail" role="alert">{{ record.failure }}</p>
  </div>
</template>

<style scoped>
.adr {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 960px;
}

.hold {
  padding: var(--pn-space-4) var(--pn-space-5);
}

.stopnote {
  margin: 0;
  padding: var(--pn-space-3) var(--pn-space-4);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

/* Your decision: raised, ink rule, the option you take filled in ink. */
.yours {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-4);
  scroll-margin-block: var(--pn-space-7);
}

.note {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.note.bad {
  color: var(--pn-danger);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
}

.proposal {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--pn-space-1) var(--pn-space-4);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
}

.head h2 {
  font-size: var(--pn-text-lg);
}

.lede {
  grid-column: 1;
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.rewrite {
  grid-column: 2;
  grid-row: 1 / span 2;
  align-self: end;
}

.fail {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

@container shell-main (max-width: 700px) {
  .head {
    grid-template-columns: minmax(0, 1fr);
  }

  .rewrite {
    grid-column: 1;
    grid-row: auto;
    justify-self: start;
  }

  /* Option names run long: on a phone the options stack, one per line. */
  .yours :deep(.scale) {
    grid-auto-flow: row;
  }

  .yours {
    padding-inline: var(--pn-space-4);
  }
}
</style>
