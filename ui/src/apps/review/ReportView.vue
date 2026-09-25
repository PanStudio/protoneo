<script setup lang="ts">
// The report: decisions from the ledger, written sections with anchored
// citations, and the cited source side by side. A person can edit sections
// and decisions; the edit becomes a new revision and the edited fields stay
// protected from later builds (rule 9).
import '../../kernel/run/run.css'
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import type { LedgerCitation } from '../../kernel/run/adapters'
import { buildEdit, isSectionProtected } from '../../kernel/report/edit'
import type { Anchor } from '../../kernel/source/adapters'
import SourceViewer from '../../kernel/source/SourceViewer.vue'
import { useReportStore, type ExportFormat, type ReportStore } from '../../kernel/stores/report'
import DecisionsTable from './DecisionsTable.vue'

const props = defineProps<{ runId: string; reportId: string; revision: number; sourceIds: readonly string[] }>()

const store = shallowRef<ReportStore>(useReportStore(props.runId, props.reportId))
const editing = ref(false)
const sectionDrafts = reactive<Record<string, string>>({})
const structuredDrafts = reactive<Record<string, unknown>>({})
const saveError = ref<string | null>(null)
const focusSpanId = ref<string | null>(null)
const activeSource = ref(props.sourceIds[0] ?? '')

const report = computed(() => store.value.report)
const FORMATS: { id: ExportFormat; label: string }[] = [
  { id: 'markdown', label: 'Markdown' },
  { id: 'pdf', label: 'PDF' },
  { id: 'json', label: 'JSON' },
]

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

function openCitation(c: LedgerCitation): void {
  if (!c.spanId) return
  activeSource.value = sourceOf(c.spanId)
  focusSpanId.value = c.spanId
}

function startEdit(): void {
  for (const s of report.value?.sections ?? []) sectionDrafts[s.sectionId] = s.bodyMd
  for (const k of Object.keys(structuredDrafts)) delete structuredDrafts[k]
  saveError.value = null
  editing.value = true
}

async function save(): Promise<void> {
  if (!report.value) return
  const edit = buildEdit(report.value, sectionDrafts, structuredDrafts)
  if (!edit) {
    editing.value = false
    return
  }
  try {
    await store.value.save(edit)
    editing.value = false
  } catch (cause) {
    saveError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}

watch(
  () => [props.runId, props.reportId, props.revision] as const,
  ([runId, reportId]) => {
    store.value = useReportStore(runId, reportId)
    if (!editing.value) void store.value.load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="report-view">
    <div class="doc">
      <p v-if="store.status === 'error'" class="pn-error">Could not load the report: {{ store.error?.message }}</p>
      <p v-else-if="!report" class="pn-muted">Loading the report.</p>
      <template v-else>
        <header class="bar">
          <span class="pn-badge" :data-tone="report.status === 'completed' || report.status === 'edited' ? 'ok' : 'warn'">{{ report.status }}</span>
          <span class="pn-muted">revision {{ report.revision }}<template v-if="report.editedBy">, edited by {{ report.editedBy }}</template></span>
          <span class="spacer" />
          <template v-if="!editing">
            <a v-for="f in FORMATS" :key="f.id" class="pn-btn" :href="store.exportUrl(f.id)" download>{{ f.label }}</a>
            <button type="button" class="pn-btn" @click="startEdit">Edit</button>
          </template>
          <template v-else>
            <button type="button" class="pn-btn" @click="editing = false">Cancel</button>
            <button type="button" class="pn-btn" data-variant="primary" :disabled="store.saving" @click="save">
              {{ store.saving ? 'Saving' : 'Save as new revision' }}
            </button>
          </template>
        </header>
        <p v-if="saveError" class="pn-error" role="alert">{{ saveError }}</p>
        <p v-if="editing" class="pn-muted note">Fields you change are kept when the report is rebuilt.</p>

        <DecisionsTable :report="report" :editing="editing" :drafts="structuredDrafts" @draft="(path, value) => (structuredDrafts[path] = value)" />

        <section v-for="s in report.sections" :key="s.sectionId" class="section">
          <h2>
            {{ s.title }}
            <span v-if="isSectionProtected(s.sectionId, report.protectedFields)" class="pn-badge" data-tone="warn">edited</span>
            <span v-if="s.status === 'failed'" class="pn-badge" data-tone="danger">failed</span>
            <span v-if="s.verification === 'unverified' || s.verification === 'partially_verified'" class="pn-badge" data-tone="danger">
              {{ s.verification.replace(/_/g, ' ') }}
            </span>
          </h2>
          <textarea v-if="editing" v-model="sectionDrafts[s.sectionId]" class="pn-input" rows="8" :aria-label="`Text of ${s.title}`" />
          <template v-else>
            <p v-if="s.error" class="pn-error">{{ s.error }}</p>
            <div class="body">{{ s.bodyMd }}</div>
          </template>
          <ul v-if="s.citations.length > 0" class="cites">
            <li v-for="(c, i) in s.citations" :key="i">
              <button
                type="button"
                class="pn-cite"
                :data-tone="c.status === 'verified' ? 'ok' : c.status === 'not_checked' ? '' : 'danger'"
                :disabled="!c.spanId"
                @click="openCitation(c)"
              >
<template v-if="c.quote || c.spanId">"{{ c.quote || c.spanId }}"</template><span v-if="c.status !== 'verified'"> ({{ c.status.replace(/_/g, ' ') }})</span>
                <span v-if="!c.spanId && c.eventId" class="pn-muted"> ledger {{ c.eventId }}</span>
              </button>
            </li>
          </ul>
        </section>
      </template>
    </div>

    <aside class="source">
      <div v-if="sourceIds.length > 1" class="tabs">
        <button v-for="id in sourceIds" :key="id" type="button" class="pn-btn" :data-variant="id === activeSource ? 'primary' : undefined" @click="activeSource = id">
          {{ id }}
        </button>
      </div>
      <SourceViewer
        v-if="activeSource"
        :source-id="activeSource"
        :anchors="anchors"
        :focus-span-id="focusSpanId"
        :rail="false"
        @span-click="focusSpanId = $event"
      />
    </aside>
  </div>
</template>

<style scoped>
.report-view {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--pn-space-5);
  align-items: start;
}

.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.bar a {
  text-decoration: none;
}

.spacer {
  flex: 1;
}

.note {
  font-size: 13px;
}

.section {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.section h2 {
  font-size: 15px;
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.body {
  white-space: pre-wrap;
  line-height: 1.6;
}

textarea {
  resize: vertical;
  font-family: inherit;
}

.cites {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.source {
  position: sticky;
  top: calc(var(--pn-topbar-height) + var(--pn-space-3));
  max-height: calc(100vh - var(--pn-topbar-height) - var(--pn-space-5));
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-1);
}

@media (max-width: 1000px) {
  .report-view {
    grid-template-columns: minmax(0, 1fr);
  }

  .source {
    position: static;
    max-height: none;
  }
}
</style>
