<script setup lang="ts">
// The report as a document (spec 09): a masthead that says whose words these
// are, a contents list, the panel's forecast and where it split, the written
// sections as numbered pages, the comments on passages and the provenance.
// The panel's writer drafts it in pencil; editing turns sections and decisions
// into fields, and saving makes a new revision whose edited fields later
// builds keep (rule 9), set in ink.
import { computed, reactive, ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { buildEdit, isSectionProtected } from '../../../kernel/report/edit'
import type { ExportFormat, ReportStore } from '../../../kernel/stores/report'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PMenu from '../../../kernel/ui/PMenu.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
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

const yours = computed(() => !!report.value.editedBy || report.value.status === 'edited' || report.value.protectedFields.length > 0)
const writing = computed(() => !['completed', 'edited'].includes(report.value.status))
const models = computed(() => props.provenance.models)
// The contents: the panel's scores and its split lead, then the numbered sections, then the comments.
// The panel's own instruments carry its hatched sign where a section has its number.
const contents = computed(() => [
  ...(props.rows.length ? [{ id: 'rep-decision', title: "The panel's scores", n: null }] : []),
  ...(props.cruxes.length ? [{ id: 'rep-split', title: 'Where the panel split', n: null }] : []),
  ...report.value.sections.map((s, i) => ({ id: `sec-${s.sectionId}`, title: s.title, n: i + 1 })),
  ...(props.weaknesses.length || props.strengths.length ? [{ id: 'rep-comments', title: 'Comments on passages', n: null }] : []),
])
const still = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
function go(id: string): void {
  document.getElementById(id)?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })
}

defineExpose({ startEdit })
</script>

<template>
  <article :class="['doc', { editing }]">
    <header class="mast">
      <div class="who">
        <span class="pn-label">The report<template v-if="report.revision > 1">, revision {{ report.revision }}</template></span>
        <p v-if="yours" class="ink">
          <span class="pn-sign pn-sign--ink" aria-hidden="true" />Edited by you<span class="from">on the panel's draft, {{ formatWhen(report.createdAt) }}</span>
        </p>
        <PProvenance
          v-else
          who="Written by the panel's writer"
          :model="models.length === 1 ? models[0] : null"
          :cost="models.length > 1 ? `${models.length} models` : null"
          :when="formatWhen(report.createdAt)"
        />
        <PStatus v-if="writing" :status="report.status" />
      </div>
      <span class="acts">
        <slot name="acts" />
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
    </header>
    <p v-if="editing" class="editing pn-yours"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Fields you change become yours and are kept when the report is rebuilt. Scores you override are marked as edited.</p>
    <p v-if="saveError" class="err" role="alert">{{ saveError }}</p>

    <nav v-if="contents.length > 2" class="toc" aria-labelledby="toc-h">
      <h2 id="toc-h" class="pn-label">In this report</h2>
      <ol>
        <li v-for="c in contents" :key="c.id">
          <a :href="`#${c.id}`" @click.prevent="go(c.id)">
            <span class="n"><template v-if="c.n">{{ c.n }}</template><span v-else class="pn-sign pn-sign--pencil" aria-hidden="true" /></span>{{ c.title }}
          </a>
        </li>
      </ol>
    </nav>

    <ReportDecisions :rows="rows" :participants="participants" :editing="editing" :drafts="structuredDrafts" @draft="(p, v) => (structuredDrafts[p] = v)" />
    <ReportCruxes :cruxes="cruxes" />
    <ReportSection
      v-for="(s, i) in report.sections"
      :key="s.sectionId"
      :section="s"
      :index="i + 1"
      :edited="isSectionProtected(s.sectionId, report.protectedFields)"
      :editing="editing"
      :draft="sectionDrafts[s.sectionId] ?? ''"
      :active-span="activeSpan"
      @draft="(t) => (sectionDrafts[s.sectionId] = t)"
    />
    <ReportEvidence :weaknesses="weaknesses" :strengths="strengths" :active-span="activeSpan" />

    <footer class="prov">
      <h2 class="pn-label">Where this came from</h2>
      <p>Written with machine help and advisory only. The panel's words decide nothing; a person does.</p>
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
  gap: var(--pn-space-7);
  padding: var(--pn-space-6) 48px 72px;
  max-width: 880px;
  /* In the middle of its pane, so a wide screen has no dead band beside the paper. */
  margin-inline: auto;
}

/* The masthead: whose words, then the two acts. The writer's line is pencil until you edit. */
.mast {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: var(--pn-space-3) var(--pn-space-4);
  padding-bottom: var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
  margin-bottom: calc(var(--pn-space-4) * -1);
}

.who {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
}

.ink {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  font-size: var(--pn-text-sm);
  font-weight: 600;
  color: var(--pn-ink);
}

.from {
  font-weight: 400;
  color: var(--pn-text-muted);
}

/* The actions wrap as one group, so a phone shows the byline, then Edit and Export side by side. */
.acts {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

.editing {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: calc(var(--pn-space-4) * -1);
  padding: 10px 14px;
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.toc {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.toc ol {
  columns: 2 240px;
  column-gap: var(--pn-space-6);
  list-style: none;
  padding: 0;
  margin: 0;
}

.toc li {
  break-inside: avoid;
}

.toc a {
  display: flex;
  gap: 10px;
  padding: 5px 0;
  border-bottom: 1px dotted var(--pn-border);
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-md);
  line-height: 1.35;
  color: var(--pn-text);
  text-decoration: none;
}

.toc a:hover {
  color: var(--pn-accent);
}

.toc .n {
  flex: none;
  width: 1.4em;
  font: 500 var(--pn-text-sm) / 1.6 var(--pn-font-mono);
  color: var(--pn-text-faint);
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
    gap: var(--pn-space-6);
    padding: 20px 18px 48px;
  }
}
</style>
