<script setup lang="ts">
// The report beside its sources and your notes. Any citation, anywhere in the
// report or in an event card, opens its span on the right and a connector ties
// the two; on a phone the paper covers the report until you go back.
import { computed, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { provideRecord } from '../../../kernel/record/context'
import { useSeatResolver } from '../../../kernel/record/seats'
import type { LedgerCitation } from '../../../kernel/run/adapters'
import { roster } from '../../../kernel/run/display'
import type { Anchor } from '../../../kernel/source/adapters'
import { useReportStore, type ReportStore } from '../../../kernel/stores/report'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PConnector from '../../../kernel/ui/PConnector.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PaperSplit from '../desk/PaperSplit.vue'
import SidePaper from '../desk/SidePaper.vue'
import { cruxes, evidence, gridRows, metrics } from './model'
import ReportDocument from './ReportDocument.vue'

const props = defineProps<{ run: RunStore; reportId: string; revision: number; sourceIds: readonly string[]; version?: number }>()
const emit = defineEmits<{ saved: [] }>()
const router = useRouter()

const store = shallowRef<ReportStore>(useReportStore(props.run.runId, props.reportId))
const container = ref<HTMLElement | null>(null)
const origin = ref<HTMLElement | null>(null)
const focusSpan = ref<string | null>(null)
const paperOpen = ref(false)

const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))
const report = computed(() => store.value.report)
// The grid's open scores and the forecast's sentence come from the ledger's state,
// so the document waits for it rather than rewrapping when it lands.
const ready = computed(() => !!report.value && props.run.ledgerKnown)
const contested = computed(() => new Set((props.run.snapshot?.cruxes ?? []).map((c) => c.criterionId).filter((x): x is string => !!x)))
const panel = computed(() => props.run.participants.filter((p) => report.value && Object.values(report.value.structured.distributions ?? {}).some((d) => p.participantId in (d as object))).map((p) => p.participantId))
const rows = computed(() => (report.value ? gridRows(report.value, props.run.criteria, who.value, contested.value) : []))
const provenance = computed(() => {
  const info = props.run.run
  const notes = info?.meta.provenance_notes
  return {
    models: [...new Set(props.run.participants.map((p) => p.model).filter((m): m is string => !!m))],
    lineup: info?.lineup ?? null,
    notes: Array.isArray(notes) ? notes.map(String) : [],
  }
})

const anchors = computed<Anchor[]>(() =>
  (report.value?.sections ?? []).flatMap((s) =>
    s.citations
      .filter((c) => c.spanId)
      .map((c, i) => ({ id: `${s.sectionId}:${i}`, span_id: c.spanId!, quote: c.quote, label: s.title, status: c.status })),
  ),
)

const sidePaper = ref<InstanceType<typeof SidePaper> | null>(null)
function openCitation(c: LedgerCitation, from?: HTMLElement | null): void {
  if (!c.spanId) return
  if (sidePaper.value) void sidePaper.value.cite(c.spanId)
  else focusSpan.value = c.spanId
  // On a phone the paper covers the report, so there is nothing to connect it to.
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
  spanId: (seq) => (props.sourceIds[0] ? `${props.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
  seat: useSeatResolver(() => props.run.runId),
})

watch(
  () => [props.reportId, props.revision, props.version] as const,
  () => {
    store.value = useReportStore(props.run.runId, props.reportId)
    // Keep the loaded report on screen while a later section loads.
    if (store.value.status !== 'loading') void store.value.load()
  },
  { immediate: true },
)
</script>

<template>
  <div ref="container" class="ws">
    <PaperSplit storage-key="report" :initial="560">
      <template #left>
        <PEmpty v-if="store.status === 'error'" title="Could not load the report" tone="bad" icon="alert" class="pad">{{ store.error?.message }}</PEmpty>
        <PSkeleton v-else-if="!ready" :lines="10" class="pad" />
        <ReportDocument
          v-else-if="report"
          :store="store"
          :rows="rows"
          :participants="panel"
          :cruxes="cruxes(report, run.criteria, who)"
          :weaknesses="evidence(report, 'weaknesses', who)"
          :strengths="evidence(report, 'strengths', who)"
          :metrics="metrics(report)"
          :provenance="provenance"
          :active-span="focusSpan"
          @saved="emit('saved')"
        >
          <template v-if="sourceIds.length" #acts>
            <PButton class="paper-toggle" size="sm" icon="document" @click="paperOpen = true">Show paper</PButton>
          </template>
        </ReportDocument>
      </template>
      <template #right>
        <SidePaper
          v-if="sourceIds.length"
          ref="sidePaper"
          v-model:focus="focusSpan"
          :source-ids="sourceIds"
          :anchors="anchors"
          :open="paperOpen"
          :run-id="run.runId"
          back="Back to the report"
          @close="paperOpen = false"
          @note="origin = null"
        />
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

.paper-toggle {
  display: none;
}

.pad {
  margin: 24px 32px;
}

@media (max-width: 960px) {
  .ws {
    flex: none;
  }

  .paper-toggle {
    display: inline-flex;
  }
}
</style>
