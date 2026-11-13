<script setup lang="ts">
// The report as a document: toolbar, decisions, disagreement, written
// sections, anchored comments and provenance. Editing turns sections and
// decisions into fields; saving makes a new revision whose edited fields
// later builds keep (rule 9).
import { computed, reactive, ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { buildEdit, isSectionProtected } from '../../../kernel/report/edit'
import type { ExportFormat, ReportStore } from '../../../kernel/stores/report'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PMenu from '../../../kernel/ui/PMenu.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import type { GridRow } from '../../../kernel/record/grid'
import { formatWhen } from '../../../kernel/ui/status'
import ReportCruxes from './ReportCruxes.vue'
import ReportDecisions from './ReportDecisions.vue'
import ReportEvidence from './ReportEvidence.vue'
import ReportSection from './ReportSection.vue'
import { markReportExported } from './exported'
import type { CruxView, EvidenceItem, Metrics } from './model'

const props = defineProps<{
  store: ReportStore
  rows: readonly GridRow[]
  participants: readonly string[]
  cruxes: readonly CruxView[]
  weaknesses: readonly EvidenceItem[]
  strengths: readonly EvidenceItem[]
  metrics: Metrics
  provenance: { models: string[]; lineup: string | null; notes: string[] }
  activeSpan: string | null
}>()

const emit = defineEmits<{ saved: [] }>()
const toasts = useToastsStore()
const editing = ref(false)
const sectionDrafts = reactive<Record<string, string>>({})
const structuredDrafts = reactive<Record<string, unknown>>({})
const saveError = ref<string | null>(null)
const report = computed(() => props.store.report!)
const FORMATS: { id: ExportFormat; label: string; hint: string }[] = [
  { id: 'markdown', label: 'Markdown', hint: '.md' },
  { id: 'pdf', label: 'PDF', hint: '.pdf' },
  { id: 'json', label: 'Record as JSON', hint: '.json' },
]

function startEdit(): void {
  for (const s of report.value.sections) sectionDrafts[s.sectionId] = s.bodyMd
  for (const k of Object.keys(structuredDrafts)) delete structuredDrafts[k]
  saveError.value = null
  editing.value = true
}

async function save(): Promise<void> {
  const edit = buildEdit(report.value, sectionDrafts, structuredDrafts)
  if (!edit) {
    editing.value = false
    return
  }
  try {
    await props.store.save(edit)
    editing.value = false
    toasts.push('Saved your edit. It is kept when the report is rebuilt.', 'ok')
    emit('saved')
  } catch (cause) {
    saveError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}

defineExpose({ startEdit })
</script>

<template>
  <article class="doc">
    <div class="bar">
      <span class="state" :title="`Revision ${report.revision}`">
        <PStatus v-if="report.editedBy || report.status === 'edited'" status="completed" label="Edited by a person" />
        <PStatus v-else-if="report.status === 'completed'" status="completed" label="Written by the panel's writer" />
        <PStatus v-else :status="report.status" />
        <span class="pn-faint">{{ formatWhen(report.createdAt) }}</span>
      </span>
      <span class="acts">
        <template v-if="!editing">
          <PButton size="sm" icon="edit" @click="startEdit">Edit</PButton>
          <PMenu label="Export" icon="export" variant="primary">
            <a v-for="f in FORMATS" :key="f.id" :href="store.exportUrl(f.id)" download @click="markReportExported(store.runId)">{{ f.label }}<span class="hint">{{ f.hint }}</span></a>
          </PMenu>
        </template>
        <template v-else>
          <PButton size="sm" @click="editing = false">Cancel</PButton>
          <PButton size="sm" variant="primary" icon="check" :loading="store.saving" @click="save">Save edit</PButton>
        </template>
      </span>
    </div>
    <p v-if="editing" class="editing">Fields you change are kept when the report is rebuilt. Scores you override are marked as edited.</p>
    <p v-if="saveError" class="err" role="alert">{{ saveError }}</p>

    <ReportDecisions :rows="rows" :participants="participants" :editing="editing" :drafts="structuredDrafts" @draft="(p, v) => (structuredDrafts[p] = v)" />
    <ReportCruxes :cruxes="cruxes" />
    <ReportSection
      v-for="s in report.sections"
      :key="s.sectionId"
      :section="s"
      :edited="isSectionProtected(s.sectionId, report.protectedFields)"
      :editing="editing"
      :draft="sectionDrafts[s.sectionId] ?? ''"
      :active-span="activeSpan"
      @draft="(t) => (sectionDrafts[s.sectionId] = t)"
    />
    <ReportEvidence :weaknesses="weaknesses" :strengths="strengths" :active-span="activeSpan" />

    <footer class="prov">
      <span class="pn-label">Provenance</span>
      <p>AI-assisted and advisory. The panel's output does not decide anything; a person does.</p>
      <p v-for="n in provenance.notes" :key="n">{{ n.replace(/`/g, '') }}</p>
      <p>
        Lineup <span class="pn-mono">{{ provenance.lineup ?? 'none' }}</span>. Models: <span class="pn-mono">{{ provenance.models.join(', ') }}</span>.
      </p>
      <p v-if="metrics.citationRate !== null">
        {{ Math.round(metrics.citationRate * 100) }}% of quoted evidence matched the source mechanically.
        <template v-if="metrics.changes !== null"> {{ metrics.changes }} change{{ metrics.changes === 1 ? '' : 's' }} of position during debate.</template>
      </p>
    </footer>
  </article>
</template>

<style scoped>
.doc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  padding: var(--pn-space-4) 40px 64px;
  max-width: 900px;
  /* In the middle of its pane, so a wide screen has no dead band beside the paper. */
  margin-inline: auto;
}

.bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: var(--pn-text-sm);
  margin-bottom: calc(var(--pn-space-3) * -1);
}

.state {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

/* The actions wrap as one group, so a phone shows the state, then Edit and Export side by side. */
.acts {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

.editing {
  margin-bottom: calc(var(--pn-space-3) * -1);
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  background: var(--pn-surface-muted);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.prov {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-top: 14px;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.prov p {
  max-width: 80ch;
}

@media (max-width: 700px) {
  .doc {
    padding: 20px 20px 48px;
  }
}
</style>
