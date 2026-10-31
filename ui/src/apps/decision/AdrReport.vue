<script setup lang="ts">
// The ADR-style record of a finished decision, built by the kernel report
// routes from the app's adr_review template. Decisions and lists come from
// the ledger; the writer's prose renders with live event and span references.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import EventCard from '../../kernel/record/EventCard.vue'
import RecordProse from '../../kernel/record/RecordProse.vue'
import VerifyMark from '../../kernel/record/VerifyMark.vue'
import { toReport, type Report } from '../../kernel/report/adapters'
import type { LedgerCitation, LedgerEntry } from '../../kernel/run/adapters'
import type { Roster } from '../../kernel/run/display'
import { useKernelServices } from '../../kernel/services'
import { useReportStore } from '../../kernel/stores/report'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../kernel/ui/status'
import AdrDecisions from './AdrDecisions.vue'
import { ADR_TEMPLATE } from './api'

const props = defineProps<{
  runId: string
  finished: boolean
  labels: Readonly<Record<string, string>>
  roster: Roster
  event: (id: string) => LedgerEntry | null
}>()
const emit = defineEmits<{ citation: [citation: LedgerCitation] }>()

const { api } = useKernelServices()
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
function criterionTitle(cid: string | undefined): string {
  const d = ((report.value?.structured.decisions ?? {}) as Record<string, { title?: string }>)[cid ?? '']
  return d?.title ?? cid ?? ''
}

const rate = computed(() => {
  const m = (report.value?.structured.metrics ?? {}) as Record<string, unknown>
  return typeof m.citation_verification_rate === 'number' ? m.citation_verification_rate : null
})
</script>

<template>
  <div class="adr">
    <PEmpty v-if="!finished" title="The record is written once the panel has decided" icon="document">
      Follow the deliberation meanwhile. The report needs a finished run.
    </PEmpty>
    <PSkeleton v-else-if="!checked" :lines="6" />
    <PEmpty v-else-if="!latest && !building" title="No decision record yet" icon="document">
      The writer drafts the prose; decisions, distributions and the cost list are copied from the ledger.
      <template #actions><PButton variant="primary" size="sm" @click="build">Write the decision record</PButton></template>
    </PEmpty>
    <div v-else-if="building || latest?.status === 'building' || !store" class="pn-muted" role="status">Writing the decision record.</div>
    <PSkeleton v-else-if="!report" :lines="8" />
    <article v-else class="doc">
      <header class="head">
        <span class="pn-faint">Written {{ formatWhen(report.createdAt) }}</span>
        <span v-if="rate !== null" class="pn-faint">{{ Math.round(rate * 100) }}% of citations verified</span>
        <span class="grow" />
        <PButton size="sm" :href="store!.exportUrl('markdown')">Markdown</PButton>
        <PButton size="sm" :href="store!.exportUrl('json')">JSON</PButton>
        <PButton size="sm" variant="ghost" @click="build">Rewrite</PButton>
      </header>

      <AdrDecisions :structured="report.structured" :labels="labels" :roster="roster" />

      <section v-for="sec in report.sections" :key="sec.sectionId" class="sec">
        <h2>{{ sec.title }}</h2>
        <p v-if="sec.error" class="pn-error">{{ sec.error }}</p>
        <RecordProse v-else :text="sec.bodyMd" />
        <ul v-if="sec.citations.length" class="quotes">
          <li v-for="(c, i) in sec.citations" :key="i">
            <VerifyMark :status="c.status" />
            <button type="button" class="quote" :disabled="!c.spanId" @click="emit('citation', c)">“{{ c.quote }}”</button>
          </li>
        </ul>
        <template v-if="sec.sectionId === 'costs' && lists.costs.length">
          <h3>From the ledger</h3>
          <template v-for="id in lists.costs" :key="id">
            <EventCard v-if="event(id)" :entry="event(id)!" compact />
          </template>
        </template>
        <ul v-if="sec.sectionId === 'open' && lists.cruxes.length" class="cruxes">
          <li v-for="(c, i) in lists.cruxes" :key="i">
            <b>{{ criterionTitle(c.criterion_id) }}</b>
            <span v-for="(v, who) in c.values ?? {}" :key="who" class="pn-faint">{{ who }}: {{ v }}</span>
          </li>
        </ul>
      </section>
    </article>
    <p v-if="failure" class="pn-error" role="alert">{{ failure }}</p>
  </div>
</template>

<style scoped>
.adr {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.doc {
  display: flex;
  flex-direction: column;
  gap: 28px;
  max-width: 920px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  font-size: 13px;
}

.grow {
  flex: 1;
}

.sec {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sec h2 {
  font-size: var(--pn-text-lg);
  padding-bottom: 6px;
  border-bottom: 1px solid var(--pn-border-strong);
}

.sec h3 {
  font-size: 13px;
  color: var(--pn-text-muted);
}

.quotes,
.cruxes {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}

.quotes li {
  display: flex;
  gap: 8px;
  align-items: baseline;
}

.quote {
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text);
  font-family: var(--pn-font-read);
  font-style: italic;
  text-align: left;
  cursor: pointer;
}

.quote:hover:not(:disabled) {
  color: var(--pn-accent);
}

.cruxes li {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding-left: 10px;
  border-left: 3px solid var(--pn-signal);
}
</style>
