<script setup lang="ts">
// The report beside its source. Any citation, anywhere in the report or in an
// event card, opens its span on the right and a connector ties the two.
import { computed, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { provideRecord } from '../../../kernel/record/context'
import type { LedgerCitation } from '../../../kernel/run/adapters'
import { roster } from '../../../kernel/run/display'
import type { Anchor } from '../../../kernel/source/adapters'
import SourceViewer from '../../../kernel/source/SourceViewer.vue'
import { useReportStore, type ReportStore } from '../../../kernel/stores/report'
import type { RunStore } from '../../../kernel/stores/run'
import PConnector from '../../../kernel/ui/PConnector.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PaperSplit from '../desk/PaperSplit.vue'
import { cruxes, evidence, gridRows, metrics } from './model'
import ReportDocument from './ReportDocument.vue'

const props = defineProps<{ run: RunStore; reportId: string; revision: number; sourceIds: readonly string[]; version?: number }>()
const emit = defineEmits<{ saved: [] }>()
const router = useRouter()

const store = shallowRef<ReportStore>(useReportStore(props.run.runId, props.reportId))
const container = ref<HTMLElement | null>(null)
const origin = ref<HTMLElement | null>(null)
const focusSpan = ref<string | null>(null)
const activeSource = ref(props.sourceIds[0] ?? '')

const who = computed(() => roster(props.run.participants))
const byId = computed(() => new Map(props.run.ledger.map((e) => [e.eventId, e])))
const report = computed(() => store.value.report)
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

// Span ids are "<source_id>:<seq>"; the prefix names the source.
function sourceOf(spanId: string): string {
  const prefix = spanId.includes(':') ? spanId.slice(0, spanId.lastIndexOf(':')) : ''
  return props.sourceIds.includes(prefix) ? prefix : (props.sourceIds[0] ?? '')
}

const anchors = computed<Anchor[]>(() =>
  (report.value?.sections ?? []).flatMap((s) =>
    s.citations
      .filter((c) => c.spanId && sourceOf(c.spanId) === activeSource.value)
      .map((c, i) => ({ id: `${s.sectionId}:${i}`, span_id: c.spanId!, quote: c.quote, label: s.title, status: c.status })),
  ),
)

const viewer = ref<InstanceType<typeof SourceViewer> | null>(null)
function openCitation(c: LedgerCitation, from?: HTMLElement | null): void {
  if (!c.spanId) return
  // The same citation again changes nothing the viewer watches, so ask it directly.
  const again = focusSpan.value === c.spanId && sourceOf(c.spanId) === activeSource.value
  activeSource.value = sourceOf(c.spanId)
  focusSpan.value = c.spanId
  origin.value = from ?? null
  if (again) void viewer.value?.reveal(c.spanId)
}

provideRecord({
  event: (id) => byId.value.get(id) ?? null,
  get roster() {
    return who.value
  },
  openCitation,
  openEvent: (id) => void router.replace({ query: { tab: 'record', event: id } }),
  spanId: (seq) => (props.sourceIds[0] ? `${props.sourceIds[0]}:${String(seq).padStart(5, '0')}` : null),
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
        <PSkeleton v-if="!report && store.status !== 'error'" :lines="10" class="pad" />
        <PEmpty v-else-if="store.status === 'error'" title="Could not load the report" tone="bad" icon="alert" class="pad">{{ store.error?.message }}</PEmpty>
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
        />
      </template>
      <template #right>
        <div class="source">
          <div v-if="sourceIds.length > 1" class="stabs">
            <button v-for="id in sourceIds" :key="id" type="button" :class="{ on: id === activeSource }" @click="activeSource = id">{{ id }}</button>
          </div>
          <SourceViewer v-if="activeSource" ref="viewer" :source-id="activeSource" :anchors="anchors" :focus-span-id="focusSpan" :rail="false" @span-click="focusSpan = $event" />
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

.source {
  --viewer-bg: var(--pn-surface);
  padding: 20px 24px 40px;
  background: var(--pn-surface);
  min-height: 100%;
}

.stabs {
  display: flex;
  gap: 4px;
  margin-bottom: 8px;
}

.stabs button {
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: none;
  min-height: 34px;
  padding: 6px 10px;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  cursor: pointer;
}

.stabs .on {
  border-color: var(--pn-text);
}

.pad {
  margin: 24px 32px;
}

@media (max-width: 960px) {
  .ws {
    flex: none;
  }
}
</style>
