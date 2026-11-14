<script setup lang="ts">
// A paper before it has a review: what intake found, on the page, and the way on
// to setting up the review. Intake is machine work; the one move that is yours,
// setting up the review, is the decision bar above the paper.
import { computed, watch } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import GoneState from '../GoneState.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { useSourceStore } from '../../../kernel/stores/source'
import { buildMarks } from './layers'
import PaperSurface from './PaperSurface.vue'
import type { FactInputs } from './passage'
import { usePaperAnalysis, useSubmission } from './useFacts'
import { useDeskLayers } from './useLayers'

const props = defineProps<{ submissionId: string }>()

const { submission, error, missing, retry } = useSubmission(() => props.submissionId)
const sourceId = computed(() => submission.value?.sources[0]?.source_id ?? null)
// The submission names its paper's type, so a PDF starts on its way before the source row does.
watch(sourceId, (id) => id && submission.value?.sources[0]?.mime === 'application/pdf' && useSourceStore(id).warmFile())
const { analysis, error: analysisError } = usePaperAnalysis(sourceId)
const compliance = computed(() => submission.value?.compliance ?? null)
const objects = computed(() => (sourceId.value ? useSourceStore(sourceId.value).structure.objects : []))

const marks = computed(() =>
  sourceId.value
    ? buildMarks({ sourceId: sourceId.value, ledger: [], who: null, cruxes: [], compliance: compliance.value, objects: objects.value, analysis: analysis.value, fresh: new Set() })
    : [],
)
const { layers, toggle } = useDeskLayers(['compliance', 'objects', 'graph'], marks, false)
const inputs = computed<FactInputs>(() => ({
  sourceId: sourceId.value ?? '',
  ledger: [],
  cruxes: [],
  snapshot: null,
  criteria: [],
  analysis: analysis.value,
  compliance: compliance.value,
}))
const checks = computed(() => compliance.value?.checks ?? [])
const weigh = computed(() => checks.value.filter((c) => c.status === 'fail' || c.status === 'warn').length)
const found = computed(() => {
  if (!checks.value.length) return 'Intake has read the paper.'
  const passed = checks.value.length - weigh.value
  return `Intake passed ${passed} of ${checks.value.length} checks${weigh.value ? `; ${weigh.value} ${weigh.value === 1 ? 'is' : 'are'} yours to weigh, marked on the page` : ''}.`
})
const setup = computed(() => ({ path: '/review/new', query: { program: submission.value?.submission.program_id, submission: props.submissionId } }))
</script>

<template>
  <PPage class="submission-page" :crumbs="[{ label: 'Reviews', to: '/review' }]" flush wide compact>
    <template #title>
      <h1 :class="['paper-title', 'pn-source-title', { waiting: !submission && !error && !missing }]">{{ submission?.submission.title ?? (error || missing ? 'Paper' : '') }}</h1>
    </template>
    <!-- The meta line holds its row from the first paint so the page does not drop when it arrives. -->
    <template #meta>
      <template v-if="submission">
        <span>{{ submission.sources.length }} {{ submission.sources.length === 1 ? 'file' : 'files' }}</span>
        <span>No review yet</span>
      </template>
      <span v-else aria-hidden="true">&nbsp;</span>
    </template>
    <GoneState v-if="missing && !submission" what="paper" />
    <PEmpty v-else-if="error && !submission" title="Could not load this paper" tone="bad" icon="alert" class="pad" :retry="retry">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!submission" :lines="8" class="pad" />
    <PEmpty v-else-if="!sourceId" title="This submission has no files" icon="document" class="pad" />
    <template v-else>
      <PDecision class="move" title="Set up the review" compact>
        {{ found }} Nothing reads it until you choose a panel and start.
        <template #primary><PButton variant="primary" icon="right" :to="setup">Set up the review</PButton></template>
      </PDecision>
      <PaperSurface
        :source-id="sourceId"
        :layers="layers"
        :marks="marks"
        :inputs="inputs"
        :analysis="analysis"
        :analysis-error="analysisError"
        :who="null"
        @toggle-layer="toggle"
      />
    </template>
  </PPage>
</template>

<style scoped>
.submission-page {
  flex: none;
  height: calc(100dvh - var(--pn-drive-h));
}

/* The whole title, wrapped, never cut; its lines are held from the first paint
   so the page does not drop when the submission arrives. */
.submission-page :deep(> .head .titles) {
  --line-h: calc(var(--pn-text-lg) * 1.08 * 1.22);
  --meta-h: 20px;
  --title-lines: 2;

  justify-content: flex-start;
  min-height: calc(var(--title-lines) * var(--line-h) + 1px + var(--meta-h));
}

.submission-page :deep(> .head .meta) {
  line-height: var(--meta-h);
}

.paper-title {
  max-width: 62ch;
  color: var(--pn-text);
  font-size: calc(var(--pn-text-lg) * 1.08);
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

.paper-title.waiting {
  min-height: calc(var(--title-lines) * var(--line-h));
}

.submission-page :deep(.body) {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.pad {
  margin: var(--pn-space-5);
}

.move {
  flex: none;
  margin: var(--pn-space-2) var(--pn-space-4);
}

@media (max-width: 700px) {
  .submission-page :deep(.head) {
    padding-block: var(--pn-space-2);
    gap: var(--pn-space-1);
  }

  .submission-page :deep(> .head .titles) {
    --line-h: calc(var(--pn-text-md) * 1.25);
    --title-lines: 3;
  }

  .paper-title {
    font-size: var(--pn-text-md);
    line-height: 1.25;
  }

  /* The button says the decision; one line keeps the paper in view. */
  .move {
    flex-wrap: nowrap;
    padding-block: var(--pn-space-2);
  }

  .move :deep(.why),
  .move :deep(.title) {
    display: none;
  }

  .move :deep(.say) {
    flex: 1 1 auto;
    white-space: nowrap;
  }
}
</style>
