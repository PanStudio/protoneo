<script setup lang="ts">
// The ADR-style record of a finished decision, built by the kernel report
// routes from the app's adr_review template. Decisions and lists come from
// the ledger; the writer's prose renders with live event and span references.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import EventCard from '../../kernel/record/EventCard.vue'
import PCite from '../../kernel/record/PCite.vue'
import RecordProse from '../../kernel/record/RecordProse.vue'
import { toReport, type Report } from '../../kernel/report/adapters'
import type { LedgerCitation, LedgerEntry } from '../../kernel/run/adapters'
import type { Roster } from '../../kernel/run/display'
import { useKernelServices } from '../../kernel/services'
import { useReportStore } from '../../kernel/stores/report'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PProgress from '../../kernel/ui/PProgress.vue'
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
    <PEmpty v-if="!finished" title="The record is written once the panel has decided">
      Follow the deliberation meanwhile. The report requires a finished run.
    </PEmpty>
    <PSkeleton v-else-if="!checked" :lines="6" />
    <PEmpty v-else-if="!latest && !building" title="No decision record yet">
      The writer drafts the prose; decisions, distributions and the cost list are copied from the ledger.
      <template #actions><PButton variant="primary" @click="build">Write decision record</PButton></template>
    </PEmpty>
    <PProgress v-else-if="building || latest?.status === 'building' || !store" label="Writing decision record" />
    <PSkeleton v-else-if="!report" :lines="8" />
    <article v-else class="doc">
      <header class="head">
        <span class="pn-faint">Written {{ formatWhen(report.createdAt) }}</span>
        <span v-if="rate !== null" class="pn-faint pn-num">{{ Math.round(rate * 100) }}% of quotes match</span>
        <span class="grow" />
        <PButton size="sm" :href="store!.exportUrl('markdown')">Export Markdown</PButton>
        <PButton size="sm" :href="store!.exportUrl('json')">Export JSON</PButton>
        <PButton size="sm" variant="ghost" @click="build">Rewrite record</PButton>
      </header>

      <AdrDecisions :structured="report.structured" :labels="labels" :roster="roster" />

      <section v-for="sec in report.sections" :key="sec.sectionId" class="sec">
        <h2 class="pn-section-rule">{{ sec.title }}</h2>
        <p v-if="sec.error" class="pn-error">{{ sec.error }}</p>
        <POwn v-else by="panel" label="Panel draft">
          <RecordProse :text="sec.bodyMd" />
        </POwn>
        <ul v-if="sec.citations.length" class="quotes">
          <li v-for="(c, i) in sec.citations" :key="i">
            <PCite
              :quote="c.quote"
              :status="c.status"
              :span="c.spanId ? `s:${c.spanId.split(':').pop()}` : null"
              :citation="c"
              @open="emit('citation', c)"
            />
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
  gap: var(--pn-space-4);
}

.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 920px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  font-size: var(--pn-text-xs);
}

.grow {
  flex: 1;
}

.sec {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.sec h2 {
  font-size: var(--pn-text-lg);
}

.sec h3 {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.quotes,
.cruxes {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
}

.cruxes li {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding-left: var(--pn-space-3);
  border-left: 3px solid var(--pn-signal);
}
</style>
