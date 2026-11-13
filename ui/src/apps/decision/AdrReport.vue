<script setup lang="ts">
// The ADR-style record of a finished decision, built by the kernel report
// routes from the app's adr_review template. Decisions and lists come from
// the ledger; the writer's prose renders with live event and span references.
// The panel proposes; the one decision on this page is to have it written.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import { provideSourceNoun } from '../../kernel/record/verify'
import { toReport, type Report } from '../../kernel/report/adapters'
import type { LedgerCitation, LedgerEntry } from '../../kernel/run/adapters'
import type { Roster } from '../../kernel/run/display'
import { useKernelServices } from '../../kernel/services'
import { useReportStore } from '../../kernel/stores/report'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import AdrDecisions from './AdrDecisions.vue'
import AdrSection, { type Crux } from './AdrSection.vue'
import { ADR_TEMPLATE } from './api'

const props = defineProps<{
  runId: string
  finished: boolean
  labels: Readonly<Record<string, string>>
  roster: Roster
  event: (id: string) => LedgerEntry | null
  /** Why the run ended without a decision, when it did. */
  stopped?: string | null
}>()
const emit = defineEmits<{ citation: [citation: LedgerCitation] }>()

const { api } = useKernelServices()
provideSourceNoun('record')
const latest = shallowRef<Report | null>(null)
const checked = ref(false)
const building = ref(false)
const failure = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null
// The revision a rebuild replaces, so polling waits for the new one.
let previousId: string | null = null

const store = computed(() => (latest.value && latest.value.status !== 'building' ? useReportStore(props.runId, latest.value.reportId) : null))
const report = computed(() => store.value?.report ?? null)

async function refresh(): Promise<void> {
  try {
    const body = (await api.get('/api/v1/runs/{id}/reports', { path: { id: props.runId } })) as { items?: unknown[] }
    latest.value = (body.items ?? []).map(toReport).find((r) => r.templateId === ADR_TEMPLATE) ?? null
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    failure.value = cause.detail ?? cause.message
  }
  checked.value = true
  const waiting = building.value && (!latest.value || latest.value.status === 'building' || latest.value.reportId === previousId)
  if (waiting) timer = setTimeout(() => void refresh(), 1500)
  else building.value = false
}

async function build(): Promise<void> {
  failure.value = null
  building.value = true
  try {
    const body = await api.post('/api/v1/runs/{id}/reports', { path: { id: props.runId }, body: { template_id: ADR_TEMPLATE } })
    previousId = (body as { previous_report_id?: string | null }).previous_report_id ?? null
  } catch (cause) {
    building.value = false
    if (!(cause instanceof ApiError)) throw cause
    failure.value = cause.detail ?? cause.message
    return
  }
  latest.value = null
  await refresh()
}

watch(
  () => [props.runId, props.finished] as const,
  ([, finished]) => {
    if (finished) void refresh()
  },
  { immediate: true },
)
watch(store, (s) => {
  if (s && s.status === 'idle') void s.load()
})
onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})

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
const busy = computed(() => building.value || latest.value?.status === 'building' || (!!latest.value && !store.value))

const rate = computed(() => {
  const m = (report.value?.structured.metrics ?? {}) as Record<string, unknown>
  return typeof m.citation_verification_rate === 'number' ? m.citation_verification_rate : null
})
</script>

<template>
  <div class="adr">
    <PDecision v-if="!finished" :state="stopped ? 'blocked' : 'working'" :title="stopped ? 'The panel stopped before it decided' : 'The panel is still deliberating'">
      <template v-if="stopped">{{ stopped }}. There is no record to write; start the decision again to have one.</template>
      <template v-else>The decision record is written once the panel has decided. Follow the deliberation meanwhile.</template>
    </PDecision>
    <PSkeleton v-else-if="!checked" :lines="6" />
    <PDecision v-else-if="!latest && !building" title="Write the decision record">
      A writer drafts the prose for each section. The decisions, the seats' positions and the list of costs are copied from the ledger, not written.
      <template #primary><PButton variant="primary" icon="edit" @click="build">Write decision record</PButton></template>
    </PDecision>
    <PDecision v-else-if="busy" state="working" title="Writing the decision record">
      <PWorking label="The writer is drafting each section" phase="Decisions and lists come from the ledger" />
    </PDecision>
    <PSkeleton v-else-if="!report" :lines="8" />
    <template v-else>
      <PDecision state="done" eyebrow="Record written" title="The panel has proposed. The decision is yours">
        Written {{ formatWhen(report.createdAt) }}<template v-if="rate !== null">; <span class="pn-num">{{ Math.round(rate * 100) }}%</span> of its quotes match the record</template>.
        ProtoNeo does not keep your decision; export the record to file it beside the ADR.
        <template #secondary>
          <PButton size="sm" variant="ghost" icon="refresh" @click="build">Rewrite record</PButton>
          <PButton size="sm" icon="export" :href="store!.exportUrl('json')">Export JSON</PButton>
          <PButton size="sm" icon="export" :href="store!.exportUrl('markdown')">Export Markdown</PButton>
        </template>
      </PDecision>

      <article class="doc">
        <section class="proposal" aria-labelledby="adr-proposal">
          <h2 id="adr-proposal">What the panel proposes</h2>
          <p class="lede">Each assessor's final position, with the rule that turns them into one outcome. A split is marked.</p>
          <AdrDecisions :structured="report.structured" :labels="labels" :roster="roster" />
        </section>
        <AdrSection
          v-for="sec in report.sections" :key="sec.sectionId" :sec="sec" :when="formatWhen(report.createdAt)" :roster="roster" :event="event"
          :ledger="sec.sectionId === 'costs' ? [...lists.costs, ...lists.risks] : []" :cruxes="sec.sectionId === 'open' ? cruxes : []"
          @citation="(c) => emit('citation', c)"
        />
      </article>
    </template>
    <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
  </div>
</template>

<style scoped>
.adr {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  max-width: 960px;
}

.proposal {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.proposal h2 {
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-lg);
}

.lede {
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.fail {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}
</style>
