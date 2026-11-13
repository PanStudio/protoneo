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
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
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
        <h2>{{ sec.title }}</h2>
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
        <div v-if="sec.sectionId === 'costs' && (lists.costs.length || lists.risks.length)" class="ledger pn-card">
          <h3 class="pn-label">On the record, as the assessors put it</h3>
          <template v-for="id in [...lists.costs, ...lists.risks]" :key="id">
            <EventCard v-if="event(id)" :entry="event(id)!" compact />
          </template>
        </div>
        <template v-if="sec.sectionId === 'open'">
          <article v-for="(c, i) in lists.cruxes" :key="i" class="crux pn-card">
            <h3><span class="diamond" aria-hidden="true" />{{ criterionTitle(c.criterion_id) }}</h3>
            <div class="camps">
              <div v-for="(camp, k) in camps(c.values)" :key="k" class="camp">
                <PScoreCell :value="camp.value" size="sm" />
                <span v-for="pid in camp.who" :key="pid" class="pn-who" :style="{ '--who': roster.color(pid) }">{{ roster.short(pid) }}</span>
              </div>
            </div>
          </article>
        </template>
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
  max-width: 960px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-bottom: calc(-1 * var(--pn-space-3));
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

.quotes {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
}

.ledger {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-4);
}

/* The crux card: a signal edge, the words in ink. */
.crux {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px var(--pn-space-4) 14px calc(var(--pn-space-4) + 3px);
  overflow: hidden;
}

.crux::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--pn-signal);
}

.crux h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-md);
  font-weight: 550;
}

.diamond {
  flex: none;
  width: 8px;
  height: 8px;
  rotate: 45deg;
  background: var(--pn-signal);
}

.camps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
}

.camp {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
}
</style>
