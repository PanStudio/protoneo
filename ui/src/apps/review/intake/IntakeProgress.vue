<script setup lang="ts">
// What intake is doing to the main document: parse, compliance, then the analysis.
// It polls until each has settled and reports the analysis so the launch can hold.
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PProgress from '../../../kernel/ui/PProgress.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import PStageRail from '../../../kernel/ui/PStageRail.vue'
import { formatTokens } from '../../../kernel/ui/status'
import type { PaperAnalysis, SourceRow, SourceStructure } from '../api'
import { useReviewStore } from '../store'
import { intakeRail, readingProgress } from './progress'
import { analysisFailure, analysisOpen, intakeCounts, type SubmissionView } from './submissions'

const props = defineProps<{ view: SubmissionView }>()
const analysis = defineModel<PaperAnalysis | null>('analysis', { required: true })
const review = useReviewStore()

const POLL_MS = 1000

const source = shallowRef<SourceRow | null>(null)
const structure = shallowRef<SourceStructure | null>(null)
const failure = ref<string | null>(null)
const retrying = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
let generation = 0

const mainId = computed(() => props.view.sources[0]?.source_id ?? null)
const stages = computed(() => intakeRail(props.view, source.value, analysis.value))
const selected = ref<string | null>(null)
const readProgress = computed(() => readingProgress(source.value, props.view))
const reading = computed(() => stages.value.find((s) => s.id === 'read')?.state === 'running')
const counts = computed(() => (structure.value && analysis.value ? intakeCounts(structure.value, analysis.value) : null))
const failed = computed(() => analysisFailure(analysis.value, source.value))
const notStarted = computed(() => analysis.value?.status === 'none')
const parsed = computed(() => source.value?.status === 'ready')
const tokens = computed(() => {
  const n = Number(analysis.value?.usage?.total_tokens ?? 0)
  return n > 0 ? `${formatTokens(n)} tokens` : 'cost not recorded'
})

function clear(): void {
  if (timer) clearTimeout(timer)
  timer = null
}

function message(cause: unknown): string {
  if (!(cause instanceof ApiError)) throw cause
  return cause.detail ?? cause.message
}

async function poll(id: string, mine: number): Promise<void> {
  try {
    const [row, found] = await Promise.all([review.source(id), review.analysis(id)])
    if (mine !== generation) return
    source.value = row
    analysis.value = found
    failure.value = null
    if (row.status === 'ready' && found.status === 'done' && !structure.value) {
      const read = await review.structure(id)
      if (mine === generation) structure.value = read
    }
  } catch (cause) {
    if (mine === generation) failure.value = message(cause)
  }
  if (mine !== generation) return
  const parsing = source.value?.status === 'pending' || source.value?.status === 'parsing'
  if (parsing || !source.value || !analysis.value || analysisOpen(analysis.value)) timer = setTimeout(() => void poll(id, mine), POLL_MS)
}

function follow(id: string | null): void {
  clear()
  const mine = ++generation
  source.value = null
  structure.value = null
  analysis.value = null
  failure.value = null
  if (id) void poll(id, mine)
}

async function start(): Promise<void> {
  const id = mainId.value
  if (!id) return
  retrying.value = true
  failure.value = null
  try {
    analysis.value = await review.startAnalysis(id)
    clear()
    void poll(id, generation)
  } catch (cause) {
    failure.value = message(cause)
  } finally {
    retrying.value = false
  }
}

watch(mainId, follow, { immediate: true })
onBeforeUnmount(() => {
  generation++
  clear()
})
</script>

<template>
  <section class="progress" aria-label="Intake progress">
    <PStageRail :stages="stages" :selected="selected" label="Intake stages" @select="selected = $event" />
    <p v-if="selected" class="pn-muted">{{ stages.find((s) => s.id === selected)?.detail }}</p>
    <PProgress v-if="reading" v-bind="readProgress" />
    <PProgress v-else-if="analysis?.status === 'running'" label="Analysing the paper" :current="analysis.stages.find((s) => s.status === 'running')?.id === 'graph' ? 'Building the graph' : 'Reading claims'" />
    <div v-if="counts" class="found">
      <PProvenance who="Paper analysis" :model="analysis?.model" :cost="tokens" />
      <p class="counts">{{ counts }}</p>
    </div>
    <div v-if="failed" class="bad" role="alert">
      <p>{{ failed }}</p>
    </div>
    <p v-if="failure" class="bad" role="alert">Could not read the progress: {{ failure }}</p>
    <div v-if="parsed && (failed || notStarted)" class="retry">
      <PButton size="sm" icon="refresh" :loading="retrying" @click="start">{{ notStarted ? 'Start the analysis' : 'Retry the analysis' }}</PButton>
    </div>
  </section>
</template>

<style scoped>
.progress {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

/* What the analysis found is a machine's count: pencil, signed. */
.found {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
}

.counts {
  color: var(--pn-pencil-text);
}

.bad {
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}
</style>
